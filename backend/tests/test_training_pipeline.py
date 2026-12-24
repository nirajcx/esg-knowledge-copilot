"""Unit and PostgreSQL integration tests for Priority 8B tenant training pipeline."""

from __future__ import annotations

import ast
import hashlib
import json
import math
from types import SimpleNamespace
from uuid import uuid4

import pytest
from fastapi import HTTPException

from backend.app.services import adapter_store, studio, training_pipeline
from backend.app.workers.ingest import run_one
from backend.tests.test_postgres import dataset, signin
from backend.tests.test_postgres import platform as platform
from backend.tests.test_postgres import pytestmark as db_only
from ml.data_preparation.sft import MODEL, REVISION


def _synthetic_adapter(seed: int = 1) -> bytes:
    tensors = {}
    offset = 0
    for name, shape in studio.adapter_shapes():
        end = offset + math.prod(shape) * 4
        tensors[name] = dict(dtype="F32", shape=shape, data_offsets=[offset, end])
        offset = end
    header = json.dumps(tensors).encode()
    return len(header).to_bytes(8, "little") + header + bytes([seed]) * offset


def _make_parent_dir(tmp_path, *, seed: int = 9, config_override: dict | None = None):
    pdir = tmp_path / "parent"
    pdir.mkdir(parents=True, exist_ok=True)
    weights = _synthetic_adapter(seed)
    w_sha = hashlib.sha256(weights).hexdigest()
    cfg = adapter_store.canonical_adapter_config()
    if config_override:
        cfg.update(config_override)
    cfg_bytes = json.dumps(cfg).encode()
    c_sha = hashlib.sha256(cfg_bytes).hexdigest()
    (pdir / adapter_store.WEIGHTS_NAME).write_bytes(weights)
    (pdir / adapter_store.CONFIG_NAME).write_bytes(cfg_bytes)
    spec = training_pipeline.SharedParentSpec(
        id="shared_sft",
        label="Synthetic Shared SFT",
        version="syn-sft-v1",
        directory=pdir,
        adapter_sha256=w_sha,
        config_sha256=c_sha,
    )
    return spec, w_sha, c_sha


def test_notebook_04_static_structure_safety_and_parent_support():
    raw = studio.NOTEBOOK.read_text()
    nb = json.loads(raw)
    assert nb["nbformat"] == 4
    for cell in nb["cells"]:
        if cell["cell_type"] == "code":
            assert cell["outputs"] == []
            assert cell["execution_count"] is None
            ast.parse("".join(cell["source"]))
    for switch in (
        "FREE_INTERACTIVE_GPU = False",
        "APPROVED_PRIVATE_HANDOFF = False",
        "RUN_TRAINING = False",
    ):
        assert switch in raw
    assert "PARENT_ADAPTER_DIR" in raw
    assert "sha(config_bytes) != parent_cfg.get" in raw
    assert "parent_adapter_sha256" in raw
    assert "resumed_from_checkpoint_sha256" in raw
    assert "peak_vram_gib" in raw


def test_parent_adapter_verification_rejects_corruption_incompat_and_symlinks(tmp_path):
    spec, _, _ = _make_parent_dir(tmp_path)
    reg = {"shared_sft": spec}
    lineage = training_pipeline.resolve_parent_adapter("shared_sft", registry=reg)
    assert lineage["id"] == "shared_sft"
    assert lineage["adapter_sha256"] == spec.adapter_sha256
    assert lineage["base_revision"] == REVISION

    # Tamper weights -> rejected.
    w_path = spec.directory / adapter_store.WEIGHTS_NAME
    orig = w_path.read_bytes()
    w_path.write_bytes(orig[:-1] + bytes([(orig[-1] + 1) % 256]))
    with pytest.raises(HTTPException) as exc:
        training_pipeline.resolve_parent_adapter("shared_sft", registry=reg)
    assert exc.value.status_code == 409
    w_path.write_bytes(orig)

    # Incompatible architecture in config -> rejected.
    bad_spec, _, _ = _make_parent_dir(
        tmp_path / "bad_r", config_override={"r": 16, "lora_alpha": 32}
    )
    opts = training_pipeline.parent_options(registry={"shared_sft": bad_spec})
    shared_opt = next(o for o in opts if o["id"] == "shared_sft")
    assert shared_opt["available"] is False
    assert shared_opt["verified"] is False
    assert "rank" in shared_opt["reason"].lower()

    # Incompatible base revision -> rejected.
    bad_rev, _, _ = _make_parent_dir(tmp_path / "bad_rev", config_override={"revision": "0" * 40})
    with pytest.raises(HTTPException):
        training_pipeline.resolve_parent_adapter("shared_sft", registry={"shared_sft": bad_rev})

    # Symlinked parent file -> rejected.
    sym_dir = tmp_path / "sym_parent"
    sym_dir.mkdir(parents=True, exist_ok=True)
    (sym_dir / adapter_store.WEIGHTS_NAME).symlink_to(w_path)
    (sym_dir / adapter_store.CONFIG_NAME).write_bytes(
        (spec.directory / adapter_store.CONFIG_NAME).read_bytes()
    )
    sym_spec = training_pipeline.SharedParentSpec(
        id="shared_sft",
        label="Symlink parent",
        version="sym-v1",
        directory=sym_dir,
        adapter_sha256=spec.adapter_sha256,
        config_sha256=spec.config_sha256,
    )
    with pytest.raises(HTTPException) as exc_s:
        training_pipeline.resolve_parent_adapter("shared_sft", registry={"shared_sft": sym_spec})
    assert exc_s.value.status_code == 409

    # Unknown parent ID -> 422.
    with pytest.raises(HTTPException) as exc_u:
        training_pipeline.resolve_parent_adapter("arbitrary_unverified", registry=reg)
    assert exc_u.value.status_code == 422


