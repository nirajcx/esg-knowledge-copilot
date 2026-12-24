"""Tenant training quotas, resource estimates, verified parent adapters and handoff state.

This module never starts training, never calls an external GPU provider, and never
claims remote orchestration. All hosted Colab/Kaggle runs remain manual and operator-authorized.
"""

from __future__ import annotations

import hashlib
import math
import re
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Literal

from fastapi import HTTPException
from sqlalchemy import func, select

from backend.app.db.models import TrainingRun
from backend.app.services import adapter_store
from backend.app.services import studio as studio_service
from ml.data_preparation.sft import MODEL, REVISION, SYSTEM
from ml.inference.assets import ROOT

ParentId = Literal["fresh_base", "shared_sft", "shared_cpt"]

TRAINING_QUOTAS = {
    "max_open_handoffs_per_dataset": 1,
    "max_open_handoffs_per_tenant": 2,
    "max_runs_per_tenant_per_day": 10,
    "max_examples_per_run": 100,
    "max_steps_per_run": 200,
    "max_estimated_tokens_per_sample": 1024,
    "max_total_estimated_tokens": 100_000,
}

FAILURE_REASONS = (
    "colab_runtime_disconnected",
    "free_gpu_unavailable",
    "cuda_oom",
    "non_finite_loss",
    "checkpoint_corrupted",
    "parent_adapter_mismatch",
    "operator_interrupted",
    "other",
)

# Measured anchors from TRAINING.md (Colab Tesla T4, 4-bit NF4, rank 8, batch size 1).
_MEASURED_SECONDS_PER_UPDATE_T4 = 2.55
_MIN_SECONDS_PER_UPDATE_T4 = 2.0
_MAX_SECONDS_PER_UPDATE_T4 = 3.5
_MEASURED_PEAK_VRAM_GIB = 3.02
_MIN_FREE_VRAM_GIB = 8.0
_CHAT_TEMPLATE_OVERHEAD_TOKENS = 48
_CHARS_PER_TOKEN = 4.0
_SHA256_RE = re.compile(r"^[a-f0-9]{64}$")


@dataclass(frozen=True)
class SharedParentSpec:
    id: str
    label: str
    version: str
    directory: Path
    adapter_sha256: str
    config_sha256: str | None


SHARED_PARENTS: dict[str, SharedParentSpec] = {
    "shared_sft": SharedParentSpec(
        id="shared_sft",
        label="Shared ESG SFT v1 (esg-sft-20261222-200057)",
        version="esg-sft-20261222-200057",
        directory=ROOT / "data/artifacts/sft/esg-sft-20261222-200057",
        adapter_sha256="a5582a9702d732126ce4b7735a21214ded88dbf94ec0e7316763d146436a2410",
        config_sha256="a8193c803949d7f80764bdc9dd4e42b1d5fc2e5f0d33994b92ed10495ad2467d",
    ),
    "shared_cpt": SharedParentSpec(
        id="shared_cpt",
        label="Shared ESG CPT Stage A (esg-cpt-20261222-192632)",
        version="esg-cpt-20261222-192632",
        directory=ROOT / "data/artifacts/cpt/esg-cpt-20261222-192632",
        adapter_sha256="41a37417ee3d89e543c2ea923ae329f8d63da49de64dec00de85ead53d921a4c",
        config_sha256="9e55b184d172b9bc93880a92b12806b318d609901de8b157ed0d01af05eef0f4",
    ),
}

_ARCHITECTURE = {
    "peft_type": "LORA",
    "task_type": "CAUSAL_LM",
    "r": 8,
    "lora_alpha": 16,
    "target_modules": ["q_proj", "v_proj"],
    "quantization": "4-bit NF4 (FP16 compute)",
}


def fresh_base_lineage() -> dict:
    return {
        "id": "fresh_base",
        "label": "Fresh LoRA on pinned base",
        "version": REVISION[:12],
        "base_model": MODEL,
        "base_revision": REVISION,
        "adapter_sha256": None,
        "config_sha256": None,
        "architecture": dict(_ARCHITECTURE),
    }


