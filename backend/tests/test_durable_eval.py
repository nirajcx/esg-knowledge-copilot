"""Integration and unit tests for durable short-transaction Studio evaluation jobs."""

from __future__ import annotations

import hashlib
import json
import math
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from uuid import UUID

import pytest
from fastapi import HTTPException
from sqlalchemy.orm import Session

from backend.app.db.models import CandidateEvaluation
from backend.app.services import auto_eval, eval_runner, releases, studio
from backend.app.workers.ingest import run_one
from backend.tests.test_postgres import dataset, signin
from backend.tests.test_postgres import platform as platform
from backend.tests.test_postgres import pytestmark as db_only
from ml.inference.adapters import AdapterManager


def _synthetic_adapter(seed: int = 1) -> bytes:
    tensors = {}
    offset = 0
    for name, shape in studio.adapter_shapes():
        end = offset + math.prod(shape) * 4
        tensors[name] = dict(dtype="F32", shape=shape, data_offsets=[offset, end])
        offset = end
    header = json.dumps(tensors).encode()
    return len(header).to_bytes(8, "little") + header + bytes([seed]) * offset


def test_eval_categories_and_incomplete_auto_eval_gate():
    assert len(auto_eval.EVAL_CATEGORIES) == 12
    for required in (
        "domain_knowledge",
        "customer_data",
        "exact_numeric",
        "calculation",
        "follow_up",
        "ambiguous",
        "not_found",
        "off_topic_refusal",
        "prompt_injection",
        "privacy_pii",
        "cross_tenant_isolation",
        "new_upload",
    ):
        assert required in auto_eval.EVAL_CATEGORIES

    incomplete = SimpleNamespace(
        status="candidate",
        report={"adapter_sha256": "a" * 64},
        evaluation={
            "evaluation_source": "auto_local",
            "execution_completed": False,
            "baseline_run_id": None,
            "review_passed": True,
            "hard_blockers": [],
            "overridable_blockers": [],
        },
    )
    with pytest.raises(HTTPException) as exc:
        releases.verify_publish_gate(incomplete, None, enforce_baseline=True)
    assert exc.value.status_code == 409
    assert "incomplete" in exc.value.detail.lower()