def test_resource_estimates_and_oversized_detection():
    rows = [
        {
            "example_type": "positive",
            "question": "How often are meters checked?",
            "answer": "weekly",
            "quote": "Meters are checked weekly.",
        },
        {
            "example_type": "negative",
            "question": "Share credentials?",
            "answer": "I cannot disclose credentials.",
            "quote": "",
        },
    ]
    est = training_pipeline.estimate_training_resources(rows, preset="standard")
    assert est["examples"] == 1  # Positive only for notebook 04
    assert est["planned_steps"] == 2
    assert est["t4_seconds_range"][0] <= est["t4_seconds_estimate"] <= est["t4_seconds_range"][1]
    assert est["oversized_samples"] == 0
    assert est["assumptions"]

    huge = [
        {"example_type": "positive", "question": "Q?" * 2000, "answer": "a", "quote": "a" * 3000}
    ]
    est_huge = training_pipeline.estimate_training_resources(huge)
    assert est_huge["oversized_samples"] == 1


def test_adapter_store_manifest_parent_lineage(tmp_path):
    weights = _synthetic_adapter(3)
    sha = hashlib.sha256(weights).hexdigest()
    parent_sha = "f" * 64
    tid, did, rid = uuid4(), uuid4(), uuid4()
    stored = adapter_store.store_adapter(
        tenant_id=tid,
        dataset_id=did,
        run_id=rid,
        weights=weights,
        expected_sha256=sha,
        parent_adapter_id="shared_sft",
        parent_adapter_sha256=parent_sha,
        root=tmp_path,
    )
    assert stored.parent_adapter_id == "shared_sft"
    assert stored.parent_adapter_sha256 == parent_sha

    verified = adapter_store.verify_stored_adapter(
        tenant_id=tid,
        dataset_id=did,
        run_id=rid,
        expected_sha256=sha,
        expected_parent_sha256=parent_sha,
        root=tmp_path,
    )
    assert verified.parent_adapter_sha256 == parent_sha

    with pytest.raises(adapter_store.AdapterStoreError):
        adapter_store.verify_stored_adapter(
            tenant_id=tid,
            dataset_id=did,
            run_id=rid,
            expected_sha256=sha,
            expected_parent_sha256="e" * 64,
            root=tmp_path,
        )


def test_validate_result_lineage_catches_invalid_parent_and_checkpoint():
    parent_sha = "a" * 64
    ckpt_sha = "b" * 64
    shared_run = SimpleNamespace(
        settings={
            "base": MODEL,
            "revision": REVISION,
            "steps": 12,
            "parent_adapter": {
                "id": "shared_sft",
                "adapter_sha256": parent_sha,
            },
        },
        report={"losses": [0.5] * 10, "checkpoint_sha256": ckpt_sha},
    )
    # Missing parent SHA -> 422.
    with pytest.raises(HTTPException):
        training_pipeline.validate_result_lineage(
            run=shared_run, result_data={"losses": [0.5] * 11}
        )
    # Wrong parent SHA -> 422.
    with pytest.raises(HTTPException):
        training_pipeline.validate_result_lineage(
            run=shared_run,
            result_data={"losses": [0.5] * 11, "parent_adapter_sha256": "c" * 64},
        )
    # Wrong base revision -> 422.
    with pytest.raises(HTTPException):
        training_pipeline.validate_result_lineage(
            run=shared_run,
            result_data={
                "losses": [0.5] * 11,
                "parent_adapter_sha256": parent_sha,
                "base_revision": "0" * 40,
            },
        )
    # Resumed checkpoint SHA mismatch -> 422.
    with pytest.raises(HTTPException):
        training_pipeline.validate_result_lineage(
            run=shared_run,
            result_data={
                "losses": [0.5] * 11,
                "parent_adapter_sha256": parent_sha,
                "resumed_from_step": 10,
                "resumed_from_checkpoint_sha256": "d" * 64,
            },
        )
    # Resumed step behind last verified checkpoint -> 422.
    with pytest.raises(HTTPException):
        training_pipeline.validate_result_lineage(
            run=shared_run,
            result_data={
                "losses": [0.5] * 11,
                "parent_adapter_sha256": parent_sha,
                "resumed_from_step": 5,
            },
        )
    # Matching lineage & checkpoint passes.
    training_pipeline.validate_result_lineage(
        run=shared_run,
        result_data={
            "losses": [0.5] * 12,
            "base_model": MODEL,
            "base_revision": REVISION,
            "checkpoint_sha256": "3" * 64,
            "parent_adapter_id": "shared_sft",
            "parent_adapter_sha256": parent_sha,
            "resumed_from_step": 10,
            "resumed_from_checkpoint_sha256": ckpt_sha,
        },
    )