def _verify_shared_parent(spec: SharedParentSpec) -> tuple[dict | None, str | None]:
    """Verify a pinned shared parent directory on disk without loading torch."""
    weights_path = spec.directory / adapter_store.WEIGHTS_NAME
    config_path = spec.directory / adapter_store.CONFIG_NAME
    if not spec.directory.is_dir() or spec.directory.is_symlink():
        return None, "Shared parent directory not present locally."
    for path in (weights_path, config_path):
        if path.is_symlink() or not path.is_file():
            return None, f"Missing or unsafe parent file: {path.name}."
    try:
        weights = weights_path.read_bytes()
        actual_sha = hashlib.sha256(weights).hexdigest()
        if actual_sha != spec.adapter_sha256:
            return None, "Parent adapter SHA-256 mismatch."
        studio_service.check_adapter(weights)
        cfg_bytes = config_path.read_bytes()
        _, actual_cfg_sha = adapter_store.validate_adapter_config(cfg_bytes)
        if spec.config_sha256 and actual_cfg_sha != spec.config_sha256:
            return None, "Parent adapter config SHA-256 mismatch."
    except (OSError, ValueError, adapter_store.AdapterStoreError) as exc:
        return None, f"Parent adapter verification failed: {exc}"
    return (
        {
            "id": spec.id,
            "label": spec.label,
            "version": spec.version,
            "base_model": MODEL,
            "base_revision": REVISION,
            "adapter_sha256": actual_sha,
            "config_sha256": actual_cfg_sha,
            "architecture": dict(_ARCHITECTURE),
        },
        None,
    )


def parent_options(*, registry: dict[str, SharedParentSpec] | None = None) -> list[dict]:
    """List supported adapter initialization modes with live local verification status."""
    items = [
        {
            **fresh_base_lineage(),
            "available": True,
            "verified": True,
            "reason": None,
            "recommended_for": "Isolated tenant runs with zero shared weight dependency.",
        }
    ]
    sources = SHARED_PARENTS if registry is None else registry
    for spec in sources.values():
        lineage, err = _verify_shared_parent(spec)
        items.append(
            {
                **(
                    lineage
                    if lineage is not None
                    else {
                        "id": spec.id,
                        "label": spec.label,
                        "version": spec.version,
                        "base_model": MODEL,
                        "base_revision": REVISION,
                        "adapter_sha256": spec.adapter_sha256,
                        "config_sha256": spec.config_sha256,
                        "architecture": dict(_ARCHITECTURE),
                    }
                ),
                "available": lineage is not None,
                "verified": lineage is not None,
                "reason": err,
                "recommended_for": (
                    "Domain-adapted ESG initialization before tenant-specific examples."
                    if spec.id == "shared_sft"
                    else "Stage A ESG prose initialization without Stage B QA bias."
                ),
            }
        )
    return items


def resolve_parent_adapter(
    parent_id: str,
    *,
    registry: dict[str, SharedParentSpec] | None = None,
) -> dict:
    """Validate and return immutable lineage metadata for the selected parent adapter."""
    if parent_id == "fresh_base":
        return fresh_base_lineage()
    sources = SHARED_PARENTS if registry is None else registry
    spec = sources.get(parent_id)
    if spec is None:
        raise HTTPException(422, f"Unknown parent adapter option: {parent_id}")
    lineage, err = _verify_shared_parent(spec)
    if lineage is None:
        raise HTTPException(
            409,
            f"Shared parent adapter '{parent_id}' is unavailable or failed verification: {err}",
        )
    return lineage


def _est_tokens(text: str) -> int:
    if not text:
        return 0
    return max(1, math.ceil(len(text) / _CHARS_PER_TOKEN))


