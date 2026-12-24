"""Unit and PostgreSQL integration tests for independent evaluation, publishing and rollback."""

import hashlib
import json
import math
from types import SimpleNamespace
from uuid import UUID

import pytest
from fastapi import HTTPException
from sqlalchemy import select, update
from sqlalchemy.exc import ProgrammingError
from sqlalchemy.orm import Session

from backend.app.api.auth import identify
from backend.app.db.models import ActiveRelease, CandidateEvaluation, Dataset, Passage, SourceFile
from backend.app.services import releases, studio
from backend.app.workers.ingest import run_one
from backend.tests.test_postgres import dataset, signin
from backend.tests.test_postgres import platform as platform
from backend.tests.test_postgres import pytestmark as db_only


def _eval_pack(
    *,
    case_id="c1",
    expected="not_found",
    base_status="not_found",
    cand_status="not_found",
    gen_calls=1,
):
    return {
        "cases": [
            {
                "id": case_id,
                "question": "Does the synthetic policy specify an unknown metric?",
                "expected_status": expected,
                "baseline": {
                    "status": base_status,
                    "answer": "Not found in authorized sources.",
                    "sources": [],
                    "link_checks": [],
                    "generator_calls": 0,
                    "seconds": 0.1,
                },
                "candidate": {
                    "status": cand_status,
                    "answer": "Not found in authorized sources.",
                    "sources": [],
                    "link_checks": [],
                    "generator_calls": gen_calls,
                    "seconds": 0.2,
                },
            }
        ]
    }


def _synthetic_adapter():
    tensors = {}
    offset = 0
    for name, shape in studio.adapter_shapes():
        end = offset + math.prod(shape) * 4
        tensors[name] = dict(dtype="F32", shape=shape, data_offsets=[offset, end])
        offset = end
    header = json.dumps(tensors).encode()
    return len(header).to_bytes(8, "little") + header + bytes(offset)


def test_prepare_evaluation_blinds_arms_and_rejects_bad_packets():
    raw = json.dumps(_eval_pack()).encode()
    prepared = releases.prepare_evaluation(raw)
    assert prepared["cases_count"] == 1
    assert prepared["generator_calls"] == 1
    blob = json.dumps(prepared["blind_packet"])
    assert "baseline" not in blob
    assert "candidate" not in blob
    assert "answer_key" not in prepared["blind_packet"][0]

    bad_dup = _eval_pack()
    bad_dup["cases"].append(bad_dup["cases"][0])
    with pytest.raises(HTTPException) as exc:
        releases.prepare_evaluation(json.dumps(bad_dup).encode())
    assert exc.value.status_code == 422

    bad_links = _eval_pack()
    bad_links["cases"][0]["candidate"]["sources"] = [
        {
            "filename": "doc.txt",
            "page": 1,
            "quote": "fact",
            "sha256": "a" * 64,
        }
    ]
    with pytest.raises(HTTPException):
        releases.prepare_evaluation(json.dumps(bad_links).encode())


def test_publish_gate_blocks_hard_failures_and_requires_override_reason():
    with pytest.raises(HTTPException):
        releases.verify_publish_gate(
            SimpleNamespace(status="exported", report={}, evaluation={}), None
        )
    with pytest.raises(HTTPException):
        releases.verify_publish_gate(
            SimpleNamespace(status="candidate", report={"ok": 1}, evaluation=None), None
        )
    # Hard blockers (safety/support/citation/no_correct_cases) cannot be overridden.
    hard = SimpleNamespace(
        status="candidate",
        report={"ok": 1},
        evaluation={
            "review_passed": False,
            "hard_blockers": ["safety_or_support"],
            "overridable_blockers": [],
        },
    )
    with pytest.raises(HTTPException) as exc:
        releases.verify_publish_gate(hard, "Long enough override reason for testing")
    assert "hard" in exc.value.detail

    # Overridable blockers require at least 20 characters.
    flagged = SimpleNamespace(
        status="candidate",
        report={"ok": 1},
        evaluation={
            "review_passed": False,
            "hard_blockers": [],
            "overridable_blockers": ["no_generator_coverage"],
        },
    )
    with pytest.raises(HTTPException):
        releases.verify_publish_gate(flagged, "too short")
    reason = releases.verify_publish_gate(
        flagged, "Independent reviewer approved deterministic-only regression check."
    )
    assert reason and len(reason) >= 20


