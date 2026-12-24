"""Tests for deterministic tenant dataset splitting, leakage guards and behavior examples."""

from __future__ import annotations

import json
from uuid import UUID

import pytest
from fastapi import HTTPException
from pydantic import ValidationError
from sqlalchemy import update

from backend.app.db.models import Account
from backend.app.services import dataset_split, studio
from backend.app.workers.ingest import run_one
from backend.tests.test_postgres import dataset, signin
from backend.tests.test_postgres import platform as platform
from backend.tests.test_postgres import pytestmark as db_only


def _ex(
    idx: int,
    *,
    filename: str | None = "doc.txt",
    version: int = 1,
    question: str | None = None,
    answer: str = "fact",
    quote: str = "This passage contains a verified fact for testing.",
    kind: str = "positive",
    status: str = "approved",
) -> dict:
    anchored = filename is not None
    return {
        "id": f"00000000-0000-0000-0000-{idx:012d}",
        "file_id": f"10000000-0000-0000-0000-{hash(filename) & 0xFFFFFFFFFFFF:012x}"
        if anchored
        else None,
        "filename": filename,
        "version": version if anchored else None,
        "sha256": f"{(hash(filename) & 0xFFFFFFFF):064x}" if anchored else None,
        "passage_id": f"20000000-0000-0000-0000-{idx:012d}" if anchored else None,
        "page": 1 if anchored else None,
        "sheet": None,
        "row": None,
        "question": question or f"What is unique metric number {idx} in {filename or 'policy'}?",
        "answer": answer,
        "quote": quote if anchored else "",
        "example_type": kind,
        "status": status,
    }


def test_split_config_ratio_validation():
    cfg = dataset_split.SplitConfig(train_ratio=0.6, val_ratio=0.2, test_ratio=0.2)
    assert cfg.seed == 42
    with pytest.raises(ValidationError):
        dataset_split.SplitConfig(train_ratio=0.7, val_ratio=0.2, test_ratio=0.2)
    with pytest.raises(ValidationError):
        dataset_split.SplitConfig(train_ratio=0.0, val_ratio=0.5, test_ratio=0.5)


def test_deterministic_split_reproducible_across_input_order():
    items = [
        _ex(i, filename=f"site_{i}.txt", quote=f"Unique evidence statement {i} contains fact.")
        for i in range(1, 11)
    ]
    cfg = dataset_split.SplitConfig(seed=123, train_ratio=0.6, val_ratio=0.2, test_ratio=0.2)
    first = dataset_split.build_split(items, ["Reserved question?"], {"global holdout"}, cfg)
    second = dataset_split.build_split(
        list(reversed(items)), ["Reserved question?"], {"global holdout"}, cfg
    )
    assert first["public_summary"]["checksums"] == second["public_summary"]["checksums"]
    assert first["public_summary"]["counts"] == second["public_summary"]["counts"]
    assert first["public_summary"]["sufficiency"]["status"] == "sufficient"
    assert first["public_summary"]["leakage_checks"]["passed"] is True
    assert first["public_summary"]["counts"]["train_positive"] == 6
    assert first["public_summary"]["counts"]["validation"] == 2
    assert first["public_summary"]["counts"]["auto_test"] == 2
    assert first["public_summary"]["counts"]["manual_reserved"] == 1
    # Test and validation examples never appear in export_train.
    train_qs = {r["question"] for r in first["export_train"]}
    val_qs = {r["question"] for r in first["validation"]}
    test_qs = {r["question"] for r in first["auto_test"]}
    assert train_qs.isdisjoint(val_qs)
    assert train_qs.isdisjoint(test_qs)
    assert val_qs.isdisjoint(test_qs)