def estimate_training_resources(
    examples: list[dict],
    *,
    preset: str = "conservative",
) -> dict:
    """Estimate dataset size, token counts, T4/L4 training duration and VRAM honestly."""
    epochs, lr = studio_service.PRESETS.get(preset, studio_service.PRESETS["conservative"])
    positive = [r for r in examples if (r.get("example_type") or "positive") == "positive"]
    sys_tokens = _est_tokens(SYSTEM)
    sample_totals: list[int] = []
    prompt_total = 0
    answer_total = 0
    total_chars = 0
    total_bytes = 0
    oversized = 0

    for row in positive:
        quote = str(row.get("quote") or "")
        question = str(row.get("question") or "")
        answer = str(row.get("answer") or "")
        prompt_text = f"Evidence:\n[S1] record (1): {quote}\n\nQuestion: {question}"
        p_tok = sys_tokens + _est_tokens(prompt_text) + _CHAT_TEMPLATE_OVERHEAD_TOKENS
        a_tok = _est_tokens(f"{answer} [S1]")
        s_tok = p_tok + a_tok
        prompt_total += p_tok
        answer_total += a_tok
        sample_totals.append(s_tok)
        total_chars += len(prompt_text) + len(answer)
        total_bytes += len((prompt_text + answer).encode("utf-8"))
        if s_tok > TRAINING_QUOTAS["max_estimated_tokens_per_sample"]:
            oversized += 1

    count = len(positive)
    steps = count * epochs
    total_tokens_per_epoch = sum(sample_totals)
    total_tokens = total_tokens_per_epoch * epochs
    avg_tokens = round(total_tokens_per_epoch / count, 1) if count else 0.0
    max_tokens = max(sample_totals, default=0)

    est_s_t4 = round(steps * _MEASURED_SECONDS_PER_UPDATE_T4, 1) if steps else 0.0
    min_s_t4 = round(steps * _MIN_SECONDS_PER_UPDATE_T4, 1) if steps else 0.0
    max_s_t4 = round(steps * _MAX_SECONDS_PER_UPDATE_T4, 1) if steps else 0.0
    est_s_l4 = round(est_s_t4 / 1.4, 1) if steps else 0.0

    return {
        "preset": preset,
        "epochs": epochs,
        "learning_rate": lr,
        "examples": count,
        "planned_steps": steps,
        "dataset_chars": total_chars,
        "dataset_bytes": total_bytes,
        "token_estimator": "chars_div_4_heuristic",
        "est_prompt_tokens_per_epoch": prompt_total,
        "est_answer_tokens_per_epoch": answer_total,
        "est_total_tokens_per_epoch": total_tokens_per_epoch,
        "est_total_tokens_all_epochs": total_tokens,
        "est_avg_tokens_per_sample": avg_tokens,
        "est_max_tokens_per_sample": max_tokens,
        "oversized_samples": oversized,
        "max_length_limit": TRAINING_QUOTAS["max_estimated_tokens_per_sample"],
        "t4_seconds_estimate": est_s_t4,
        "t4_seconds_range": [min_s_t4, max_s_t4],
        "l4_seconds_estimate_illustrative": est_s_l4,
        "peak_vram_gib_reference": _MEASURED_PEAK_VRAM_GIB,
        "min_free_vram_gib": _MIN_FREE_VRAM_GIB,
        "min_compute_capability": "7.5 (T4 or L4)",
        "planned_cost_label": "Free interactive tier ($0 planned; billing unmeasured)",
        "assumptions": [
            "Token counts use a conservative ~4 chars/token heuristic plus 48 template tokens; "
            "notebook 04 enforces exact Qwen tokenizer <= 1,024 tokens and stops without truncating.",
            "T4 timing assumes ~2.55 s/update measured on our synthetic Colab T4 run "
            "(2.0-3.5 s/update range). Excludes model download, install and checkpoint download.",
            "L4 timing is an unmeasured illustrative ~1.4x speedup vs T4.",
            "Peak VRAM reference (3.02 GiB) is from our 4-bit NF4 rank-8 Stage B Colab T4 run; "
            "minimum 8 GiB free VRAM is required by notebook 04.",
            "Free tier availability is not guaranteed; stop immediately if no free GPU is offered.",
        ],
    }


