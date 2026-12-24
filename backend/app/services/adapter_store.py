"""Secure, immutable, tenant/dataset/run-scoped storage for verified LoRA adapters.

Artifacts live outside Git and frontend public directories. Only safetensors weights
and validated PEFT LoRA JSON configs are accepted; pickle/PyTorch checkpoint formats
are rejected. Every write is atomic and verified by SHA-256 on both store and load.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import tempfile
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from uuid import UUID

from backend.app.services import studio as studio_service
from ml.data_preparation.sft import MODEL, REVISION
from ml.inference.assets import ROOT

DEFAULT_STORE_DIR = ROOT / "data/tenant_adapters"
WEIGHTS_NAME = "adapter_model.safetensors"
CONFIG_NAME = "adapter_config.json"
MANIFEST_NAME = "manifest.json"
MAX_CONFIG_BYTES = 16 * 1024
_SHA256_RE = re.compile(r"^[a-f0-9]{64}$")


class AdapterStoreError(ValueError):
    """Raised when an adapter artifact is missing, corrupted, unsafe or incompatible."""

    def __init__(self, message: str, *, code: str = "adapter_invalid"):
        super().__init__(message)
        self.code = code


@dataclass(frozen=True)
class StoredAdapter:
    tenant_id: str
    dataset_id: str
    run_id: str
    adapter_sha256: str
    config_sha256: str
    directory: Path
    parent_adapter_id: str | None = None
    parent_adapter_sha256: str | None = None


def canonical_adapter_config() -> dict:
    """Canonical PEFT LoRA config matching the pinned base and Training Studio presets."""
    return {
        "base_model_name_or_path": MODEL,
        "bias": "none",
        "fan_in_fan_out": False,
        "inference_mode": True,
        "lora_alpha": 16,
        "lora_dropout": 0.0,
        "modules_to_save": None,
        "peft_type": "LORA",
        "r": 8,
        "revision": None,
        "target_modules": ["q_proj", "v_proj"],
        "task_type": "CAUSAL_LM",
        "use_dora": False,
        "use_qalora": False,
        "use_rslora": False,
    }


def _store_root(root: Path | str | None = None) -> Path:
    base = Path(root) if root else DEFAULT_STORE_DIR
    if base.exists() and base.is_symlink():
        raise AdapterStoreError("Adapter store root must not be a symlink", code="unsafe_path")
    return base.resolve()


def _validate_uuid(value: str | UUID, label: str) -> str:
    try:
        return str(UUID(str(value)))
    except (ValueError, TypeError) as exc:
        raise AdapterStoreError(f"Invalid {label}", code="unsafe_path") from exc


def _validate_sha256(value: str) -> str:
    if not isinstance(value, str) or not _SHA256_RE.fullmatch(value):
        raise AdapterStoreError("Invalid adapter SHA-256 digest", code="unsafe_path")
    return value


def _check_no_symlinks(root: Path, target: Path) -> None:
    """Ensure neither target nor any parent up to root is a symlink."""
    cur = target
    while True:
        if cur.exists() and cur.is_symlink():
            raise AdapterStoreError("Symlink detected in adapter store path", code="unsafe_path")
        if cur == root or cur.parent == cur:
            break
        cur = cur.parent


def _resolve_dir(
    root: Path, tenant_id: str | UUID, dataset_id: str | UUID, run_id: str | UUID, sha256: str
) -> Path:
    t = _validate_uuid(tenant_id, "tenant_id")
    d = _validate_uuid(dataset_id, "dataset_id")
    r = _validate_uuid(run_id, "run_id")
    digest = _validate_sha256(sha256)
    candidate = root / t / d / r / digest
    _check_no_symlinks(root, candidate)
    resolved = candidate.resolve(strict=False)
    if not resolved.is_relative_to(root):
        raise AdapterStoreError("Resolved adapter path escapes store root", code="unsafe_path")
    return resolved


def validate_adapter_config(raw: bytes) -> tuple[dict, str]:
    """Validate PEFT LoRA JSON config strictly for compatibility with the pinned base."""
    if not raw or len(raw) > MAX_CONFIG_BYTES:
        raise AdapterStoreError("Invalid adapter_config.json size", code="adapter_incompatible")
    try:
        cfg = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError, RecursionError) as exc:
        raise AdapterStoreError(
            "Invalid adapter_config.json encoding", code="adapter_incompatible"
        ) from exc
    if not isinstance(cfg, dict):
        raise AdapterStoreError(
            "adapter_config.json must be a JSON object", code="adapter_incompatible"
        )
    if cfg.get("peft_type") != "LORA":
        raise AdapterStoreError(
            "Only PEFT LORA adapters are supported", code="adapter_incompatible"
        )
    if cfg.get("task_type") != "CAUSAL_LM":
        raise AdapterStoreError("Unsupported adapter task_type", code="adapter_incompatible")
    if cfg.get("base_model_name_or_path") != MODEL:
        raise AdapterStoreError("Adapter base model mismatch", code="adapter_incompatible")
    if cfg.get("revision") not in (None, REVISION):
        raise AdapterStoreError("Adapter base revision mismatch", code="adapter_incompatible")
    if cfg.get("r") != 8 or cfg.get("lora_alpha") != 16:
        raise AdapterStoreError("Unsupported LoRA rank or alpha", code="adapter_incompatible")
    modules = cfg.get("target_modules")
    if (
        not isinstance(modules, list)
        or not all(isinstance(m, str) for m in modules)
        or set(modules) != {"q_proj", "v_proj"}
        or len(modules) != 2
    ):
        raise AdapterStoreError("Unsupported LoRA target_modules", code="adapter_incompatible")
    if cfg.get("bias", "none") != "none":
        raise AdapterStoreError("Unsupported LoRA bias setting", code="adapter_incompatible")
    if cfg.get("modules_to_save") not in (None, []):
        raise AdapterStoreError("modules_to_save is not permitted", code="adapter_incompatible")
    for flag in ("fan_in_fan_out", "use_dora", "use_qalora", "use_rslora", "lora_bias"):
        if cfg.get(flag, False):
            raise AdapterStoreError(f"Unsupported LoRA option: {flag}", code="adapter_incompatible")
    digest = hashlib.sha256(raw).hexdigest()
    return cfg, digest


def _validate_weights(weights: bytes, expected_sha256: str) -> str:
    actual = hashlib.sha256(weights).hexdigest()
    if actual != expected_sha256:
        raise AdapterStoreError("Adapter SHA-256 mismatch", code="adapter_integrity_failed")
    try:
        studio_service.check_adapter(weights)
    except (ValueError, KeyError, TypeError, RecursionError) as exc:
        raise AdapterStoreError(
            "Invalid adapter safetensors header or tensor layout", code="adapter_incompatible"
        ) from exc
    return actual


def _fsync_write(path: Path, data: bytes) -> None:
    with path.open("wb") as handle:
        handle.write(data)
        handle.flush()
        os.fsync(handle.fileno())
    os.chmod(path, 0o600)


def store_adapter(
    *,
    tenant_id: str | UUID,
    dataset_id: str | UUID,
    run_id: str | UUID,
    weights: bytes,
    expected_sha256: str,
    config_bytes: bytes | None = None,
    parent_adapter_id: str | None = None,
    parent_adapter_sha256: str | None = None,
    root: Path | str | None = None,
) -> StoredAdapter:
    """Validate and atomically persist an immutable tenant adapter artifact."""
    store_root = _store_root(root)
    t = _validate_uuid(tenant_id, "tenant_id")
    d = _validate_uuid(dataset_id, "dataset_id")
    r = _validate_uuid(run_id, "run_id")
    digest = _validate_sha256(expected_sha256)

    _validate_weights(weights, digest)
    if config_bytes is None:
        config_bytes = json.dumps(canonical_adapter_config(), indent=2, sort_keys=True).encode()
    _, config_sha = validate_adapter_config(config_bytes)

    target = _resolve_dir(store_root, t, d, r, digest)
    if target.exists():
        # Immutable reference: verify existing files match exact digests instead of overwriting.
        return verify_stored_adapter(
            tenant_id=t,
            dataset_id=d,
            run_id=r,
            expected_sha256=digest,
            expected_parent_sha256=parent_adapter_sha256,
            root=store_root,
        )

    parent = target.parent
    parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    # Harden ancestor directories inside the store root.
    for anc in (store_root, store_root / t, store_root / t / d, parent):
        os.chmod(anc, 0o700)

    tmp_dir = Path(tempfile.mkdtemp(prefix=".tmp-", dir=str(parent)))
    try:
        os.chmod(tmp_dir, 0o700)
        _fsync_write(tmp_dir / WEIGHTS_NAME, weights)
        _fsync_write(tmp_dir / CONFIG_NAME, config_bytes)
        manifest = {
            "tenant_id": t,
            "dataset_id": d,
            "run_id": r,
            "base_model": MODEL,
            "base_revision": REVISION,
            "adapter_sha256": digest,
            "config_sha256": config_sha,
            "parent_adapter_id": parent_adapter_id or "fresh_base",
            "parent_adapter_sha256": parent_adapter_sha256,
            "stored_at": datetime.now(UTC).isoformat(),
        }
        _fsync_write(
            tmp_dir / MANIFEST_NAME,
            json.dumps(manifest, sort_keys=True, separators=(",", ":")).encode(),
        )
        os.replace(tmp_dir, target)
    except Exception:
        shutil.rmtree(tmp_dir, ignore_errors=True)
        raise

    return StoredAdapter(
        tenant_id=t,
        dataset_id=d,
        run_id=r,
        adapter_sha256=digest,
        config_sha256=config_sha,
        directory=target,
        parent_adapter_id=parent_adapter_id or "fresh_base",
        parent_adapter_sha256=parent_adapter_sha256,
    )


def verify_stored_adapter(
    *,
    tenant_id: str | UUID,
    dataset_id: str | UUID,
    run_id: str | UUID,
    expected_sha256: str,
    expected_parent_sha256: str | None = None,
    root: Path | str | None = None,
) -> StoredAdapter:
    """Re-verify an already-stored adapter before loading it into inference memory."""
    store_root = _store_root(root)
    t = _validate_uuid(tenant_id, "tenant_id")
    d = _validate_uuid(dataset_id, "dataset_id")
    r = _validate_uuid(run_id, "run_id")
    digest = _validate_sha256(expected_sha256)
    target = _resolve_dir(store_root, t, d, r, digest)

    if not target.is_dir():
        raise AdapterStoreError("Adapter artifact is missing", code="adapter_artifact_missing")

    weights_path = target / WEIGHTS_NAME
    config_path = target / CONFIG_NAME
    manifest_path = target / MANIFEST_NAME
    for p in (weights_path, config_path):
        if p.is_symlink() or not p.is_file():
            raise AdapterStoreError(
                f"Adapter file missing or invalid: {p.name}", code="adapter_artifact_missing"
            )

    weights = weights_path.read_bytes()
    _validate_weights(weights, digest)
    _, config_sha = validate_adapter_config(config_path.read_bytes())

    manifest_parent_id: str | None = None
    manifest_parent_sha: str | None = None
    if manifest_path.exists():
        if manifest_path.is_symlink() or not manifest_path.is_file():
            raise AdapterStoreError("Invalid adapter manifest", code="adapter_integrity_failed")
        try:
            manifest = json.loads(manifest_path.read_text("utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise AdapterStoreError(
                "Corrupted adapter manifest", code="adapter_integrity_failed"
            ) from exc
        if (
            manifest.get("tenant_id") != t
            or manifest.get("dataset_id") != d
            or manifest.get("run_id") != r
            or manifest.get("adapter_sha256") != digest
            or manifest.get("config_sha256") != config_sha
            or manifest.get("base_model") != MODEL
            or manifest.get("base_revision") != REVISION
        ):
            raise AdapterStoreError("Adapter manifest mismatch", code="adapter_integrity_failed")
        manifest_parent_id = manifest.get("parent_adapter_id")
        manifest_parent_sha = manifest.get("parent_adapter_sha256")
        if expected_parent_sha256 is not None and manifest_parent_sha != expected_parent_sha256:
            raise AdapterStoreError(
                "Adapter parent lineage mismatch", code="adapter_integrity_failed"
            )

    return StoredAdapter(
        tenant_id=t,
        dataset_id=d,
        run_id=r,
        adapter_sha256=digest,
        config_sha256=config_sha,
        directory=target,
        parent_adapter_id=manifest_parent_id,
        parent_adapter_sha256=manifest_parent_sha,
    )


def adapter_available(
    *,
    tenant_id: str | UUID,
    dataset_id: str | UUID,
    run_id: str | UUID,
    expected_sha256: str | None,
    root: Path | str | None = None,
) -> bool:
    """Quick existence check for listing selectable models (does not replace load verification)."""
    if not expected_sha256:
        return False
    try:
        store_root = _store_root(root)
        target = _resolve_dir(store_root, tenant_id, dataset_id, run_id, expected_sha256)
        return (
            target.is_dir()
            and (target / WEIGHTS_NAME).is_file()
            and not (target / WEIGHTS_NAME).is_symlink()
            and (target / CONFIG_NAME).is_file()
            and not (target / CONFIG_NAME).is_symlink()
        )
    except AdapterStoreError:
        return False


def remove_run_artifacts(
    *,
    tenant_id: str | UUID,
    dataset_id: str | UUID,
    run_id: str | UUID,
    root: Path | str | None = None,
) -> bool:
    """Explicitly remove stored adapter files for a retired/deleted run (never touches DB audit)."""
    store_root = _store_root(root)
    t = _validate_uuid(tenant_id, "tenant_id")
    d = _validate_uuid(dataset_id, "dataset_id")
    r = _validate_uuid(run_id, "run_id")
    run_dir = store_root / t / d / r
    _check_no_symlinks(store_root, run_dir)
    resolved = run_dir.resolve(strict=False)
    if not resolved.is_relative_to(store_root):
        raise AdapterStoreError("Resolved path escapes store root", code="unsafe_path")
    if resolved.exists():
        shutil.rmtree(resolved)
        return True
    return False