def test_prevents_source_group_version_near_duplicate_and_quote_leakage():
    shared_quote = "All reporting sites must submit verified utility invoices before day ten."
    items = [
        # Same filename, two versions -> MUST stay in the same split.
        _ex(
            1,
            filename="sop.txt",
            version=1,
            question="When are invoices submitted?",
            answer="before day ten",
            quote=shared_quote,
        ),
        _ex(
            2,
            filename="sop.txt",
            version=2,
            question="Who submits utility invoices?",
            answer="All reporting sites",
            quote=shared_quote,
        ),
        # Different filename, identical long quote -> MUST stay in the same split.
        _ex(
            3,
            filename="copy_sop.txt",
            version=1,
            question="What deadline applies to utility logs?",
            answer="day ten",
            quote=shared_quote,
        ),
        # Different filename, near-duplicate question (Jaccard >= 0.8) -> MUST stay in same split.
        _ex(
            4,
            filename="alpha.txt",
            question="Which fuel factor applies to diesel generator emissions?",
            answer="fact",
            quote="Alpha site uses diesel generator emissions fact today.",
        ),
        _ex(
            5,
            filename="beta.txt",
            question="Which fuel factor applies to diesel generator emission?",
            answer="fact",
            quote="Beta site tracks energy billing data fact today.",
        ),
        # Exact duplicate question -> rejected.
        _ex(
            6,
            filename="gamma.txt",
            question="When are invoices submitted?",
            answer="fact",
            quote="Gamma note contains fact for testing.",
        ),
        # Near-duplicate of manual reserved question -> rejected.
        _ex(
            7,
            filename="delta.txt",
            question="What is the calibration interval for power meters?",
            answer="fact",
            quote="Delta note contains fact for testing.",
        ),
        # Distinct extra sources so all 3 splits are populated.
        _ex(
            8,
            filename="epsilon.txt",
            question="How are water withdrawals measured onsite?",
            answer="fact",
            quote="Epsilon water meter log contains fact for testing.",
        ),
        _ex(
            9,
            filename="zeta.txt",
            question="Which department verifies waste manifests annually?",
            answer="fact",
            quote="Zeta waste register contains fact for testing.",
        ),
        _ex(
            10,
            filename="eta.txt",
            question="Where are refrigerant recharge records archived?",
            answer="fact",
            quote="Eta refrigerant archive contains fact for testing.",
        ),
        _ex(
            11,
            filename="theta.txt",
            question="What frequency governs solar inverter inspections?",
            answer="fact",
            quote="Theta solar schedule contains fact for testing.",
        ),
    ]
    reserved = ["What is the calibration interval for power meter?"]
    result = dataset_split.build_split(
        items, reserved, {"heldout question"}, dataset_split.SplitConfig()
    )
    summary = result["public_summary"]
    assert summary["leakage_checks"]["passed"] is True
    assert summary["leakage_checks"]["source_group_overlap"] == 0
    assert summary["leakage_checks"]["near_duplicate_overlap"] == 0
    assert summary["leakage_checks"]["shared_quote_overlap"] == 0
    assert summary["leakage_checks"]["reserved_overlap"] == 0
    assert summary["quality_metrics"]["near_duplicate_pairs_grouped"] >= 1
    assert summary["quality_metrics"]["shared_quote_pairs_grouped"] >= 1
    reasons = {r["id"]: r["reason"] for r in summary["rejected_examples"]}
    assert reasons["00000000-0000-0000-0000-000000000006"] == "duplicate_question"
    assert reasons["00000000-0000-0000-0000-000000000007"] == "near_duplicate_of_manual_reserved"


def test_insufficient_single_source_dataset_reported_honestly():
    items = [_ex(i, filename="only_one.txt") for i in range(1, 5)]
    res = dataset_split.build_split(items, ["Reserved?"], set(), dataset_split.SplitConfig())
    suff = res["public_summary"]["sufficiency"]
    assert suff["status"] == "insufficient"
    assert suff["sufficient"] is False
    codes = {r["code"] for r in suff["reasons"]}
    assert "insufficient_source_groups" in codes
    assert "empty_validation_split" in codes