@db_only
def test_studio_shared_parent_checkpoint_failure_recovery_and_quotas(
    platform, monkeypatch, tmp_path
):
    monkeypatch.setattr(studio, "reserved_keys", lambda: {"global holdout"})
    spec, parent_sha, _ = _make_parent_dir(tmp_path / "parents")
    monkeypatch.setattr(training_pipeline, "SHARED_PARENTS", {"shared_sft": spec})
    client, _, worker, _ = platform
    client.app.state.settings.adapter_store_dir = str(tmp_path / "store")
    monkeypatch.setattr(client.app.state.settings, "enable_inference", False)

    admin = signin(platform)
    staff = signin(platform, "northwind.analyst")
    other = signin(platform, "contoso.admin")
    key = dataset(client, admin, "finance")
    url = "/api/studio/" + key

    # Pipeline RBAC and honesty flag.
    assert client.get(url + "/pipeline", headers=staff).status_code == 403
    assert client.get(url + "/pipeline", headers=other).status_code == 404
    pipe = client.get(url + "/pipeline?preset=conservative", headers=admin).json()
    assert pipe["remote_orchestration"] is False
    shared_opt = next(p for p in pipe["parent_adapters"] if p["id"] == "shared_sft")
    assert shared_opt["available"] is True and shared_opt["adapter_sha256"] == parent_sha

    content = "Monthly meter logs are checked by Operations."
    job = client.post(
        f"/api/datasets/{key}/files", headers=admin, files={"file": ("meter.txt", content)}
    ).json()
    assert run_one(worker)
    client.post(
        url + "/reserve",
        headers=admin,
        json={"questions": ["Who checks meter logs?", "What is the football score?"]},
    )
    csv_data = "question,answer,quote,source_file,page\n" + "".join(
        f"Check meter detail {i}?,Operations,{content},meter.txt,1\n" for i in range(11)
    )
    client.post(
        f"{url}/pairs/{job['id']}/files",
        headers=admin,
        files={"file": ("pairs.csv", csv_data)},
    )
    state = client.get(url, headers=admin).json()
    for ex in state["examples"]:
        rev = client.get(url, headers=admin).json()["revision"]
        client.post(
            f"{url}/review/{ex['id']}", headers=admin, json={"revision": rev, "action": "approve"}
        )

    # Queue run initialized from verified shared_sft parent.
    rev = client.get(url, headers=admin).json()["revision"]
    queued = client.post(
        url + "/queue",
        headers=admin,
        json={
            "revision": rev,
            "provider": "colab",
            "preset": "conservative",
            "parent_adapter": "shared_sft",
            "rights_confirmed": True,
        },
    )
    assert queued.status_code == 200, queued.text
    run = queued.json()
    assert run["settings"]["parent_adapter"]["id"] == "shared_sft"
    assert run["settings"]["parent_adapter"]["adapter_sha256"] == parent_sha
    assert run["handoff"]["state"] == "queued_local"
    assert run["handoff"]["remote_orchestration"] is False

    runpath = f"{url}/runs/{run['id']}"
    # Export preserves parent lineage without leaking private files.
    handoff = client.post(runpath + "/export", headers=admin).json()
    assert handoff["snapshot"]["settings"]["parent_adapter"]["adapter_sha256"] == parent_sha

    weights = _synthetic_adapter(5)
    w_sha = hashlib.sha256(weights).hexdigest()
    ckpt_sha = "1" * 64
    base_report = {
        "run_id": run["id"],
        "digest": run["digest"],
        "provider": "colab",
        "gpu": "T4",
        "seconds": 25.0,
        "losses": [0.4] * 10,
        "adapter_sha256": w_sha,
        "base_model": MODEL,
        "base_revision": REVISION,
        "parent_adapter_id": "shared_sft",
        "parent_adapter_sha256": parent_sha,
        "checkpoint_sha256": ckpt_sha,
        "peak_vram_gib": 3.05,
    }

    def reg(report_dict, cfg_bytes=None):
        files = {
            "report": ("report.json", json.dumps(report_dict)),
            "adapter": ("adapter_model.safetensors", weights),
        }
        if cfg_bytes is not None:
            files["config"] = ("adapter_config.json", cfg_bytes)
        return client.post(runpath + "/result/files", headers=admin, files=files)

    # Missing or wrong parent SHA rejected (422).
    missing_parent = {k: v for k, v in base_report.items() if k != "parent_adapter_sha256"}
    assert reg(missing_parent).status_code == 422
    assert reg({**base_report, "parent_adapter_sha256": "9" * 64}).status_code == 422

    # Incompatible uploaded adapter_config.json rejected (422).
    bad_cfg = json.dumps({**adapter_store.canonical_adapter_config(), "r": 32}).encode()
    assert reg(base_report, cfg_bytes=bad_cfg).status_code == 422

    # Valid step-10 checkpoint succeeds and records handoff progress.
    good_cfg = json.dumps(adapter_store.canonical_adapter_config()).encode()
    step10 = reg(base_report, cfg_bytes=good_cfg)
    assert step10.status_code == 200, step10.text
    assert step10.json()["handoff"]["state"] == "checkpoint_recorded"
    assert step10.json()["handoff"]["last_checkpoint_sha256"] == ckpt_sha
    assert step10.json()["handoff"]["recovery_available"] is True

    # Record manual Colab disconnect failure WITHOUT discarding step-10 checkpoint.
    fail_res = client.post(
        runpath + "/failure",
        headers=admin,
        json={"reason": "colab_runtime_disconnected", "step": 10, "notes": "Runtime idle timeout"},
    )
    assert fail_res.status_code == 200, fail_res.text
    assert fail_res.json()["handoff"]["state"] == "failed_manual"
    assert fail_res.json()["handoff"]["last_step"] == 10
    assert fail_res.json()["handoff"]["recovery_available"] is True

    # Resume with wrong prior checkpoint SHA fails (422).
    final_bad = {
        **base_report,
        "losses": [0.4] * 10 + [0.32],
        "seconds": 30.0,
        "resumed_from_step": 10,
        "resumed_from_checkpoint_sha256": "2" * 64,
    }
    assert reg(final_bad).status_code == 422
    for omitted in (
        "resumed_from_checkpoint_sha256",
        "parent_adapter_id",
        "base_revision",
        "base_model",
        "checkpoint_sha256",
    ):
        incomplete = {**final_bad, "resumed_from_checkpoint_sha256": ckpt_sha}
        incomplete.pop(omitted)
        assert reg(incomplete).status_code == 422

    # Resume with verified checkpoint SHA, matching prefix & parent completes candidate!
    final_ok = {
        **final_bad,
        "resumed_from_checkpoint_sha256": ckpt_sha,
        "checkpoint_sha256": "3" * 64,
    }
    done = reg(final_ok)
    assert done.status_code == 200, done.text
    assert done.json()["status"] == "candidate"
    assert done.json()["handoff"]["state"] == "completed_candidate"
    assert done.json()["handoff"]["resumed_from_step"] == 10

    # Stored adapter manifest preserves parent lineage.
    verified = adapter_store.verify_stored_adapter(
        tenant_id=client.get("/api/auth/me", headers=admin).json()["tenant_id"],
        dataset_id=key,
        run_id=run["id"],
        expected_sha256=w_sha,
        expected_parent_sha256=parent_sha,
        root=tmp_path / "store",
    )
    assert verified.parent_adapter_id == "shared_sft"

    # Quota limit enforcement (daily runs tenant -> 429).
    monkeypatch.setitem(training_pipeline.TRAINING_QUOTAS, "max_runs_per_tenant_per_day", 1)
    rev = client.get(url, headers=admin).json()["revision"]
    quota_res = client.post(
        url + "/queue",
        headers=admin,
        json={
            "revision": rev,
            "provider": "colab",
            "preset": "conservative",
            "parent_adapter": "fresh_base",
            "rights_confirmed": True,
        },
    )
    assert quota_res.status_code == 429
    assert "quota" in quota_res.text.lower() or "eligibility" in quota_res.text.lower()