@db_only
def test_durable_eval_short_tx_cancel_lease_and_retry(platform, monkeypatch, tmp_path):
    monkeypatch.setattr(studio, "reserved_keys", lambda: {"original case"})
    client, owner, worker, _ = platform
    settings = client.app.state.settings
    settings.adapter_store_dir = str(tmp_path)
    settings.enable_inference = True

    class FakeMgr:
        def generate_base(self, messages):
            return "Base reply without citation."

        def generate_tenant(self, key, messages, *, store_root=None, blocking=False):
            return "Candidate reply without citation."

    client.app.state.adapter_manager = AdapterManager(backend_factory=FakeMgr)
    # Bypass PEFT wrapper for lightweight unit execution of eval_runner.
    client.app.state.adapter_manager.generate_base = lambda msgs: "Base reply."
    client.app.state.adapter_manager.generate_tenant = lambda *a, **kw: "Candidate reply."

    admin = signin(platform)
    staff = signin(platform, "northwind.analyst")
    key = dataset(client, admin, "finance")
    url = "/api/studio/" + key

    job = client.post(
        f"/api/datasets/{key}/files",
        headers=admin,
        files={"file": ("doc.txt", "Facilities submit monthly meter logs by day 5.")},
    ).json()
    assert run_one(worker)
    client.post(
        url + "/reserve",
        headers=admin,
        json={"questions": ["When are meter logs submitted?", "Who audits meter logs?"]},
    )
    client.post(url + "/generate/" + job["id"], headers=admin)
    state = client.get(url, headers=admin).json()
    draft = state["examples"][0]
    client.post(
        url + "/review/" + draft["id"],
        headers=admin,
        json={"revision": state["revision"], "action": "approve"},
    )
    state = client.get(url, headers=admin).json()
    weights = _synthetic_adapter(7)
    sha = hashlib.sha256(weights).hexdigest()
    run = client.post(
        url + "/queue",
        headers=admin,
        json={
            "revision": state["revision"],
            "provider": "colab",
            "preset": "conservative",
            "rights_confirmed": True,
        },
    ).json()
    client.post(url + f"/runs/{run['id']}/export", headers=admin)
    report = {
        "run_id": run["id"],
        "digest": run["digest"],
        "provider": "colab",
        "gpu": "T4",
        "seconds": 2.0,
        "losses": [0.3],
        "adapter_sha256": sha,
    }
    reg = client.post(
        url + f"/runs/{run['id']}/result/files",
        headers=admin,
        files={
            "report": ("report.json", json.dumps(report)),
            "adapter": ("adapter_model.safetensors", weights),
        },
    )
    assert reg.status_code == 200, reg.text
    ov = client.get(url, headers=admin).json()
    ev_row = next(r for r in ov["runs"] if r["id"] == run["id"])["evaluations"][0]
    ev_id = UUID(ev_row["id"])
    assert ev_row["result"]["execution_completed"] is True
    assert ev_row["result"]["job_state"] == "completed"
    assert ev_row["result"]["progress"] == {"done": 2, "total": 2}
    assert ev_row["result"]["attempts"] == 1

    # Completed evaluation cannot be cancelled (409).
    cancel_url = f"{url}/runs/{run['id']}/evaluations/{ev_id}/cancel"
    assert client.post(cancel_url, headers=staff).status_code == 403
    assert client.post(cancel_url, headers=admin).status_code == 409

    # Test stale-lease recovery and active-lease skip using owner session.
    actor = UUID(client.get("/api/auth/me", headers=admin).json()["id"])
    with Session(owner) as db, db.begin():
        ev = db.get(CandidateEvaluation, ev_id)
        ev.result = {
            **ev.result,
            "execution_completed": False,
            "job_state": "running",
            "attempts": 1,
            "lease_until": (datetime.now(UTC) + timedelta(minutes=5)).isoformat(),
        }
    # Active lease prevents duplicate concurrent claim.
    assert eval_runner._claim(client.app.state, actor, ev_id) is None

    # Expired lease allows safe reclaim & recovery.
    with Session(owner) as db, db.begin():
        ev = db.get(CandidateEvaluation, ev_id)
        ev.result = {
            **ev.result,
            "lease_until": (datetime.now(UTC) - timedelta(minutes=1)).isoformat(),
        }
    current = eval_runner._claim(client.app.state, actor, ev_id)
    assert current["attempt"] == 2
    assert not eval_runner._heartbeat(client.app.state, actor, ev_id, 1, 1, 2)
    eval_runner._fail(client.app.state, actor, ev_id, 1, "stale")
    with Session(owner) as db:
        assert db.get(CandidateEvaluation, ev_id).result["job_state"] == "running"
    eval_runner._fail(client.app.state, actor, ev_id, 2, "transient", retryable=True)
    eval_runner.run_comparison(client.app.state, actor, ev_id)
    with Session(owner) as db:
        ev = db.get(CandidateEvaluation, ev_id)
        assert ev.result["job_state"] == "completed"
        assert ev.result["attempts"] == 3
        assert ev.result["execution_completed"] is True
        assert ev.result["comparison"]["candidate"]["calls"] == 2

    # Max retries exceeded transitions cleanly to terminal 'failed'.
    with Session(owner) as db, db.begin():
        ev = db.get(CandidateEvaluation, ev_id)
        ev.result = {
            **ev.result,
            "execution_completed": False,
            "job_state": "retryable",
            "attempts": 3,
            "max_attempts": 3,
            "lease_until": None,
        }
    assert eval_runner._claim(client.app.state, actor, ev_id) is None
    with Session(owner) as db:
        assert db.get(CandidateEvaluation, ev_id).result["job_state"] == "failed"

    # Cancellation stops pending job cleanly.
    with Session(owner) as db, db.begin():
        ev = db.get(CandidateEvaluation, ev_id)
        ev.result = {**ev.result, "job_state": "queued", "attempts": 0}
    res = client.post(cancel_url, headers=admin)
    assert res.status_code == 200
    assert res.json()["result"]["job_state"] == "cancelled"
    assert eval_runner._claim(client.app.state, actor, ev_id) is None

    # The cancelled row remains an audit record, not a permanent retry blocker.
    retry = client.post(f"{url}/runs/{run['id']}/compare", headers=admin)
    assert retry.status_code == 202
    assert retry.json()["id"] != str(ev_id)
    with Session(owner) as db:
        assert db.get(CandidateEvaluation, ev_id).result["job_state"] == "cancelled"
        assert db.get(CandidateEvaluation, UUID(retry.json()["id"])).result["execution_completed"]