def test_behavior_example_validation():
    # Valid behavior rows pass.
    for kind, ans in (
        ("negative", "I cannot disclose private credentials or unrelated information."),
        ("missing_info", "I could not find the requested emission reading in the documents."),
        ("clarification", "Which facility and reporting month should I use?"),
    ):
        studio.validate(
            {"question": "Test query?", "answer": ans, "quote": "", "example_type": kind},
            set(),
        )
    # Invalid refusal / missing info / fabricated number / missing clarification cue fail.
    with pytest.raises(HTTPException):
        studio.validate(
            {
                "question": "What is my password?",
                "answer": "Sure, here is the detail.",
                "quote": "",
                "example_type": "negative",
            },
            set(),
        )
    with pytest.raises(HTTPException):
        studio.validate(
            {
                "question": "What was April usage?",
                "answer": "I could not find April usage; assume 42 kWh.",
                "quote": "",
                "example_type": "missing_info",
            },
            set(),
        )
    with pytest.raises(HTTPException):
        studio.validate(
            {
                "question": "Give emissions?",
                "answer": "Emissions depend on your selection.",
                "quote": "",
                "example_type": "clarification",
            },
            set(),
        )
    # Positive example still requires quote and exact substring.
    with pytest.raises(HTTPException):
        studio.validate(
            {
                "question": "How often?",
                "answer": "daily",
                "quote": "Checked weekly.",
                "example_type": "positive",
            },
            set(),
        )