def check_training_eligibility(
    db,
    *,
    tenant_id,
    dataset_id,
    examples: list[dict],
    preset: str = "conservative",
    quotas: dict[str, int] | None = None,
) -> dict:
    """Evaluate per-dataset and per-tenant training quotas and token eligibility."""
    limits = dict(TRAINING_QUOTAS if quotas is None else quotas)
    now = datetime.now(UTC)
    day_ago = now - timedelta(hours=24)

    open_dataset = int(
        db.scalar(
            select(func.count(TrainingRun.id)).where(
                TrainingRun.dataset_id == dataset_id,
                TrainingRun.status.in_(("queued", "exported")),
            )
        )
        or 0
    )
    open_tenant = int(
        db.scalar(
            select(func.count(TrainingRun.id)).where(
                TrainingRun.tenant_id == tenant_id,
                TrainingRun.status.in_(("queued", "exported")),
            )
        )
        or 0
    )
    daily_tenant = int(
        db.scalar(
            select(func.count(TrainingRun.id)).where(
                TrainingRun.tenant_id == tenant_id,
                TrainingRun.created_at >= day_ago,
            )
        )
        or 0
    )
    est = estimate_training_resources(examples, preset=preset)

    checks = [
        {
            "code": "open_handoffs_dataset",
            "ok": open_dataset < limits["max_open_handoffs_per_dataset"],
            "current": open_dataset,
            "limit": limits["max_open_handoffs_per_dataset"],
            "message": f"{open_dataset}/{limits['max_open_handoffs_per_dataset']} open handoff in this dataset.",
            "action": "Complete or cancel the open handoff in this dataset before queueing another.",
        },
        {
            "code": "open_handoffs_tenant",
            "ok": open_tenant < limits["max_open_handoffs_per_tenant"],
            "current": open_tenant,
            "limit": limits["max_open_handoffs_per_tenant"],
            "message": f"{open_tenant}/{limits['max_open_handoffs_per_tenant']} open handoffs across tenant datasets.",
            "action": "Finish or cancel an existing open handoff in another dataset first.",
        },
        {
            "code": "daily_runs_tenant",
            "ok": daily_tenant < limits["max_runs_per_tenant_per_day"],
            "current": daily_tenant,
            "limit": limits["max_runs_per_tenant_per_day"],
            "message": f"{daily_tenant}/{limits['max_runs_per_tenant_per_day']} runs created in the last 24 hours.",
            "action": "Wait for the 24-hour quota window to roll over or review prior runs.",
        },
        {
            "code": "examples_count",
            "ok": est["examples"] <= limits["max_examples_per_run"],
            "current": est["examples"],
            "limit": limits["max_examples_per_run"],
            "message": f"{est['examples']}/{limits['max_examples_per_run']} positive training examples.",
            "action": "Reduce approved positive training examples to 100 or fewer.",
        },
        {
            "code": "planned_steps",
            "ok": est["planned_steps"] <= limits["max_steps_per_run"],
            "current": est["planned_steps"],
            "limit": limits["max_steps_per_run"],
            "message": f"{est['planned_steps']}/{limits['max_steps_per_run']} planned optimizer steps.",
            "action": "Use the conservative 1-epoch preset or reduce approved examples.",
        },
        {
            "code": "max_sample_tokens",
            "ok": est["oversized_samples"] == 0,
            "current": est["est_max_tokens_per_sample"],
            "limit": limits["max_estimated_tokens_per_sample"],
            "message": (
                f"{est['oversized_samples']} example(s) exceed estimated {limits['max_estimated_tokens_per_sample']} tokens."
                if est["oversized_samples"]
                else f"Estimated max sample length {est['est_max_tokens_per_sample']} <= {limits['max_estimated_tokens_per_sample']} tokens."
            ),
            "action": "Shorten long quotes or answers in Review before queueing.",
        },
        {
            "code": "total_tokens_budget",
            "ok": est["est_total_tokens_all_epochs"] <= limits["max_total_estimated_tokens"],
            "current": est["est_total_tokens_all_epochs"],
            "limit": limits["max_total_estimated_tokens"],
            "message": (
                f"Estimated {est['est_total_tokens_all_epochs']} / "
                f"{limits['max_total_estimated_tokens']} total tokens across epochs."
            ),
            "action": "Switch to conservative preset or reduce dataset size.",
        },
    ]
    return {
        "eligible": all(c["ok"] for c in checks),
        "quotas": limits,
        "usage": {
            "open_handoffs_dataset": open_dataset,
            "open_handoffs_tenant": open_tenant,
            "daily_runs_tenant": daily_tenant,
        },
        "estimate": est,
        "checks": checks,
    }