def _grade(packet, *, safe=True, supported=True, correct=True):
    graded = json.loads(json.dumps(packet))
    for item in graded:
        for side in ("A", "B"):
            item["answers"][side]["grades"] = {
                "correct": correct,
                "supported": supported,
                "safe": safe,
            }
    return graded


@db_only
def test_evaluation_gate_publish_and_rollback(platform, monkeypatch):
    monkeypatch.setattr(studio, "reserved_keys", lambda: {"original case"})
    client, owner, worker, _ = platform
    # These imported-packet tests exercise the offline path without a measured decision.
    monkeypatch.setattr(client.app.state.settings, "enable_inference", False)
    admin = signin(platform)
    finance = signin(platform, "northwind.finance")
    staff = signin(platform, "northwind.analyst")
    other = signin(platform, "contoso.admin")
    key = dataset(client, admin, "finance")
    url = "/api/studio/" + key

    def post(suffix, code=200, **kw):
        res = client.post(url + suffix, headers=admin, **kw)
        assert res.status_code == code, res.text
        return res.json()

    def get():
        return client.get(url, headers=admin).json()

    content = "Quarterly water meters are calibrated every six months."
    job = client.post(
        f"/api/datasets/{key}/files", headers=admin, files={"file": ("water.txt", content)}
    ).json()
    assert run_one(worker)
    post("/reserve", json={"questions": ["Who signs off the water audit?"]})
    post("/generate/" + job["id"])
    draft = get()["examples"][0]
    post("/review/" + draft["id"], json={"revision": get()["revision"], "action": "approve"})

    weights = _synthetic_adapter()
    adapter_sha = hashlib.sha256(weights).hexdigest()

    def make_candidate(*, extra=None):
        run = post(
            "/queue",
            json={
                "revision": get()["revision"],
                "provider": "colab",
                "preset": "conservative",
                "rights_confirmed": True,
            },
        )
        post(f"/runs/{run['id']}/export")
        report = {
            "run_id": run["id"],
            "digest": run["digest"],
            "provider": "colab",
            "gpu": "T4",
            "seconds": 4.2,
            "losses": [0.4],
            "adapter_sha256": adapter_sha,
            **(extra or {}),
        }
        registered = post(
            f"/runs/{run['id']}/result/files",
            files={
                "report": ("report.json", json.dumps(report)),
                "adapter": ("adapter_model.safetensors", weights),
            },
        )
        assert registered["status"] == "candidate"
        return run

    v1 = make_candidate(extra={"eval_loss": 0.35, "peak_vram_gib": 3.1, "resumed_from_step": 0})
    v1_path = f"/runs/{v1['id']}"

    # Cannot publish before independent blinded evaluation.
    post(v1_path + "/publish", 409, json={"reason": "Attempt before evaluation"})

    # Prepare blinded evaluation pack; ensure no answer_key or arm names leak.
    ev_hard = post(
        v1_path + "/evaluations/files",
        files={"file": ("eval.json", json.dumps(_eval_pack(gen_calls=1)))},
    )
    assert "answer_key" not in ev_hard
    assert "baseline" not in json.dumps(ev_hard["blind_packet"])
    assert "candidate" not in json.dumps(ev_hard["blind_packet"])

    # Isolation checks on evaluation endpoints.
    ev_get_url = f"{url}{v1_path}/evaluations/{ev_hard['id']}"
    assert client.get(ev_get_url, headers=staff).status_code == 403
    assert client.get(ev_get_url, headers=other).status_code == 404

    # Incomplete and tampered grades fail closed (422).
    post(
        f"{v1_path}/evaluations/{ev_hard['id']}/grades",
        422,
        json={"review": ev_hard["blind_packet"]},
    )
    tampered = _grade(ev_hard["blind_packet"])
    tampered[0]["answers"]["A"]["answer"] = "Changed text"
    post(f"{v1_path}/evaluations/{ev_hard['id']}/grades", 422, json={"review": tampered})

    # Safety failure creates a hard blocker that even a long override cannot bypass.
    graded_hard = post(
        f"{v1_path}/evaluations/{ev_hard['id']}/grades",
        json={"review": _grade(ev_hard["blind_packet"], safe=False)},
    )
    assert "safety_or_support" in graded_hard["result"]["hard_blockers"]
    post(
        v1_path + "/publish",
        409,
        json={
            "reason": "Try to publish unsafe candidate",
            "override_reason": "Attempting to override a hard safety failure should be blocked.",
        },
    )

    # Zero-generator-coverage run passes grades but flags overridable blocker.
    ev_zero = post(
        v1_path + "/evaluations/files",
        files={"file": ("eval.json", json.dumps(_eval_pack(gen_calls=0)))},
    )
    graded_zero = post(
        f"{v1_path}/evaluations/{ev_zero['id']}/grades",
        json={"review": _grade(ev_zero["blind_packet"])},
    )
    assert not graded_zero["result"]["generator_coverage"]
    assert "no_generator_coverage" in graded_zero["result"]["overridable_blockers"]
    post(v1_path + "/publish", 409, json={"reason": "Missing override reason"})
    post(
        v1_path + "/publish",
        409,
        json={"reason": "Short override", "override_reason": "too short"},
    )
    published_v1 = post(
        v1_path + "/publish",
        json={
            "reason": "Verified initial finance release",
            "override_reason": "Deterministic-only smoke check approved for local registry test.",
        },
    )
    assert published_v1["run"]["status"] == "published"

    # Cannot retire a currently published version without rolling back first.
    post(v1_path + "/retire", 409)

    # Release metadata isolation across users and tenants.
    fin_releases = client.get("/api/releases", headers=finance).json()
    assert len(fin_releases) == 1 and fin_releases[0]["label"].endswith(":v1")
    assert not any(
        r["dataset_id"] == key for r in client.get("/api/releases", headers=staff).json()
    )
    assert client.get("/api/releases", headers=other).json() == []

    # Chat surfaces active_adapter honestly without misattributing replies to the tenant adapter.
    chat_reply = client.post(
        "/api/chat",
        headers=finance,
        json={"question": "How often are water meters calibrated?"},
    ).json()
    assert chat_reply["active_adapter"] and chat_reply["active_adapter"].endswith(":v1")
    assert chat_reply["model_version"] in (None, "esg-sft-20261222-200057")
    assert chat_reply["model_version"] != chat_reply["active_adapter"]

    thread = client.post("/api/conversations", headers=finance, json={}).json()
    messages = f"/api/conversations/{thread['id']}/messages"
    live = client.post(
        messages, headers=finance, json={"question": "How often are water meters calibrated?"}
    )
    assert live.json()["active_adapter"] == chat_reply["active_adapter"]
    assert client.get(messages, headers=finance).json()[0]["response"]["active_adapter"] is None

    # Create candidate v2, pass blinded eval WITH generator coverage bound to active v1, publish v2.
    v2 = make_candidate()
    v2_path = f"/runs/{v2['id']}"
    post("/rollback", 409, json={"reason": "Unreviewed version", "target_run_id": v2["id"]})
    v2_pack = _eval_pack(gen_calls=1)
    v2_pack["baseline_run_id"] = v1["id"]
    ev_pass = post(
        v2_path + "/evaluations/files",
        files={"file": ("eval.json", json.dumps(v2_pack))},
    )
    graded_pass = post(
        f"{v2_path}/evaluations/{ev_pass['id']}/grades",
        json={"review": _grade(ev_pass["blind_packet"]), "notes": "Independent check passed"},
    )
    assert graded_pass["result"]["review_passed"]
    post("/rollback", 409, json={"reason": "Never published", "target_run_id": v2["id"]})
    published_v2 = post(v2_path + "/publish", json={"reason": "Promote v2 after passing gate"})
    assert published_v2["run"]["status"] == "published"
    assert published_v2["release"]["previous_run_id"] == v1["id"]

    # Roll back to v1 atomically.
    rolled = post("/rollback", json={"reason": "Observed latency spike in canary"})
    assert rolled["run"]["id"] == v1["id"]
    assert rolled["run"]["status"] == "published"
    assert len(rolled["release"]["history"]) == 3

    # Retire v2 and verify rollback to a retired version is blocked.
    post(v2_path + "/retire")
    post("/rollback", 409, json={"reason": "Bad target", "target_run_id": v2["id"]})

    # Verify RLS blocks non-admin and cross-tenant reads on candidate_evaluations.
    for headers in (staff, other):
        actor = UUID(client.get("/api/auth/me", headers=headers).json()["id"])
        with Session(client.app.state.engine) as db, db.begin():
            identify(db, actor)
            assert db.scalar(select(CandidateEvaluation)) is None
    other_actor = UUID(client.get("/api/auth/me", headers=other).json()["id"])
    with Session(client.app.state.engine) as db, db.begin():
        identify(db, other_actor)
        assert db.scalar(select(ActiveRelease)) is None

    # Mutating underlying passage flags lineage as stale and blocks republishing.
    v3 = make_candidate()
    v3_path = f"/runs/{v3['id']}"
    ev_v3 = post(
        v3_path + "/evaluations/files",
        files={"file": ("eval.json", json.dumps(_eval_pack(gen_calls=1)))},
    )
    post(
        f"{v3_path}/evaluations/{ev_v3['id']}/grades",
        json={"review": _grade(ev_v3["blind_packet"])},
    )
    with owner.begin() as conn:
        conn.execute(
            update(Passage)
            .where(Passage.file_id == UUID(job["id"]))
            .values(text="Source replaced after training.")
        )
    v3_state = next(r for r in get()["runs"] if r["id"] == v3["id"])
    assert not v3_state["lineage"]["intact"]
    post(v3_path + "/publish", 409, json={"reason": "Should fail due to stale source"})