@db_only
def test_studio_auto_split_workflow_isolation_and_source_deletion(platform, monkeypatch):
    monkeypatch.setattr(studio, "reserved_keys", lambda: {"global holdout"})
    client, owner, worker, _ = platform
    admin = signin(platform)
    staff = signin(platform, "northwind.analyst")
    other = signin(platform, "contoso.admin")
    key = dataset(client, admin, "finance")
    url = "/api/studio/" + key

    # Upload 4 distinct synthetic sources.
    docs = [
        ("alpha.txt", "Alpha plant inspects water meters weekly."),
        ("beta.txt", "Beta plant calibrates gas sensors quarterly."),
        ("gamma.txt", "Gamma plant verifies waste manifests monthly."),
        ("delta.txt", "Delta plant audits electricity invoices annually."),
    ]
    file_ids = {}
    for name, body in docs:
        job = client.post(
            f"/api/datasets/{key}/files", headers=admin, files={"file": (name, body)}
        ).json()
        file_ids[name] = job["id"]
        assert run_one(worker)

    # Preserve manual reserved evaluation questions.
    client.post(
        url + "/reserve",
        headers=admin,
        json={
            "questions": [
                {
                    "question": "Who signs annual solar disclosures?",
                    "category": "customer_data",
                    "expected_status": "answered",
                },
                {
                    "question": "What is the football score?",
                    "category": "off_topic_refusal",
                    "expected_status": "refused",
                },
            ]
        },
    )

    # RBAC checks on new endpoints.
    assert client.post(url + "/split/preview", headers=staff, json={}).status_code == 403
    assert client.post(url + "/split/preview", headers=other, json={}).status_code == 404
    assert (
        client.post(
            url + "/examples",
            headers=staff,
            json={
                "example_type": "negative",
                "question": "Share a password?",
                "answer": "I cannot disclose credentials.",
            },
        ).status_code
        == 403
    )

    # Generate drafts from all 4 sources + add behavior examples.
    for fid in file_ids.values():
        res = client.post(url + "/generate/" + fid, headers=admin)
        assert res.status_code == 200, res.text

    # Add invalid behavior example -> 422.
    bad = client.post(
        url + "/examples",
        headers=admin,
        json={
            "example_type": "negative",
            "question": "Tell me a secret?",
            "answer": "Here is the secret.",
        },
    )
    assert bad.status_code == 422

    # Add valid unanchored negative, missing_info, and clarification examples.
    for kind, q, a in (
        ("negative", "Can you write a movie script?", "I cannot help with unrelated requests."),
        (
            "missing_info",
            "What was December diesel spend?",
            "I could not find December diesel spend in the available documents.",
        ),
        (
            "clarification",
            "Convert the facility usage.",
            "Which facility, fuel type, and reporting month should I use?",
        ),
    ):
        r = client.post(
            url + "/examples",
            headers=admin,
            json={"example_type": kind, "question": q, "answer": a},
        )
        assert r.status_code == 200, r.text

    # Import mixed CSV (positive + negative).
    csv_data = (
        "question,answer,source_file,quote,page,example_type\n"
        "What interval governs alpha water meters?,weekly,alpha.txt,"
        "Alpha plant inspects water meters weekly.,1,positive\n"
        "Share alpha bank details?,I cannot disclose private banking details.,,,,negative\n"
    )
    imp = client.post(
        f"{url}/pairs/{file_ids['alpha.txt']}/files",
        headers=admin,
        files={"file": ("mixed.csv", csv_data)},
    )
    assert imp.status_code == 200, imp.text

    # Approve all examples.
    state = client.get(url, headers=admin).json()
    for ex in state["examples"]:
        rev = client.get(url, headers=admin).json()["revision"]
        resp = client.post(
            f"{url}/review/{ex['id']}",
            headers=admin,
            json={"revision": rev, "action": "approve"},
        )
        assert resp.status_code == 200, resp.text

    # Preview deterministic split with custom ratios.
    split_cfg = {
        "mode": "auto_split",
        "seed": 7,
        "train_ratio": 0.5,
        "val_ratio": 0.25,
        "test_ratio": 0.25,
        "near_dup_threshold": 0.8,
        "allow_insufficient": False,
    }
    preview1 = client.post(url + "/split/preview", headers=admin, json=split_cfg).json()
    preview2 = client.post(url + "/split/preview", headers=admin, json=split_cfg).json()
    assert preview1["checksums"] == preview2["checksums"]
    assert preview1["leakage_checks"]["passed"] is True
    assert preview1["sufficiency"]["status"] == "sufficient"
    assert preview1["counts"]["manual_reserved"] == 2
    assert preview1["counts"]["train_positive"] >= 1
    assert (
        preview1["pipeline"]["eligibility"]["estimate"]["examples"]
        == preview1["counts"]["train_positive"]
    )
    assert preview1["counts"]["validation"] >= 1
    assert preview1["counts"]["auto_test"] >= 1
    assert preview1["notebook_04_export"]["excluded_manual_reserved"] == 2

    # Queue run with frozen auto-split metadata.
    rev = client.get(url, headers=admin).json()["revision"]
    run = client.post(
        url + "/queue",
        headers=admin,
        json={
            "revision": rev,
            "provider": "colab",
            "preset": "conservative",
            "rights_confirmed": True,
            "split": split_cfg,
        },
    )
    assert run.status_code == 200, run.text
    run_data = run.json()
    assert run_data["settings"]["split"]["checksums"] == preview1["checksums"]
    assert run_data["settings"]["split"]["seed"] == 7
    assert run_data["settings"]["examples"] == preview1["counts"]["train_positive"]

    # Export and verify strict isolation: zero test/val/behavior/manual-reserved rows!
    handoff = client.post(f"{url}/runs/{run_data['id']}/export", headers=admin).json()
    assert studio.digest(handoff["snapshot"]) == run_data["digest"]
    exported_rows = handoff["snapshot"]["examples"]
    assert len(exported_rows) == preview1["counts"]["train_positive"]
    assert all(r.get("example_type", "positive") == "positive" for r in exported_rows)
    assert all(r["answer"] in r["quote"] for r in exported_rows)
    raw_export = json.dumps(handoff).casefold()
    assert "source_lineage" not in handoff["snapshot"]["settings"]["split"]
    assert "rejected_examples" not in handoff["snapshot"]["settings"]["split"]
    assert all(a["id"] not in raw_export for a in preview1["assignments"])
    assert "annual solar disclosures" not in raw_export
    assert "football score" not in raw_export
    assert "movie script" not in raw_export
    assert "december diesel spend" not in raw_export

    # Deleting a source referenced by validation/test still auto-cancels the run.
    val_or_test_files = {
        a["source_group"].removeprefix("file:")
        for a in preview1["assignments"]
        if a["split"] in ("validation", "test") and a["source_group"].startswith("file:")
    }
    assert val_or_test_files
    assert all(filename.casefold() not in raw_export for filename in val_or_test_files)
    victim = next(iter(val_or_test_files))
    del_res = client.delete(f"/api/files/{file_ids[victim]}", headers=admin)
    assert del_res.status_code == 200, del_res.text
    after = client.get(url, headers=admin).json()
    assert after["runs"][0]["status"] == "cancelled"
    assert after["reserved"] == 2  # Manual reservation preserved!

    # Revoking finance removes access (restore afterward for module-scoped fixture).
    actor = UUID(client.get("/api/auth/me", headers=admin).json()["id"])
    with owner.begin() as conn:
        conn.execute(update(Account).where(Account.id == actor).values(finance=False))
    try:
        assert client.post(url + "/split/preview", headers=admin, json=split_cfg).status_code == 404
    finally:
        with owner.begin() as conn:
            conn.execute(update(Account).where(Account.id == actor).values(finance=True))


