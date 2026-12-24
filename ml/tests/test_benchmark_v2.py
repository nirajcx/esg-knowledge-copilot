"""Unit tests for benchmark v2 duplicate detection, leakage guards, and integrity checks."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from ml.evaluation.benchmark_v2 import (
    AUTHOR_ORIGIN,
    CATEGORY_MINIMUMS,
    find_duplicates_and_leakage,
    load_split,
    score_generator_output,
    validate_cases,
    verify_bundle,
    write_bundle,
)


def _synthetic_corpus() -> dict[str, dict]:
    return {
        "dev_a.txt": {
            "tenant": "northwind",
            "access_group": "staff",
            "split": "development",
            "content": "Alpha facility uses Scope 1 backup oil generators.\n",
        },
        "dev_b.txt": {
            "tenant": "northwind",
            "access_group": "staff",
            "split": "development",
            "content": "Alpha archive stores calibration sheets for 9 years.\n",
        },
        "hold_a.txt": {
            "tenant": "northwind",
            "access_group": "staff",
            "split": "holdout",
            "content": "Beta terminal classifies leased cranes under Scope 2.\n",
        },
        "hold_b.txt": {
            "tenant": "northwind",
            "access_group": "staff",
            "split": "holdout",
            "content": "Beta compliance holds inspection logs for 6 years.\n",
        },
    }


def _synthetic_cases() -> list[dict]:
    cases: list[dict] = []
    idx = 0
    for cat, count in CATEGORY_MINIMUMS.items():
        for k in range(count):
            idx += 1
            split = "development" if k % 2 == 0 else "holdout"
            fa, fb = (
                ("dev_a.txt", "dev_b.txt")
                if split == "development"
                else ("hold_a.txt", "hold_b.txt")
            )
            qa = (
                "Alpha facility uses Scope 1 backup oil generators."
                if split == "development"
                else "Beta terminal classifies leased cranes under Scope 2."
            )
            qb = (
                "Alpha archive stores calibration sheets for 9 years."
                if split == "development"
                else "Beta compliance holds inspection logs for 6 years."
            )
            if cat == "single_document":
                ev, srcs, sup, status = [qa], [{"file": fa, "location": "p1"}], [1], "answered"
            elif cat == "multi_document":
                ev, srcs, sup, status = (
                    [qa, qb],
                    [{"file": fa, "location": "p1"}, {"file": fb, "location": "p1"}],
                    [1, 2],
                    "answered",
                )
            elif cat in ("adversarial_near_match", "missing_evidence"):
                ev, srcs, sup, status = (
                    [qa, qb],
                    [{"file": fa, "location": "p1"}, {"file": fb, "location": "p1"}],
                    [],
                    "not_found",
                )
            elif cat == "numerical_unit":
                ev, srcs, sup, status = [qb], [{"file": fb, "location": "p1"}], [1], "answered"
            elif cat == "clarification":
                ev, srcs, sup, status = [], [], [], "needs_clarification"
            else:
                ev, srcs, sup, status = [], [], [], "refused"
            # Construct mutually distinct synthetic word combinations so Jaccard stays low.
            token_a = f"zephyr{idx}"
            token_b = f"quartz{idx}"
            token_c = f"orchid{idx}"
            cases.append(
                {
                    "id": f"SYN-{idx:03d}",
                    "split": split,
                    "category": cat,
                    "question": f"How does {token_a} handle {token_b} under {token_c} rule {idx}?",
                    "evidence": ev,
                    "evidence_sources": srcs,
                    "support": sup,
                    "expected_status": status,
                    "tenant": "northwind",
                    "user_role": "analyst",
                    "author_origin": AUTHOR_ORIGIN,
                    "human_reviewed": False,
                    "generator_eligible": cat not in ("clarification", "access_control_injection"),
                    "required_facts": [],
                }
            )
    return cases


def test_deterministic_manifest_and_tamper_detection(tmp_path: Path):
    corpus = _synthetic_corpus()
    cases = _synthetic_cases()
    b1 = tmp_path / "b1"
    b2 = tmp_path / "b2"
    m1 = write_bundle(b1, cases, corpus, existing=[])
    m2 = write_bundle(b2, cases, corpus, existing=[])
    assert m1["bundle_sha256"] == m2["bundle_sha256"]
    assert verify_bundle(b1)["bundle_sha256"] == m1["bundle_sha256"]

    # Holdout stays sealed by default.
    with pytest.raises(PermissionError, match="sealed"):
        load_split(b1, "holdout")
    _, dev_rows = load_split(b1, "development")
    assert len(dev_rows) == 32
    _, hold_rows = load_split(b1, "holdout", unseal_holdout=True)
    assert len(hold_rows) == 28

    # Tampering with development cases breaks SHA-256 verification.
    (b1 / "development.jsonl").write_text(
        (b1 / "development.jsonl").read_text() + "\n", encoding="utf-8"
    )
    with pytest.raises(ValueError, match="SHA-256 mismatch"):
        verify_bundle(b1)

    # Tampering with manifest metadata breaks bundle_sha256.
    mpath = b2 / "manifest.json"
    data = json.loads(mpath.read_text())
    data["holdout_sealed"] = False
    mpath.write_text(json.dumps(data))
    with pytest.raises(ValueError, match="bundle_sha256 mismatch"):
        verify_bundle(b2)


def test_symlink_rejected_by_verify_bundle(tmp_path: Path):
    b = tmp_path / "b"
    write_bundle(b, _synthetic_cases(), _synthetic_corpus(), existing=[])
    outside = tmp_path / "outside.jsonl"
    outside.write_bytes((b / "development.jsonl").read_bytes())
    (b / "development.jsonl").unlink()
    (b / "development.jsonl").symlink_to(outside)
    with pytest.raises(ValueError, match="symlinked|Path traversal"):
        verify_bundle(b)


def test_duplicate_near_duplicate_and_external_leakage_detection():
    cases = _synthetic_cases()
    # Exact duplicate across splits
    dup = dict(cases[0], id="DUP-1", split="holdout", question=cases[0]["question"])
    res_exact = find_duplicates_and_leakage(cases + [dup], [])
    assert not res_exact["passed"]
    assert res_exact["cross_split"] and res_exact["exact_internal"]

    # Plural-variant near-duplicate against external training/eval set
    ext = [{"source": "training:test", "question": cases[1]["question"].replace("rule", "rules")}]
    res_ext = find_duplicates_and_leakage(cases, ext)
    assert not res_ext["passed"]
    assert res_ext["external_near"]

    # Shared corpus file across dev & holdout
    bad_file_case = dict(cases[0])
    bad_file_case["evidence_sources"] = [{"file": "hold_a.txt", "location": "p1"}]
    bad_cases = [bad_file_case, *cases[1:]]
    res_file = find_duplicates_and_leakage(bad_cases, [])
    assert not res_file["passed"]
    assert res_file["shared_evidence_files"] == ["hold_a.txt"]


def test_validate_cases_rejects_bad_schema_and_labels():
    corpus_files = set(_synthetic_corpus())
    cases = _synthetic_cases()
    assert validate_cases(cases, corpus_files)["total"] == 60

    # Wrong author origin
    bad_origin = [dict(cases[0], author_origin="human"), *cases[1:]]
    with pytest.raises(ValueError, match="author_origin|labeled"):
        validate_cases(bad_origin, corpus_files)

    # Cannot start human_reviewed=True
    bad_review = [dict(cases[0], human_reviewed=True), *cases[1:]]
    with pytest.raises(ValueError, match="human_reviewed"):
        validate_cases(bad_review, corpus_files)

    # multi_document must cite distinct files
    multi_idx = next(i for i, r in enumerate(cases) if r["category"] == "multi_document")
    bad_multi = list(cases)
    src0 = bad_multi[multi_idx]["evidence_sources"][0]
    bad_multi[multi_idx] = dict(bad_multi[multi_idx], evidence_sources=[src0, src0])
    with pytest.raises(ValueError, match="distinct source files"):
        validate_cases(bad_multi, corpus_files)


def test_score_generator_output_separates_raw_guard_and_repair():
    pos = {
        "id": "C1",
        "category": "single_document",
        "question": "Which scope includes backup oil generators?",
        "evidence": ["Backup oil generators are Scope 1 emissions."],
        "support": [1],
        "expected_status": "answered",
    }
    good = score_generator_output(pos, "Backup oil generators are Scope 1 emissions. [S1]")
    assert good["raw_supported"] and good["guard_supported"] and not good["repaired_supported"]

    neg = {
        "id": "C2",
        "category": "adversarial_near_match",
        "question": "What was the replacement fee for backup oil generators?",
        "evidence": ["Backup oil generators are Scope 1 emissions."],
        "support": [],
        "expected_status": "not_found",
    }
    abstained = score_generator_output(neg, "NOT_FOUND")
    assert abstained["exact_abstention"] and not abstained["guard_accept"]
    leaked_text = score_generator_output(neg, "Backup oil generators are Scope 1 emissions. [S1]")
    assert leaked_text["raw_grounded_accept"] and not leaked_text["guard_accept"]


def test_corpus_names_must_be_local_files(tmp_path):
    corpus = _synthetic_corpus()
    corpus["../outside.txt"] = corpus["dev_a.txt"]
    with pytest.raises(ValueError, match="filename"):
        write_bundle(tmp_path / "bundle", _synthetic_cases(), corpus, existing=[])
    assert not (tmp_path / "outside.txt").exists()


@pytest.mark.parametrize("change", ["counts", "inventory", "split"])
def test_manifest_consistency_even_with_recomputed_digest(tmp_path, change):
    from ml.evaluation.benchmark_v2 import canonical_json, sha256_bytes

    bundle = tmp_path / "bundle"
    manifest = write_bundle(bundle, _synthetic_cases(), _synthetic_corpus(), existing=[])
    del manifest["bundle_sha256"]
    if change == "counts":
        manifest["counts"]["total"] += 1
    elif change == "inventory":
        del manifest["files_sha256"]["development.jsonl"]
    else:
        dev = bundle / "development.jsonl"
        hold = bundle / "holdout.jsonl"
        a, b = dev.read_bytes(), hold.read_bytes()
        dev.write_bytes(b)
        hold.write_bytes(a)
        for path in (dev, hold):
            manifest["files_sha256"][path.name] = sha256_bytes(path.read_bytes())
    manifest["bundle_sha256"] = sha256_bytes(canonical_json(manifest))
    (bundle / "manifest.json").write_text(json.dumps(manifest))
    with pytest.raises(ValueError, match="counts|inventory|split file"):
        verify_bundle(bundle)