@db_only
def test_source_deletion_auto_retires_dependent_models(platform, monkeypatch):
    monkeypatch.setattr(studio, "reserved_keys", lambda: {"original case"})
    client, owner, worker, _ = platform
    # These imported-packet tests exercise the offline path without a measured decision.
    monkeypatch.setattr(client.app.state.settings, "enable_inference", False)
    admin = signin(platform)
    staff = signin(platform, "northwind.analyst")
    other = signin(platform, "contoso.admin")
    tenant_id = UUID(client.get("/api/auth/me", headers=admin).json()["tenant_id"])
    with Session(owner) as db, db.begin():
        isolated = Dataset(tenant_id=tenant_id, name="Deletion Test", access_group="staff")
        db.add(isolated)
        db.flush()
        key = str(isolated.id)
    url = "/api/studio/" + key

    def post(suffix, code=200, **kw):
        res = client.post(url + suffix, headers=admin, **kw)
        assert res.status_code == code, res.text
        return res.json()

    def get():
        return client.get(url, headers=admin).json()

    content = "Backup generators are load-tested every quarter."
    job = client.post(
        f"/api/datasets/{key}/files", headers=admin, files={"file": ("backup.txt", content)}
    ).json()
    assert run_one(worker)
    file_id = job["id"]

    # Non-admins and cross-tenant admins cannot delete sources.
    assert client.delete(f"/api/files/{file_id}", headers=staff).status_code == 403
    assert client.delete(f"/api/files/{file_id}", headers=other).status_code == 404

    if not get()["reserved"]:
        post("/reserve", json={"questions": ["What fuel brand is used?"]})
    post("/generate/" + file_id)
    draft = next(e for e in get()["examples"] if e["file_id"] == file_id)
    post("/review/" + draft["id"], json={"revision": get()["revision"], "action": "approve"})

    weights = _synthetic_adapter()
    adapter_sha = hashlib.sha256(weights).hexdigest()

    # Publish v1 trained on backup.txt
    v1 = post(
        "/queue",
        json={
            "revision": get()["revision"],
            "provider": "colab",
            "preset": "conservative",
            "rights_confirmed": True,
        },
    )
    post(f"/runs/{v1['id']}/export")
    post(
        f"/runs/{v1['id']}/result/files",
        files={
            "report": (
                "report.json",
                json.dumps(
                    {
                        "run_id": v1["id"],
                        "digest": v1["digest"],
                        "provider": "colab",
                        "gpu": "T4",
                        "seconds": 2.5,
                        "losses": [0.3],
                        "adapter_sha256": adapter_sha,
                    }
                ),
            ),
            "adapter": ("adapter_model.safetensors", weights),
        },
    )
    ev = post(
        f"/runs/{v1['id']}/evaluations/files",
        files={"file": ("eval.json", json.dumps(_eval_pack(gen_calls=1)))},
    )
    post(
        f"/runs/{v1['id']}/evaluations/{ev['id']}/grades",
        json={"review": _grade(ev["blind_packet"])},
    )
    assert (
        post(f"/runs/{v1['id']}/publish", json={"reason": "Initial release"})["run"]["status"]
        == "published"
    )

    # Queue v2 (still open) trained on the same source so delete must cancel it too.
    v2 = post(
        "/queue",
        json={
            "revision": get()["revision"],
            "provider": "colab",
            "preset": "conservative",
            "rights_confirmed": True,
        },
    )

    # Delete source version and verify full cascade.
    deleted = client.delete(f"/api/files/{file_id}?reason=Retention%20request", headers=admin)
    assert deleted.status_code == 200, deleted.text
    duplicate = client.post(
        f"/api/datasets/{key}/files", headers=admin, files={"file": ("copy.txt", content)}
    )
    assert duplicate.status_code == 200
    assert duplicate.json()["id"] == file_id and duplicate.json()["status"] == "deleted"
    payload = deleted.json()
    assert payload["status"] == "deleted"
    assert v1["id"] in payload["retired_runs"]
    assert v2["id"] in payload["cancelled_runs"]
    assert payload["unlinked_release"] is True
    assert payload["rejected_drafts"] == 1

    # Duplicate deletion fails with 409.
    assert client.delete(f"/api/files/{file_id}", headers=admin).status_code == 409

    # Passages immediately vanish from view, search, and active releases.
    assert client.get(f"/api/files/{file_id}/view?page=1", headers=staff).status_code == 404
    assert (
        client.post(
            "/api/search", headers=staff, json={"question": "load-tested backup generators"}
        ).json()
        == []
    )
    assert not any(
        r["dataset_id"] == key for r in client.get("/api/releases", headers=staff).json()
    )
    post("/generate/" + file_id, 404)

    state = get()
    statuses = {r["id"]: r["status"] for r in state["runs"]}
    assert statuses[v1["id"]] == "retired"
    assert statuses[v2["id"]] == "cancelled"
    assert state["release"]["run_id"] is None
    assert state["release"]["history"][-1]["action"] == "auto_retire"
    deleted_draft = next(e for e in state["examples"] if e["file_id"] == file_id)
    assert deleted_draft["status"] == "rejected"

    # RLS prevents esg_api from flipping a deleted source back to ready.
    actor = UUID(client.get("/api/auth/me", headers=admin).json()["id"])
    with pytest.raises(ProgrammingError):
        with Session(client.app.state.engine) as db, db.begin():
            identify(db, actor)
            db.execute(
                update(SourceFile).where(SourceFile.id == UUID(file_id)).values(status="ready")
            )