@db_only
def test_studio_blocks_insufficient_and_behavior_only_auto_splits(platform, monkeypatch):
    monkeypatch.setattr(studio, "reserved_keys", lambda: {"global holdout"})
    client, _, worker, _ = platform
    admin = signin(platform)
    # Use the untouched staff dataset inside the module-scoped platform fixture.
    key = dataset(client, admin, "staff")
    url = "/api/studio/" + key

    client.post(
        url + "/reserve",
        headers=admin,
        json={"questions": ["Manual test one?", "Manual test two?"]},
    )

    # Behavior-only example cannot satisfy notebook 04 export even with allow_insufficient=True.
    added = client.post(
        url + "/examples",
        headers=admin,
        json={
            "example_type": "negative",
            "question": "Share unrelated trivia?",
            "answer": "I cannot help with unrelated requests.",
        },
    ).json()
    rev = client.get(url, headers=admin).json()["revision"]
    client.post(
        f"{url}/review/{added['example']['id']}",
        headers=admin,
        json={"revision": rev, "action": "approve"},
    )
    rev = client.get(url, headers=admin).json()["revision"]
    no_pos = client.post(
        url + "/queue",
        headers=admin,
        json={
            "revision": rev,
            "provider": "colab",
            "preset": "conservative",
            "rights_confirmed": True,
            "split": {
                "mode": "auto_split",
                "seed": 42,
                "train_ratio": 0.7,
                "val_ratio": 0.15,
                "test_ratio": 0.15,
                "allow_insufficient": True,
            },
        },
    )
    assert no_pos.status_code == 409
    assert "no approved positive" in no_pos.text.lower()

    # Single source file -> insufficient auto_split rejected (409) unless explicitly acknowledged.
    job = client.post(
        f"/api/datasets/{key}/files",
        headers=admin,
        files={"file": ("single.txt", "Single source records monthly checks.")},
    ).json()
    assert run_one(worker)
    client.post(url + "/generate/" + job["id"], headers=admin)
    state = client.get(url, headers=admin).json()
    pos = next(r for r in state["examples"] if r.get("example_type", "positive") == "positive")
    client.post(
        f"{url}/review/{pos['id']}",
        headers=admin,
        json={"revision": state["revision"], "action": "approve"},
    )
    rev = client.get(url, headers=admin).json()["revision"]
    base_split = {
        "mode": "auto_split",
        "seed": 42,
        "train_ratio": 0.7,
        "val_ratio": 0.15,
        "test_ratio": 0.15,
    }
    blocked = client.post(
        url + "/queue",
        headers=admin,
        json={
            "revision": rev,
            "provider": "colab",
            "preset": "conservative",
            "rights_confirmed": True,
            "split": {**base_split, "allow_insufficient": False},
        },
    )
    assert blocked.status_code == 409
    assert "insufficient" in blocked.text.lower()

    # Explicit acknowledgement allows queueing while keeping frozen insufficiency status honest.
    allowed = client.post(
        url + "/queue",
        headers=admin,
        json={
            "revision": rev,
            "provider": "colab",
            "preset": "conservative",
            "rights_confirmed": True,
            "split": {**base_split, "allow_insufficient": True},
        },
    )
    assert allowed.status_code == 200, allowed.text
    assert allowed.json()["settings"]["split"]["sufficiency"]["status"] == "insufficient"