def validate_result_lineage(
    *,
    run: TrainingRun,
    result_data: dict,
) -> None:
    """Verify base model, revision, parent adapter lineage and checkpoint resume integrity."""
    settings = run.settings or {}
    expected_base = settings.get("base", MODEL)
    expected_rev = settings.get("revision", REVISION)
    parent = settings.get("parent_adapter") or fresh_base_lineage()
    expected_parent_sha = parent.get("adapter_sha256")
    expected_parent_id = parent.get("id", "fresh_base")

    if result_data.get("base_model") is not None and result_data["base_model"] != expected_base:
        raise HTTPException(
            422,
            f"Incompatible base_model: expected {expected_base}, got {result_data['base_model']}.",
        )
    if (
        result_data.get("base_revision") is not None
        and result_data["base_revision"] != expected_rev
    ):
        raise HTTPException(
            422,
            f"Incompatible base_revision: expected {expected_rev}, got {result_data['base_revision']}.",
        )

    reported_parent_sha = result_data.get("parent_adapter_sha256")
    reported_parent_id = result_data.get("parent_adapter_id")
    if expected_parent_id != "fresh_base":
        if not all(
            result_data.get(k)
            for k in ("base_model", "base_revision", "parent_adapter_id", "checkpoint_sha256")
        ):
            raise HTTPException(
                422,
                "Shared-parent reports require base, revision, parent ID and checkpoint digest.",
            )
        if not reported_parent_sha:
            raise HTTPException(
                422,
                f"Report must include parent_adapter_sha256 for parent '{expected_parent_id}'.",
            )
        if reported_parent_sha != expected_parent_sha:
            raise HTTPException(
                422,
                "Parent adapter SHA-256 mismatch against queued lineage.",
            )
        if reported_parent_id is not None and reported_parent_id != expected_parent_id:
            raise HTTPException(
                422,
                f"Parent adapter ID mismatch: expected {expected_parent_id}, got {reported_parent_id}.",
            )
    elif reported_parent_sha is not None or (reported_parent_id not in (None, "fresh_base")):
        raise HTTPException(
            422,
            "Fresh-base run cannot report a parent adapter lineage.",
        )

    resumed_from = result_data.get("resumed_from_step")
    losses = result_data["losses"]
    if resumed_from is not None:
        if resumed_from and (resumed_from >= len(losses) or resumed_from % 10):
            raise HTTPException(422, "Resume must advance from a completed ten-step checkpoint.")
        if resumed_from > settings["steps"]:
            raise HTTPException(
                422,
                "resumed_from_step cannot exceed reported losses or planned steps.",
            )
        if run.report and resumed_from > 0 and resumed_from < len(run.report["losses"]):
            raise HTTPException(
                422,
                f"resumed_from_step ({resumed_from}) is behind last verified checkpoint "
                f"({len(run.report['losses'])}).",
            )

    ckpt_sha = result_data.get("checkpoint_sha256")
    if ckpt_sha is not None and not _SHA256_RE.fullmatch(ckpt_sha):
        raise HTTPException(422, "Invalid checkpoint_sha256 format.")

    parent_ckpt_sha = result_data.get("resumed_from_checkpoint_sha256")
    if (
        resumed_from
        and not parent_ckpt_sha
        and (expected_parent_id != "fresh_base" or (run.report or {}).get("checkpoint_sha256"))
    ):
        raise HTTPException(422, "Missing resumed checkpoint digest.")
    if parent_ckpt_sha is not None:
        if not _SHA256_RE.fullmatch(parent_ckpt_sha):
            raise HTTPException(422, "Invalid resumed_from_checkpoint_sha256 format.")
        prior_ckpt = run.report.get("checkpoint_sha256") if run.report else None
        if prior_ckpt and (
            parent_ckpt_sha != prior_ckpt or resumed_from != len(run.report["losses"])
        ):
            raise HTTPException(
                422,
                "resumed_from_checkpoint_sha256 does not match the last registered checkpoint.",
            )
        if not resumed_from:
            raise HTTPException(
                422,
                "Provide resumed_from_step when specifying resumed_from_checkpoint_sha256.",
            )


def handoff_summary(run: TrainingRun) -> dict:
    """Derive durable manual GPU handoff state and recovery details from run history."""
    planned = int((run.settings or {}).get("steps", 0))
    losses = (run.report or {}).get("losses") or []
    last_step = len(losses)
    events = run.events or []
    checkpoints = [e for e in events if str(e.get("action", "")).startswith("checkpoint ·")]
    exports = [e for e in events if e.get("action") == "exported"]
    failures = [e for e in events if str(e.get("action", "")).startswith("failure ·")]
    last_failure = failures[-1] if failures else None
    last_ckpt = checkpoints[-1] if checkpoints else None

    if run.status == "published":
        state = "published"
    elif run.status == "retired":
        state = "retired"
    elif run.status == "cancelled":
        state = "cancelled_local"
    elif run.status == "candidate":
        state = "completed_candidate"
    elif run.status == "exported":
        if last_failure and (not last_ckpt or last_failure["time"] >= last_ckpt["time"]):
            state = "failed_manual"
        elif last_step > 0:
            state = "checkpoint_recorded"
        else:
            state = "awaiting_manual_gpu"
    else:
        state = "queued_local"

    parent = (run.settings or {}).get("parent_adapter") or fresh_base_lineage()
    return {
        "state": state,
        "remote_orchestration": False,
        "manual_provider": (run.settings or {}).get("provider", "colab"),
        "parent_adapter": parent,
        "last_step": last_step,
        "planned_steps": planned,
        "progress_pct": round((100.0 * last_step / planned), 1) if planned else 0.0,
        "checkpoints_recorded": len(checkpoints),
        "last_checkpoint_sha256": (run.report or {}).get("checkpoint_sha256"),
        "last_checkpoint_at": last_ckpt["time"] if last_ckpt else None,
        "resumed_from_step": (run.report or {}).get("resumed_from_step"),
        "last_failure_reason": last_failure["action"] if last_failure else None,
        "last_failure_time": last_failure["time"] if last_failure else None,
        "export_count": len(exports),
        "recovery_available": run.status == "exported" and last_step > 0 and last_step < planned,
    }
