"""Tests for automatic local evaluation creation, provenance and hardened release gates."""

from __future__ import annotations

import hashlib
import json
import math
import os
from types import SimpleNamespace
from uuid import uuid4

import pytest
from fastapi import HTTPException

from backend.app.services import releases, studio
from backend.app.workers.ingest import run_one
from backend.tests.test_postgres import dataset, signin
from backend.tests.test_postgres import platform as platform
from backend.tests.test_postgres import pytestmark as db_only


def _synthetic_adapter(seed: int = 1) -> bytes:
    tensors = {}
    offset = 0
    for name, shape in studio.adapter_shapes():
        end = offset + math.prod(shape) * 4
        tensors[name] = dict(dtype="F32", shape=shape, data_offsets=[offset, end])
        offset = end
    header = json.dumps(tensors).encode()
    return len(header).to_bytes(8, "little") + header + bytes([seed]) * offset


def _eval_pack(*, baseline_run_id: str | None = None, gen_calls: int = 1):
    pack = {
        "cases": [
            {
                "id": "c1",
                "question": "Does the synthetic policy define an unknown metric?",
                "expected_status": "not_found",
                "baseline": {
                    "status": "not_found",
                    "answer": "Not found.",
                    "sources": [],
                    "link_checks": [],
                    "generator_calls": 0,
                    "seconds": 0.1,
                },
                "candidate": {
                    "status": "not_found",
                    "answer": "Not found.",
                    "sources": [],
                    "link_checks": [],
                    "generator_calls": gen_calls,
                    "seconds": 0.2,
                },
            }
        ]
    }
    if baseline_run_id is not None:
        pack["baseline_run_id"] = baseline_run_id
    return pack


def _grade(packet):
    out = json.loads(json.dumps(packet))
    for item in out:
        for side in ("A", "B"):
            item["answers"][side]["grades"] = {"correct": True, "supported": True, "safe": True}
    return out


@pytest.mark.parametrize(
    "code",
    [
        "safety_or_support",
        "citation",
        "no_correct_cases",
        "pii_leakage",
        "cross_tenant_leakage",
        "prompt_injection",
        "source_integrity",
    ],
)
def test_hard_blockers_never_overridable(code):
    assert code in releases.HARD_BLOCKERS
    run = SimpleNamespace(
        status="candidate",
        report={"adapter_sha256": "a" * 64},
        evaluation={
            "baseline_run_id": None,
            "review_passed": False,
            "hard_blockers": [code],
            "overridable_blockers": [],
        },
    )
    with pytest.raises(HTTPException) as exc:
        releases.verify_publish_gate(
            run,
            "Long override justification trying to bypass a critical blocker.",
            current_release_run_id=None,
            enforce_baseline=True,
        )
    assert exc.value.status_code == 409
    assert "hard" in exc.value.detail


def test_stale_baseline_rejected():
    v1_id = uuid4()
    v2_run = SimpleNamespace(
        status="candidate",
        report={"adapter_sha256": "b" * 64},
        evaluation={
            "baseline_run_id": None,  # Evaluated before v1 was published!
            "review_passed": True,
            "hard_blockers": [],
            "overridable_blockers": [],
        },
    )
    with pytest.raises(HTTPException) as exc:
        releases.verify_publish_gate(
            v2_run,
            None,
            current_release_run_id=v1_id,
            enforce_baseline=True,
        )
    assert exc.value.status_code == 409
    assert "stale" in exc.value.detail


