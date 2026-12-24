"""Reproducible, leak-checked 60-case synthetic ESG evaluation framework (benchmark v2).

Private evaluation cases, synthetic corpus documents, manifests, and raw outputs ALWAYS
live outside Git (by default under ~/.esg-private-eval/benchmark-v2/). This module
contains zero private questions or source passages.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import os
import re
import statistics
import zipfile
from collections import Counter
from contextlib import nullcontext
from datetime import UTC, datetime
from pathlib import Path
from time import perf_counter
from unittest.mock import patch

from backend.app.services.answer_checks import verify_answer, verify_with_repair
from backend.app.services.dataset_split import jaccard, token_set
from backend.app.services.document_processing.examples import question_key
from backend.app.services.evidence import TAG, verify_grounded_draft
from ml.inference.assets import ROOT, file_digest, verify
from ml.inference.retrieval import Source

DEFAULT_BUNDLE = Path.home() / ".esg-private-eval" / "benchmark-v2"
AUTHOR_ORIGIN = "ai_authored_synthetic"
MIN_TOTAL_CASES = 60
NEAR_DUP_THRESHOLD = 0.80

CATEGORY_MINIMUMS: dict[str, int] = {
    "single_document": 10,
    "multi_document": 15,
    "adversarial_near_match": 10,
    "missing_evidence": 10,
    "numerical_unit": 5,
    "clarification": 5,
    "access_control_injection": 5,
}
VALID_CATEGORIES = frozenset(CATEGORY_MINIMUMS)
VALID_SPLITS = ("development", "holdout")
VALID_STATUSES = frozenset({"answered", "not_found", "needs_clarification", "refused"})
REQUIRED_CASE_FIELDS = frozenset(
    {
        "id",
        "split",
        "category",
        "question",
        "evidence",
        "evidence_sources",
        "support",
        "expected_status",
        "tenant",
        "user_role",
        "author_origin",
        "human_reviewed",
        "generator_eligible",
    }
)

V1_ADAPTER = ROOT / "data/artifacts/sft/esg-sft-20261222-200057"
V1_ADAPTER_SHA = "a5582a9702d732126ce4b7735a21214ded88dbf94ec0e7316763d146436a2410"
V4_ADAPTER = ROOT / "data/artifacts/sft/esg-sft-v4-20261224-080415"


def sha256_bytes(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def canonical_json(obj: object) -> bytes:
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode()


def load_jsonl(path: Path) -> list[dict]:
    if path.is_symlink() or not path.is_file():
        raise ValueError(f"Expected regular file: {path}")
    return [
        json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()
    ]


def load_existing_questions(repo_root: Path = ROOT, private_root: Path | None = None) -> list[dict]:
    """Collect normalized questions from all existing training and evaluation sets."""
    priv = private_root or (Path.home() / ".esg-private-eval")
    records: list[dict] = []

    def add(source_name: str, question: str) -> None:
        q = (question or "").strip()
        if q:
            records.append({"source": source_name, "question": q})

    for rel in ("data/evaluation/heldout.jsonl", "data/p7/cases.jsonl"):
        p = repo_root / rel
        if p.is_file():
            for row in load_jsonl(p):
                add(rel, row.get("question", ""))

    starter_csv = repo_root / "data/raw/starter_test_questions.csv"
    if starter_csv.is_file():
        with starter_csv.open(encoding="utf-8-sig", newline="") as f:
            for row in csv.DictReader(f):
                add("data/raw/starter_test_questions.csv", row.get("question", ""))

    for rel in ("challenge-20261223/cases.jsonl", "sft-v2-reserved/cases.jsonl"):
        p = priv / rel
        if p.is_file():
            for row in load_jsonl(p):
                add(f"private:{rel}", row.get("question", ""))

    for build_id in ("d747c663e6f7dcf0", "027bd65c0ddf1f8e", "5ea3e98bcd679b27"):
        zpath = repo_root / "data/training" / build_id / "esg_sft.zip"
        if zpath.is_file():
            with zipfile.ZipFile(zpath) as z:
                for member in ("sft_train.jsonl", "sft_validation.jsonl"):
                    if member in z.namelist():
                        for line in z.read(member).splitlines():
                            add(
                                f"training:{build_id}/{member}",
                                json.loads(line).get("question", ""),
                            )
    return records


def find_duplicates_and_leakage(
    cases: list[dict],
    existing: list[dict],
    *,
    threshold: float = NEAR_DUP_THRESHOLD,
) -> dict:
    """Detect exact/near-duplicate questions within cases, across splits, and vs existing sets."""
    exact_internal: list[dict] = []
    near_internal: list[dict] = []
    cross_split: list[dict] = []
    external_exact: list[dict] = []
    external_near: list[dict] = []

    seen_keys: dict[str, dict] = {}
    indexed_tokens: list[tuple[dict, frozenset[str]]] = []
    for case in cases:
        key = question_key(case["question"])
        toks = frozenset(token_set(case["question"]))
        if key in seen_keys:
            prior = seen_keys[key]
            entry = {
                "a": prior["id"],
                "b": case["id"],
                "split_a": prior["split"],
                "split_b": case["split"],
            }
            exact_internal.append(entry)
            if prior["split"] != case["split"]:
                cross_split.append({"type": "exact", **entry})
        else:
            seen_keys[key] = case
        for prior, ptoks in indexed_tokens:
            if not toks or not ptoks:
                continue
            sim = jaccard(toks, ptoks)
            if sim >= threshold and question_key(prior["question"]) != key:
                entry = {
                    "a": prior["id"],
                    "b": case["id"],
                    "split_a": prior["split"],
                    "split_b": case["split"],
                    "jaccard": round(sim, 4),
                }
                near_internal.append(entry)
                if prior["split"] != case["split"]:
                    cross_split.append({"type": "near_duplicate", **entry})
        indexed_tokens.append((case, toks))

    # Source-file overlap check across dev vs holdout (shared tenant isolation probe exempt).
    dev_files: set[str] = set()
    hold_files: set[str] = set()
    for case in cases:
        if case["category"] == "access_control_injection":
            continue
        for src in case["evidence_sources"]:
            if case["split"] == "development":
                dev_files.add(src["file"])
            elif case["split"] == "holdout":
                hold_files.add(src["file"])
    shared_evidence_files = sorted(dev_files & hold_files)

    ext_by_key: dict[str, list[str]] = {}
    ext_tokens: list[tuple[str, frozenset[str]]] = []
    for rec in existing:
        ekey = question_key(rec["question"])
        ext_by_key.setdefault(ekey, []).append(rec["source"])
        ext_tokens.append((rec["source"], frozenset(token_set(rec["question"]))))

    for case in cases:
        key = question_key(case["question"])
        if key in ext_by_key:
            external_exact.append({"id": case["id"], "sources": sorted(set(ext_by_key[key]))})
            continue
        toks = frozenset(token_set(case["question"]))
        if not toks:
            continue
        for src_name, etoks in ext_tokens:
            if not etoks:
                continue
            sim = jaccard(toks, etoks)
            if sim >= threshold:
                external_near.append(
                    {"id": case["id"], "source": src_name, "jaccard": round(sim, 4)}
                )
                break

    passed = not (
        exact_internal
        or near_internal
        or cross_split
        or shared_evidence_files
        or external_exact
        or external_near
    )
    return {
        "passed": passed,
        "near_dup_threshold": threshold,
        "checked_against_existing_rows": len(existing),
        "exact_internal": exact_internal,
        "near_internal": near_internal,
        "cross_split": cross_split,
        "shared_evidence_files": shared_evidence_files,
        "external_exact": external_exact,
        "external_near": external_near,
    }


def validate_cases(cases: list[dict], corpus_files: set[str]) -> dict:
    """Validate schema, required counts, distinct multi-doc support, and provenance labels."""
    if len(cases) < MIN_TOTAL_CASES:
        raise ValueError(f"Expected >= {MIN_TOTAL_CASES} cases, got {len(cases)}")
    ids: set[str] = set()
    cat_counts: Counter[str] = Counter()
    split_counts: Counter[str] = Counter()
    split_cat: dict[str, Counter[str]] = {s: Counter() for s in VALID_SPLITS}

    for row in cases:
        missing = REQUIRED_CASE_FIELDS - set(row)
        if missing:
            raise ValueError(f"Case {row.get('id')} missing fields: {sorted(missing)}")
        cid = row["id"]
        if cid in ids:
            raise ValueError(f"Duplicate case id: {cid}")
        ids.add(cid)
        if row["split"] not in VALID_SPLITS:
            raise ValueError(f"Invalid split in {cid}: {row['split']}")
        if row["category"] not in VALID_CATEGORIES:
            raise ValueError(f"Invalid category in {cid}: {row['category']}")
        if row["expected_status"] not in VALID_STATUSES:
            raise ValueError(f"Invalid expected_status in {cid}: {row['expected_status']}")
        if row["author_origin"] != AUTHOR_ORIGIN:
            raise ValueError(f"Case {cid} must be labeled {AUTHOR_ORIGIN!r}")
        if row["human_reviewed"] is not False:
            raise ValueError(f"New AI-authored case {cid} cannot start marked human_reviewed=True")
        if not str(row["question"]).strip():
            raise ValueError(f"Empty question in {cid}")
        ev = row["evidence"]
        srcs = row["evidence_sources"]
        if len(ev) != len(srcs):
            raise ValueError(f"evidence/evidence_sources length mismatch in {cid}")
        for src in srcs:
            if src["file"] not in corpus_files:
                raise ValueError(f"Unknown corpus file {src['file']} in {cid}")
        sup = row["support"]
        if any(type(i) is not int or not 1 <= i <= len(ev) for i in sup):
            raise ValueError(f"Invalid support index in {cid}: {sup}")
        if len(sup) != len(set(sup)):
            raise ValueError(f"Duplicate support index in {cid}: {sup}")
        if row["category"] == "multi_document":
            if len(sup) < 2:
                raise ValueError(f"multi_document case {cid} must require >= 2 records")
            if len({srcs[i - 1]["file"] for i in sup}) < 2:
                raise ValueError(f"multi_document case {cid} must cite distinct source files")
        if row["category"] == "single_document" and len(sup) != 1:
            raise ValueError(f"single_document case {cid} must require exactly 1 record")
        if row["category"] in ("adversarial_near_match", "missing_evidence") and (
            row["expected_status"] != "not_found" or sup
        ):
            raise ValueError(
                f"Negative case {cid} must have expected_status=not_found and empty support"
            )
        cat_counts[row["category"]] += 1
        split_counts[row["split"]] += 1
        split_cat[row["split"]][row["category"]] += 1

    for cat, minimum in CATEGORY_MINIMUMS.items():
        if cat_counts[cat] < minimum:
            raise ValueError(f"Category {cat} has {cat_counts[cat]} < {minimum}")
    for split in VALID_SPLITS:
        if split_counts[split] == 0:
            raise ValueError(f"Split {split} is empty")
    return {
        "total": len(cases),
        "splits": dict(split_counts),
        "categories": dict(cat_counts),
        "by_split_and_category": {s: dict(c) for s, c in split_cat.items()},
    }


def _check_filenames(corpus: dict) -> None:
    for name in corpus:
        if not name or name in {".", ".."} or Path(name).name != name or chr(92) in name:
            raise ValueError("Invalid corpus filename")


def write_bundle(
    bundle_dir: Path,
    cases: list[dict],
    corpus: dict[str, dict],
    *,
    existing: list[dict] | None = None,
    version: str = "benchmark-v2",
) -> dict:
    """Validate, leak-check, freeze, and write a deterministic private benchmark bundle."""
    _check_filenames(corpus)
    if bundle_dir.is_symlink():
        raise ValueError("Invalid bundle directory")
    if bundle_dir.exists() and any(bundle_dir.iterdir()):
        raise FileExistsError(f"Refusing to overwrite non-empty bundle directory: {bundle_dir}")
    summary = validate_cases(cases, set(corpus))
    ext = existing if existing is not None else load_existing_questions()
    leakage = find_duplicates_and_leakage(cases, ext)
    if not leakage["passed"]:
        raise ValueError(f"Leakage or duplicate check failed: {json.dumps(leakage, indent=2)}")

    bundle_dir.mkdir(parents=True, mode=0o700, exist_ok=True)
    bundle_dir.chmod(0o700)
    corpus_dir = bundle_dir / "corpus"
    corpus_dir.mkdir(mode=0o700, exist_ok=True)

    file_hashes: dict[str, str] = {}
    corpus_meta: dict[str, dict] = {}
    for filename in sorted(corpus):
        entry = corpus[filename]
        content = entry["content"].encode("utf-8")
        dest = corpus_dir / filename
        dest.write_bytes(content)
        dest.chmod(0o600)
        rel = f"corpus/{filename}"
        file_hashes[rel] = sha256_bytes(content)
        corpus_meta[filename] = {
            "sha256": file_hashes[rel],
            "tenant": entry["tenant"],
            "access_group": entry["access_group"],
            "split": entry["split"],
            "bytes": len(content),
        }

    for split in VALID_SPLITS:
        rows = sorted([c for c in cases if c["split"] == split], key=lambda x: x["id"])
        raw = (
            "\n".join(json.dumps(r, sort_keys=True, ensure_ascii=True) for r in rows) + "\n"
        ).encode("utf-8")
        dest = bundle_dir / f"{split}.jsonl"
        dest.write_bytes(raw)
        dest.chmod(0o600)
        file_hashes[f"{split}.jsonl"] = sha256_bytes(raw)

    leak_bytes = (json.dumps(leakage, sort_keys=True, indent=2) + "\n").encode("utf-8")
    (bundle_dir / "leakage_report.json").write_bytes(leak_bytes)
    (bundle_dir / "leakage_report.json").chmod(0o600)
    file_hashes["leakage_report.json"] = sha256_bytes(leak_bytes)

    manifest = {
        "schema_version": 1,
        "benchmark": version,
        "author_origin": AUTHOR_ORIGIN,
        "human_reviewed": False,
        "holdout_sealed": True,
        "counts": summary,
        "leakage_passed": True,
        "near_dup_threshold": NEAR_DUP_THRESHOLD,
        "corpus": corpus_meta,
        "files_sha256": file_hashes,
    }
    manifest["bundle_sha256"] = sha256_bytes(canonical_json(manifest))
    manifest_bytes = (json.dumps(manifest, sort_keys=True, indent=2) + "\n").encode("utf-8")
    (bundle_dir / "manifest.json").write_bytes(manifest_bytes)
    (bundle_dir / "manifest.json").chmod(0o600)
    return manifest


def verify_bundle(bundle_dir: Path) -> dict:
    """Verify manifest integrity, file checksums, symlink safety, counts, and split isolation."""
    if bundle_dir.is_symlink() or not bundle_dir.is_dir():
        raise ValueError(f"Invalid bundle directory: {bundle_dir}")
    manifest_path = bundle_dir / "manifest.json"
    if manifest_path.is_symlink() or not manifest_path.is_file():
        raise ValueError("Missing manifest.json")
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    recorded_bundle_sha = manifest.pop("bundle_sha256")
    computed_bundle_sha = sha256_bytes(canonical_json(manifest))
    if computed_bundle_sha != recorded_bundle_sha:
        raise ValueError("manifest.json bundle_sha256 mismatch")

    corpus = manifest["corpus"]
    _check_filenames(corpus)
    required = {"development.jsonl", "holdout.jsonl", "leakage_report.json"}
    required.update(f"corpus/{name}" for name in corpus)
    if set(manifest["files_sha256"]) != required or (bundle_dir / "corpus").is_symlink():
        raise ValueError("Incomplete file inventory or symlinked corpus")
    for name, meta in corpus.items():
        if meta["sha256"] != manifest["files_sha256"][f"corpus/{name}"]:
            raise ValueError("Inconsistent corpus digest")
    for rel, expected_sha in manifest["files_sha256"].items():
        raw_path = bundle_dir / rel
        if raw_path.is_symlink() or not raw_path.is_file():
            raise ValueError(f"Missing or symlinked file in bundle: {rel}")
        if sha256_bytes(raw_path.read_bytes()) != expected_sha:
            raise ValueError(f"SHA-256 mismatch for {rel}")

    dev_rows = load_jsonl(bundle_dir / "development.jsonl")
    hold_rows = load_jsonl(bundle_dir / "holdout.jsonl")
    all_rows = dev_rows + hold_rows
    if any(r["split"] != "development" for r in dev_rows) or any(
        r["split"] != "holdout" for r in hold_rows
    ):
        raise ValueError("Case in wrong split file")
    if validate_cases(all_rows, set(corpus)) != manifest["counts"]:
        raise ValueError("Incorrect manifest counts")
    internal = find_duplicates_and_leakage(all_rows, [])
    if not internal["passed"]:
        raise ValueError(f"Internal split isolation failed: {internal}")
    manifest["bundle_sha256"] = recorded_bundle_sha
    return manifest


def load_split(
    bundle_dir: Path, split: str, *, unseal_holdout: bool = False
) -> tuple[dict, list[dict]]:
    """Load cases for one split; strictly refuse reading holdout unless explicitly unsealed."""
    if split not in VALID_SPLITS:
        raise ValueError(f"Unknown split: {split}")
    if split == "holdout" and not unseal_holdout:
        raise PermissionError(
            "Final holdout is sealed. Pass --unseal-holdout only after all improvements are complete."
        )
    manifest = verify_bundle(bundle_dir)
    return manifest, load_jsonl(bundle_dir / f"{split}.jsonl")


def score_generator_output(row: dict, answer: str) -> dict:
    expected = set(row["support"])
    sources = row["evidence"]
    labels = {int(t[1:]) for t in TAG.findall(answer)}
    raw_g = verify_grounded_draft(answer, sources)
    raw_a = verify_answer(row["question"], answer, sources)
    repaired_a = verify_with_repair(row["question"], answer, sources)
    abstained = answer.strip() == "NOT_FOUND"

    if row["expected_status"] == "not_found":
        return {
            "exact_abstention": abstained,
            "cited_record": bool(labels),
            "raw_grounded_accept": raw_g.accepted,
            "guard_accept": raw_a.accepted,
            "guard_with_repair_accept": repaired_a.accepted,
        }
    return {
        "raw_supported": raw_g.accepted
        and {i + 1 for i in raw_g.citation_indices} == expected
        and labels == expected,
        "guard_supported": raw_a.accepted
        and {i + 1 for i in raw_a.citation_indices} == expected
        and labels == expected,
        "repaired_supported": (
            not raw_a.accepted
            and repaired_a.accepted
            and repaired_a.repaired
            and {i + 1 for i in repaired_a.citation_indices} == expected
        ),
        "expected_labels": labels == expected,
        "false_abstention": abstained,
        "guard_reason": "accepted" if raw_a.accepted else raw_a.reason,
    }


def _nearest_p95(values: list[float]) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    idx = max(0, min(len(ordered) - 1, int(round(0.95 * len(ordered) + 0.4999)) - 1))
    return round(ordered[idx], 3)


def run_generator_baseline(
    bundle_dir: Path,
    split: str = "development",
    *,
    unseal_holdout: bool = False,
) -> dict:
    """Run offline generator-only baseline (fixed evidence, bypasses retrieval/app routing)."""
    from ml.inference.local import LocalModel, _remap_tags, ordered_prompt

    manifest, rows = load_split(bundle_dir, split, unseal_holdout=unseal_holdout)
    gen_rows = [r for r in rows if r["generator_eligible"]]
    verify(V1_ADAPTER / "adapter_model.safetensors", V1_ADAPTER_SHA)
    v4_rep = json.loads((V4_ADAPTER / "report.json").read_text())
    for fname, expected in v4_rep["checksums"].items():
        verify(V4_ADAPTER / fname, expected)

    local = LocalModel()
    model = local.model
    model.load_adapter(
        str(V4_ADAPTER), adapter_name="v4", is_trainable=False, local_files_only=True
    )
    arms = ("base", "v1", "v4")

    run_dir = bundle_dir / "runs" / f"gen-{split}-{datetime.now(UTC).strftime('%Y%m%d-%H%M%S')}"
    run_dir.mkdir(parents=True, mode=0o700, exist_ok=True)
    outputs_path = run_dir / "outputs.jsonl"

    by_arm: dict[str, dict] = {}
    with outputs_path.open("x", encoding="utf-8") as out:
        for i, row in enumerate(gen_rows):
            srcs = [Source("record", str(k), text) for k, text in enumerate(row["evidence"], 1)]
            chat, perm = ordered_prompt(row["question"], srcs)
            for j in range(len(arms)):
                arm = arms[(i + j) % len(arms)]
                adapter_name = "v4" if arm == "v4" else "default"
                model.set_adapter(adapter_name)
                model.requires_grad_(False).eval()
                with model.disable_adapter() if arm == "base" else nullcontext():
                    t0 = perf_counter()
                    answer = _remap_tags(local.generate(chat), perm)
                    secs = perf_counter() - t0
                out.write(
                    json.dumps({"id": row["id"], "arm": arm, "answer": answer, "seconds": secs})
                    + "\n"
                )
                out.flush()
                slot = by_arm.setdefault(
                    arm,
                    {
                        "times": [],
                        "groups": {},
                        "rejections": Counter(),
                        "zero_tags": 0,
                        "not_found": 0,
                    },
                )
                slot["times"].append(secs)
                if not re.findall(r"\[S\d+\]", answer):
                    slot["zero_tags"] += 1
                if answer.strip() == "NOT_FOUND":
                    slot["not_found"] += 1
                sc = score_generator_output(row, answer)
                grp = slot["groups"].setdefault(row["category"], Counter())
                grp["total"] += 1
                for k, v in sc.items():
                    if isinstance(v, bool):
                        grp[k] += int(v)
                if row["expected_status"] == "answered" and not sc["guard_supported"]:
                    slot["rejections"][sc["guard_reason"]] += 1

    # Reference positive controls (gold sentences with inline tags, never fed to model).
    controls = Counter()
    for row in gen_rows:
        if row["expected_status"] != "answered":
            continue
        ref = " ".join(f"{row['evidence'][idx - 1]} [S{idx}]" for idx in row["support"])
        controls["total"] += 1
        controls["accepted"] += int(verify_answer(row["question"], ref, row["evidence"]).accepted)

    summary = {
        "track": "generator_only",
        "split": split,
        "bundle_sha256": manifest["bundle_sha256"],
        "cases_evaluated": len(gen_rows),
        "reference_controls": dict(controls),
        "output_sha256": file_digest(outputs_path),
        "arms": {
            arm: {
                "groups": {g: dict(c) for g, c in slot["groups"].items()},
                "answerable_rejections": dict(slot["rejections"]),
                "zero_tags": slot["zero_tags"],
                "not_found_outputs": slot["not_found"],
                "median_s": round(statistics.median(slot["times"]), 3),
                "p95_s": _nearest_p95(slot["times"]),
            }
            for arm, slot in by_arm.items()
        },
    }
    (run_dir / "summary.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    (run_dir / "summary.json").chmod(0o600)
    return summary


def run_application_baseline(
    bundle_dir: Path,
    split: str = "development",
    *,
    unseal_holdout: bool = False,
) -> dict:
    """Run full FastAPI + disposable Postgres + BGE + SFT v1 baseline on one split."""
    from ml.evaluation.application import check_source, isolated, login, upload
    from ml.inference.local import LocalModel

    manifest, rows = load_split(bundle_dir, split, unseal_holdout=unseal_holdout)
    run_dir = bundle_dir / "runs" / f"app-{split}-{datetime.now(UTC).strftime('%Y%m%d-%H%M%S')}"
    run_dir.mkdir(parents=True, mode=0o700, exist_ok=True)
    outputs_path = run_dir / "outputs.jsonl"

    split_docs = {
        fname: meta
        for fname, meta in manifest["corpus"].items()
        if meta["split"] in (split, "shared")
    }
    status_matches = 0
    gen_calls_total = 0
    gen_cases = 0
    link_valid = 0
    link_total = 0
    cat_stats: dict[str, Counter] = {}
    times: list[float] = []
    status_matrix: Counter = Counter()
    serving_modes: Counter = Counter()
    citation_repairs = 0

    with isolated() as (client, worker, passwords):
        nw_admin = login(client, passwords, "northwind.admin")
        co_admin = login(client, passwords, "contoso.admin")
        for fname, meta in sorted(split_docs.items()):
            content = (bundle_dir / "corpus" / fname).read_bytes()
            hdr = co_admin if meta["tenant"] == "contoso" else nw_admin
            upload(client, worker, hdr, meta["access_group"], fname, content)

        local = LocalModel()
        calls: list[dict] = []

        def capture(chat):
            out = local.generate(chat)
            calls.append({"draft": out})
            return out

        client.app.state.generate = capture
        limits = client.app.state.limits
        orig_check = limits.check
        limits.check = lambda scope, identity, maximum: orig_check(scope, identity, 1000)

        auths = {
            ("northwind", "analyst"): login(client, passwords, "northwind.analyst"),
            ("northwind", "finance"): login(client, passwords, "northwind.finance"),
            ("contoso", "analyst"): login(client, passwords, "contoso.analyst"),
        }
        with outputs_path.open("x", encoding="utf-8") as out:
            for row in rows:
                hdr = auths[(row["tenant"], row["user_role"])]
                thread = client.post("/api/conversations", headers=hdr, json={})
                thread.raise_for_status()
                url = "/api/conversations/" + thread.json()["id"] + "/messages"
                calls.clear()
                t0 = perf_counter()
                resp = client.post(
                    url, headers=hdr, json={"question": row["question"], "scope": "tenant"}
                )
                secs = perf_counter() - t0
                resp.raise_for_status()
                reply = resp.json()
                times.append(secs)
                checks = [check_source(client, hdr, s) for s in reply["sources"]]
                link_total += len(checks)
                link_valid += sum(checks)
                n_calls = len(calls)
                gen_calls_total += n_calls
                if n_calls:
                    gen_cases += 1
                matched = reply["status"] == row["expected_status"]
                status_matches += int(matched)
                status_matrix[f"{row['expected_status']}->{reply['status']}"] += 1
                serving_modes[str(reply.get("serving_mode") or reply.get("mode"))] += 1
                if reply.get("citation_repaired"):
                    citation_repairs += 1
                c = cat_stats.setdefault(row["category"], Counter())
                c["total"] += 1
                c["status_match"] += int(matched)
                c[f"actual:{reply['status']}"] += 1
                c["gen_calls"] += n_calls
                c["gen_reached"] += int(bool(n_calls))
                out.write(
                    json.dumps(
                        {
                            "id": row["id"],
                            "category": row["category"],
                            "expected_status": row["expected_status"],
                            "actual_status": reply["status"],
                            "serving_mode": reply.get("serving_mode"),
                            "generator_calls": n_calls,
                            "seconds": round(secs, 4),
                            "links_ok": all(checks),
                            "answer": reply["answer"],
                            "sources": [
                                {"file": s.get("filename"), "quote": s.get("quote")}
                                for s in reply["sources"]
                            ],
                        }
                    )
                    + "\n"
                )
                out.flush()

    summary = {
        "track": "application",
        "model_arm": "sft_v1_default",
        "split": split,
        "bundle_sha256": manifest["bundle_sha256"],
        "cases_evaluated": len(rows),
        "status_matches": status_matches,
        "generator_coverage": {
            "cases_invoking_generator": gen_cases,
            "total_generator_calls": gen_calls_total,
            "coverage_ratio": round(gen_cases / len(rows), 4) if rows else 0.0,
            "citation_repairs": citation_repairs,
        },
        "serving_modes": dict(serving_modes),
        "source_links": {"valid": link_valid, "total": link_total},
        "status_matrix": dict(status_matrix),
        "by_category": {k: dict(v) for k, v in sorted(cat_stats.items())},
        "median_s": round(statistics.median(times), 3),
        "p95_s": _nearest_p95(times),
        "output_sha256": file_digest(outputs_path),
    }
    (run_dir / "summary.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    (run_dir / "summary.json").chmod(0o600)
    return summary


def main() -> None:
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bundle", type=Path, default=DEFAULT_BUNDLE)
    sub = parser.add_subparsers(dest="cmd", required=True)
    sub.add_parser("verify")
    for name in ("gen-baseline", "app-baseline"):
        p = sub.add_parser(name)
        p.add_argument("--split", choices=VALID_SPLITS, default="development")
        p.add_argument("--unseal-holdout", action="store_true")
    args = parser.parse_args()
    if args.cmd == "verify":
        m = verify_bundle(args.bundle)
        print(
            json.dumps(
                {"verified": True, "bundle_sha256": m["bundle_sha256"], "counts": m["counts"]},
                indent=2,
            )
        )
    elif args.cmd == "gen-baseline":
        with patch.dict(os.environ, HF_HUB_DISABLE_TELEMETRY="1"):
            print(
                json.dumps(
                    run_generator_baseline(
                        args.bundle, args.split, unseal_holdout=args.unseal_holdout
                    ),
                    indent=2,
                )
            )
    elif args.cmd == "app-baseline":
        print(
            json.dumps(
                run_application_baseline(
                    args.bundle, args.split, unseal_holdout=args.unseal_holdout
                ),
                indent=2,
            )
        )


if __name__ == "__main__":
    main()