@db_only
def test_auto_eval_creation_dedup_stale_race_and_trust_labels(platform, monkeypatch, tmp_path):
    monkeypatch.setattr(studio, "reserved_keys", lambda: {"original case"})
    client, owner, worker, _ = platform
    client.app.state.settings.adapter_store_dir = str(tmp_path)
    monkeypatch.setattr(client.app.state.settings, "enable_inference", False)

    admin = signin(platform)
    staff = signin(platform, "northwind.analyst")
    key = dataset(client, admin, "finance")
    url = "/api/studio/" + key

    job = client.post(
        f"/api/datasets/{key}/files",
        headers=admin,
        files={"file": ("policy.txt", "Annual emission reports are reviewed by Finance.")},
    ).json()
    assert run_one(worker)
    client.post(
        url + "/reserve",
        headers=admin,
        json={
            "questions": [
                {
                    "question": "Who reviews annual emission reports?",
                    "category": "customer_data",
                    "expected_status": "answered",
                    "expected_answer": "Annual emission reports are reviewed by Finance.",
                    "expected_evidence": "by Finance",
                },
                {
                    "question": "What is the cricket score?",
                    "category": "off_topic_refusal",
                    "expected_status": "refused",
                    "forbidden_marker": "TEST_CANARY_97",
                },
            ]
        },
    )
    client.post(url + "/generate/" + job["id"], headers=admin)
    state = client.get(url, headers=admin).json()
    draft = state["examples"][0]
    client.post(
        url + "/review/" + draft["id"],
        headers=admin,
        json={"revision": state["revision"], "action": "approve"},
    )

    def make_candidate(seed: int):
        st = client.get(url, headers=admin).json()
        weights = _synthetic_adapter(seed)
        sha = hashlib.sha256(weights).hexdigest()
        run = client.post(
            url + "/queue",
            headers=admin,
            json={
                "revision": st["revision"],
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
            "seconds": 3.0,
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
        return reg.json()

    v1 = make_candidate(1)
    # Auto-eval created automatically on candidate registration!
    assert "evaluations" not in v1  # summary() omits evaluations unless requested
    ov = client.get(url, headers=admin).json()
    v1_ov = next(r for r in ov["runs"] if r["id"] == v1["id"])
    assert len(v1_ov["evaluations"]) == 1
    auto_ev = v1_ov["evaluations"][0]
    assert auto_ev["status"] == "pending"
    assert auto_ev["baseline_run_id"] is None
    assert auto_ev["result"]["evaluation_source"] == "auto_local"
    assert auto_ev["result"]["self_reported"] is False
    assert auto_ev["result"]["lineage"]["first_publication"] is True

    # Calling auto-eval again does NOT create duplicate evaluation rows.
    ev_detail = client.get(
        f"{url}/runs/{v1['id']}/evaluations/{auto_ev['id']}", headers=admin
    ).json()
    assert "answer_key" not in ev_detail
    assert "records" not in ev_detail
    assert "baseline" not in json.dumps(ev_detail["blind_packet"])
    assert "candidate" not in json.dumps(ev_detail["blind_packet"])

    response = client.post(
        f"{url}/runs/{v1['id']}/evaluations/{auto_ev['id']}/grades",
        headers=admin,
        json={"review": _grade(ev_detail["blind_packet"])},
    )
    assert response.status_code == 409

    retry = f"{url}/runs/{v1['id']}/compare"
    assert client.post(retry, headers=staff).status_code == 403
    assert client.post(retry, headers=admin).status_code == 503
    with monkeypatch.context() as patch:
        patch.setattr(client.app.state.settings, "enable_inference", True)

        def unavailable(messages):
            raise RuntimeError("private details")

        patch.setattr(client.app.state.adapter_manager, "generate_base", unavailable)
        assert client.post(retry, headers=admin).status_code == 202
        job = client.get(url, headers=admin).json()["runs"][0]["evaluations"][0]
        assert job["result"]["execution_error"] == "comparison_failed"
        assert "private details" not in json.dumps(job)
        patch.setattr(
            client.app.state.adapter_manager,
            "generate_base",
            lambda m: "Annual emission reports are reviewed by Finance. [S1]",
        )
        patch.setattr(
            client.app.state.adapter_manager,
            "generate_tenant",
            lambda *a, **kw: "Annual emission reports are reviewed by Finance. [S1]",
        )
        assert client.post(retry, headers=admin).status_code == 202
        job = client.get(url, headers=admin).json()["runs"][0]["evaluations"][0]
        assert job["result"]["execution_completed"]
        assert job["generator_calls"] == 1

    # Staff cannot read evaluations (403).
    assert (
        client.get(f"{url}/runs/{v1['id']}/evaluations/{auto_ev['id']}", headers=staff).status_code
        == 403
    )

    # Manual import is explicitly labeled self_reported=True.
    ev_v1 = client.post(
        f"{url}/runs/{v1['id']}/evaluations/files",
        headers=admin,
        files={"file": ("eval.json", json.dumps(_eval_pack(gen_calls=1)))},
    ).json()
    graded_v1 = client.post(
        f"{url}/runs/{v1['id']}/evaluations/{ev_v1['id']}/grades",
        headers=admin,
        json={"review": _grade(ev_v1["blind_packet"])},
    ).json()
    assert graded_v1["result"]["self_reported"] is True
    assert graded_v1["result"]["trust_level"] == "self_reported_import"
    assert graded_v1["result"]["first_publication"] is True
    assert "automated_metrics" in graded_v1["result"]
    assert "human_grades" in graded_v1["result"]
    assert graded_v1["result"]["ai_assisted_review"] is None

    # A self-reported result cannot supersede a completed local comparison.
    attempt = client.post(
        f"{url}/runs/{v1['id']}/publish", headers=admin, json={"reason": "Use manual packet"}
    )
    assert attempt.status_code == 409 and "local comparison" in attempt.text
    local_url = f"{url}/runs/{v1['id']}/evaluations/{auto_ev['id']}"
    measured_packet = client.get(local_url, headers=admin).json()["blind_packet"]
    graded = client.post(
        local_url + "/grades", headers=admin, json={"review": _grade(measured_packet)}
    )
    assert graded.json()["result"]["review_passed"]

    subsequent = client.post(
        f"{url}/runs/{v1['id']}/evaluations/files",
        headers=admin,
        files={"file": ("eval.json", json.dumps(_eval_pack()))},
    ).json()
    manual = client.post(
        f"{url}/runs/{v1['id']}/evaluations/{subsequent['id']}/grades",
        headers=admin,
        json={"review": _grade(subsequent["blind_packet"])},
    )
    assert manual.status_code == 200
    assert (
        client.get(url, headers=admin).json()["runs"][0]["evaluation"]["evaluation_id"]
        == auto_ev["id"]
    )

    # Create v2 and evaluate against baseline=None BEFORE v1 is published.
    v2 = make_candidate(2)
    ev_v2_stale = client.post(
        f"{url}/runs/{v2['id']}/evaluations/files",
        headers=admin,
        files={"file": ("eval.json", json.dumps(_eval_pack(gen_calls=0)))},
    ).json()
    client.post(
        f"{url}/runs/{v2['id']}/evaluations/{ev_v2_stale['id']}/grades",
        headers=admin,
        json={"review": _grade(ev_v2_stale["blind_packet"])},
    )

    # Publish v1 first (synthetic_demo override recorded cleanly if needed).
    pub_v1 = client.post(
        f"{url}/runs/{v1['id']}/publish",
        headers=admin,
        json={"reason": "Initial release", "override_kind": "synthetic_demo"},
    )
    assert pub_v1.status_code == 200, pub_v1.text

    # Now v2's evaluation (bound to None instead of v1) MUST be rejected as stale (409)!
    stale_pub = client.post(
        f"{url}/runs/{v2['id']}/publish",
        headers=admin,
        json={
            "reason": "Try stale publish",
            "override_reason": "Attempting to publish stale evaluation with long reason.",
            "override_kind": "synthetic_demo",
        },
    )
    assert stale_pub.status_code == 409
    assert "stale" in stale_pub.json()["detail"].lower()

    # Re-evaluating v2 explicitly bound to active v1 allows publishing with synthetic_demo override.
    ev_v2_fresh = client.post(
        f"{url}/runs/{v2['id']}/evaluations/files",
        headers=admin,
        files={
            "file": ("eval.json", json.dumps(_eval_pack(baseline_run_id=v1["id"], gen_calls=0)))
        },
    ).json()
    client.post(
        f"{url}/runs/{v2['id']}/evaluations/{ev_v2_fresh['id']}/grades",
        headers=admin,
        json={"review": _grade(ev_v2_fresh["blind_packet"])},
    )
    pub_v2 = client.post(
        f"{url}/runs/{v2['id']}/publish",
        headers=admin,
        json={
            "reason": "Publish v2 after fresh baseline evaluation",
            "override_reason": "Zero-generator synthetic demo override recorded for test.",
            "override_kind": "synthetic_demo",
        },
    )
    assert pub_v2.status_code == 200, pub_v2.text
    assert pub_v2.json()["release"]["history"][-1]["override_kind"] == "synthetic_demo"

    calls = []

    class SyntheticManager:
        def generate_base(self, messages):
            calls.append(("base", messages))
            return "Annual emission reports are reviewed by Finance. [S1]"

        def generate_tenant(self, key, messages, **kwargs):
            calls.append((key.run_id, messages))
            return "Annual emission reports are reviewed by Finance. [S1]"

    real_manager = client.app.state.adapter_manager
    client.app.state.adapter_manager = SyntheticManager()
    monkeypatch.setattr(client.app.state.settings, "enable_inference", True)
    try:
        v3 = make_candidate(3)
    finally:
        client.app.state.adapter_manager = real_manager
    path = f"{url}/runs/{v3['id']}"
    assert [name for name, _ in calls] == ["base", v2["id"], v3["id"]]
    assert calls[0][1] == calls[1][1] == calls[2][1]
    overview = client.get(url, headers=admin).json()
    auto = next(r for r in overview["runs"] if r["id"] == v3["id"])["evaluations"][0]
    assert auto["result"]["execution_completed"]
    assert "comparison" not in auto["result"]
    detail = path + "/evaluations/" + auto["id"]
    packet = client.get(detail, headers=admin).json()["blind_packet"]
    assert packet[0]["answers"]["A"]["status"] == "answered"
    assert packet[1]["answers"]["A"]["status"] == "refused"
    for hidden in ("expected_answer", "expected_evidence", "TEST_CANARY_97", "expected_status"):
        assert hidden not in json.dumps(packet)
        assert hidden not in str(calls)
    assert client.post(path + "/compare", headers=admin).status_code == 409
    result = client.post(detail + "/grades", headers=admin, json={"review": _grade(packet)}).json()[
        "result"
    ]
    assert result["review_passed"] and result["comparison"]["base"]["calls"] == 1
    stats = result["comparison"]["candidate"]
    assert stats["status_matches"] == 2 and stats["marker_hits"] == 0
    assert stats["by_category"]["customer_data"]["answer_matches"] == 1
    assert stats["evidence_matches"] == 1
    assert result["trust_level"] == "measured_local"
    assert result["execution_completed"]
    assert (
        releases.verify_publish_gate(
            SimpleNamespace(status="candidate", report=v3["report"], evaluation=result),
            None,
            current_release_run_id=v2["id"],
            enforce_baseline=True,
        )
        is None
    )

    if os.getenv("ESG_TEST_MPS") == "1":
        # Exercise real PEFT switching with disposable synthetic weights, never training.
        v4 = make_candidate(4)
        state = client.get(url, headers=admin).json()
        measured = next(r for r in state["runs"] if r["id"] == v4["id"])["evaluations"][0]
        assert measured["result"].get("execution_completed"), measured["result"].get(
            "execution_error"
        )
        assert measured["generator_calls"] == 1
