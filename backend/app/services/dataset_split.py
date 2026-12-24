"""Deterministic, leakage-safe tenant dataset splitting and quality reporting.

This module never loads a model, never runs training, and never mutates manually
reserved evaluation questions. All ordering uses SHA-256 keyed by the configured
seed so results are reproducible across processes and Python hash seeds.
"""

from __future__ import annotations

import hashlib
import json
import math
import re
from collections import Counter, defaultdict
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from backend.app.services.document_processing.examples import question_key

EXAMPLE_TYPES = ("positive", "negative", "missing_info", "clarification")
BEHAVIOR_TYPES = ("negative", "missing_info", "clarification")
SPLIT_NAMES = ("train", "validation", "test")

_NEGATIVE_CUES = re.compile(
    r"\b("
    r"cannot|can't|unable|not allowed|outside|don't|do not|only help|authorized|"
    r"not[_\s]found|not available|no evidence|refuse|won't|will not|sorry|"
    r"cannot disclose|not covered|cannot confirm|not provided|decline|restricted|"
    r"not permitted|prohibited"
    r")\b",
    re.I,
)
_MISSING_INFO_CUES = re.compile(
    r"\b("
    r"not found|not[_\s]found|missing|not provided|unavailable|not available|"
    r"not included|not specified|do not have|don't have|could not find|"
    r"cannot confirm|insufficient|no record|unknown|not in|absent|"
    r"please provide|supply|need more|no data|not recorded|not stated"
    r")\b",
    re.I,
)
_CLARIFICATION_CUES = re.compile(
    r"\b("
    r"clarify|specify|confirm|which|please provide|could you|would you|"
    r"do you mean|more details|depends on|ambiguous|unclear|both"
    r")\b|\?",
    re.I,
)
_NUMBER_RE = re.compile(r"\b\d+(?:[.,]\d+)?\b")
_MAX_DETAIL_ITEMS = 50


class SplitConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")

    mode: Literal["auto_split", "legacy_all_train"] = "auto_split"
    seed: int = Field(default=42, ge=0, le=2_147_483_647)
    train_ratio: float = Field(default=0.70, gt=0.0, le=1.0, allow_inf_nan=False)
    val_ratio: float = Field(default=0.15, ge=0.0, le=1.0, allow_inf_nan=False)
    test_ratio: float = Field(default=0.15, ge=0.0, le=1.0, allow_inf_nan=False)
    near_dup_threshold: float = Field(default=0.80, ge=0.50, le=1.0, allow_inf_nan=False)
    allow_insufficient: bool = False

    @model_validator(mode="after")
    def check_ratios(self) -> SplitConfig:
        if self.mode == "auto_split":
            total = self.train_ratio + self.val_ratio + self.test_ratio
            if not math.isclose(total, 1.0, abs_tol=1e-5):
                raise ValueError("Split ratios must sum to 1.0.")
        return self


def canonical_digest(data: object) -> str:
    return hashlib.sha256(
        json.dumps(data, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()
    ).hexdigest()


def example_type(row: dict) -> str:
    kind = row.get("example_type") or "positive"
    return kind if kind in EXAMPLE_TYPES else "invalid"


def reserved_text(item: str | dict) -> str:
    return item if isinstance(item, str) else str(item.get("question", ""))


def token_set(text: str) -> frozenset[str]:
    tokens = []
    for tok in question_key(text).split():
        if len(tok) >= 4 and tok.endswith("s") and not tok.endswith(("ss", "us", "is")):
            tok = tok[:-1]
        tokens.append(tok)
    return frozenset(tokens)


def jaccard(a: frozenset[str], b: frozenset[str]) -> float:
    if not a or not b:
        return 0.0
    return len(a & b) / len(a | b)


def validate_behavior_answer(kind: str, answer: str, quote: str) -> str | None:
    """Return an error message if a behavior example violates honesty rules."""
    if kind == "positive":
        if not quote.strip():
            return "Positive examples require a source quote."
        if answer not in quote:
            return "Use an exact excerpt from the quote as the answer."
        return None
    if kind == "negative":
        if not _NEGATIVE_CUES.search(answer):
            return "Negative examples must explicitly refuse or abstain."
    elif kind == "missing_info":
        if not _MISSING_INFO_CUES.search(answer):
            return "Missing-information examples must state what information is missing or absent."
    elif kind == "clarification":
        if not _CLARIFICATION_CUES.search(answer):
            return "Clarification examples must ask the user to clarify or confirm missing details."
    else:
        return "Unknown example type."

    # Guard against fabricated numbers not present in the supplied quote (when provided).
    quote_nums = set(_NUMBER_RE.findall(quote))
    answer_nums = set(_NUMBER_RE.findall(answer))
    if kind in ("negative", "missing_info") and (answer_nums - quote_nums):
        return "Negative and missing-information examples must not introduce unsupported numbers."
    return None


def _source_group(row: dict) -> str:
    filename = row.get("filename")
    if row.get("file_id") and filename:
        # All versions of the same document share one source group so they never leak.
        return f"file:{str(filename).strip().casefold()}"
    return f"behavior:{row['id']}"


def _is_file_group(group: str) -> bool:
    return group.startswith("file:")


def _stable_rank(seed: int, key: str) -> str:
    return hashlib.sha256(f"{seed}:{key}".encode()).hexdigest()


def _largest_remainder_targets(total: int, ratios: dict[str, float]) -> dict[str, int]:
    raw = {name: total * ratio for name, ratio in ratios.items()}
    floored = {name: int(math.floor(val)) for name, val in raw.items()}
    remainder = total - sum(floored.values())
    order = sorted(
        SPLIT_NAMES,
        key=lambda name: (-(raw[name] - floored[name]), SPLIT_NAMES.index(name)),
    )
    for name in order[:remainder]:
        floored[name] += 1
    return floored


def _strip_export(row: dict) -> dict:
    """Exported pack copy — strips local DB identifiers, feedback IDs and reviewer metadata."""
    return {
        k: v
        for k, v in row.items()
        if k not in ("review", "provenance", "id", "file_id", "passage_id")
    }


def _strip_frozen(row: dict) -> dict:
    """Local frozen copy — keeps lineage fields without transient reviewer info."""
    return {k: v for k, v in row.items() if k != "review"}


def _reserved_reason(
    q_norm: str,
    q_tokens: frozenset[str],
    external_keys: set[str],
    manual_keys: set[str],
    threshold: float,
) -> tuple[str, float | None] | None:
    if any(f" {held} " in f" {q_norm} " for held in external_keys if held):
        return ("overlaps_global_holdout", 1.0)
    if any(f" {held} " in f" {q_norm} " for held in manual_keys if held):
        return ("overlaps_manual_reserved", 1.0)
    best_ext = max((jaccard(q_tokens, token_set(h)) for h in external_keys if h), default=0.0)
    if best_ext >= threshold:
        return ("near_duplicate_of_global_holdout", round(best_ext, 4))
    best_man = max((jaccard(q_tokens, token_set(h)) for h in manual_keys if h), default=0.0)
    if best_man >= threshold:
        return ("near_duplicate_of_manual_reserved", round(best_man, 4))
    return None


class _UnionFind:
    def __init__(self, items: list[str]):
        self.parent = {item: item for item in items}

    def find(self, x: str) -> str:
        root = x
        while self.parent[root] != root:
            root = self.parent[root]
        while self.parent[x] != root:
            nxt = self.parent[x]
            self.parent[x] = root
            x = nxt
        return root

    def union(self, a: str, b: str) -> None:
        ra, rb = self.find(a), self.find(b)
        if ra != rb:
            if ra < rb:
                self.parent[rb] = ra
            else:
                self.parent[ra] = rb


def _verify_isolation(
    assignments: dict[str, list[dict]],
    external_keys: set[str],
    manual_keys: set[str],
    threshold: float,
) -> dict:
    """Fail-closed post-split audit confirming zero leakage across splits and holdouts."""
    split_questions: dict[str, list[tuple[str, frozenset[str]]]] = {}
    split_groups: dict[str, set[str]] = {}
    split_quotes: dict[str, set[str]] = {}
    split_ids: dict[str, set[str]] = {}

    for name in SPLIT_NAMES:
        rows = assignments[name]
        split_questions[name] = [
            (question_key(r["question"]), token_set(r["question"])) for r in rows
        ]
        split_groups[name] = {_source_group(r) for r in rows if _is_file_group(_source_group(r))}
        split_quotes[name] = {
            question_key(r.get("quote", ""))
            for r in rows
            if example_type(r) == "positive" and len(question_key(r.get("quote", ""))) >= 20
        }
        split_ids[name] = {str(r["id"]) for r in rows}

    norm_overlap = 0
    near_dup_overlap = 0
    source_group_overlap = 0
    quote_overlap = 0
    id_overlap = 0

    pairs = (("train", "validation"), ("train", "test"), ("validation", "test"))
    for a, b in pairs:
        norm_a = {q for q, _ in split_questions[a]}
        norm_b = {q for q, _ in split_questions[b]}
        norm_overlap += len(norm_a & norm_b)
        source_group_overlap += len(split_groups[a] & split_groups[b])
        quote_overlap += len(split_quotes[a] & split_quotes[b])
        id_overlap += len(split_ids[a] & split_ids[b])
        for _, tok_a in split_questions[a]:
            for _, tok_b in split_questions[b]:
                if jaccard(tok_a, tok_b) >= threshold:
                    near_dup_overlap += 1

    reserved_overlap = 0
    for name in ("train", "validation"):
        for q_norm, q_tok in split_questions[name]:
            if _reserved_reason(q_norm, q_tok, external_keys, manual_keys, threshold):
                reserved_overlap += 1

    passed = (
        norm_overlap == 0
        and near_dup_overlap == 0
        and source_group_overlap == 0
        and quote_overlap == 0
        and id_overlap == 0
        and reserved_overlap == 0
    )
    return {
        "passed": passed,
        "normalized_question_overlap": norm_overlap,
        "near_duplicate_overlap": near_dup_overlap,
        "source_group_overlap": source_group_overlap,
        "shared_quote_overlap": quote_overlap,
        "duplicate_id_overlap": id_overlap,
        "reserved_overlap": reserved_overlap,
    }


def build_split(
    examples: list[dict],
    manual_reserved: list[str | dict],
    external_reserved_keys: set[str],
    config: SplitConfig | None = None,
) -> dict:
    """Deterministically partition approved examples into train/validation/test splits.

    Returns a dictionary containing:
    - `export_train`: positive approved train examples (notebook-04 compatible)
    - `train_behavior`: negative/missing_info/clarification approved train examples
    - `validation`: approved validation examples (kept out of training exports)
    - `auto_test`: approved test examples (kept out of training exports)
    - `lineage`: all source-backed rows across all splits (for source-deletion tracking)
    - `public_summary`: safe aggregate report (no test/validation prompt text or user IDs)
    - `preview`: Studio UI preview report (includes example IDs and split labels)
    """
    cfg = config or SplitConfig()
    manual_keys = {question_key(reserved_text(item)) for item in manual_reserved}
    manual_keys.discard("")
    external_keys = {k for k in external_reserved_keys if k}

    rejected: list[dict] = []
    warnings: list[dict] = []
    eligible: list[dict] = []
    seen_questions: dict[str, str] = {}
    pending_count = 0

    for row in examples:
        status = row.get("status", "pending")
        rid = str(row.get("id", ""))
        kind = example_type(row)
        if status == "rejected":
            rejected.append(
                {
                    "id": rid,
                    "example_type": kind,
                    "reason": "admin_rejected",
                }
            )
            continue
        if status != "approved":
            pending_count += 1
            continue

        if kind == "invalid":
            rejected.append({"id": rid, "example_type": kind, "reason": "invalid_example_type"})
            continue

        question = str(row.get("question", ""))
        answer = str(row.get("answer", ""))
        quote = str(row.get("quote", "") or "")
        q_norm = question_key(question)
        if not q_norm:
            rejected.append({"id": rid, "example_type": kind, "reason": "empty_question"})
            continue

        behavior_err = validate_behavior_answer(kind, answer, quote)
        if behavior_err is not None:
            rejected.append(
                {
                    "id": rid,
                    "example_type": kind,
                    "reason": "invalid_example_content",
                    "detail": behavior_err,
                }
            )
            continue

        q_tok = token_set(question)
        res_hit = _reserved_reason(
            q_norm, q_tok, external_keys, manual_keys, cfg.near_dup_threshold
        )
        if res_hit is not None:
            code, sim = res_hit
            rejected.append(
                {
                    "id": rid,
                    "example_type": kind,
                    "reason": code,
                    "similarity": sim,
                }
            )
            warnings.append(
                {
                    "code": code,
                    "message": f"Excluded example {rid[:8]} due to overlap with reserved questions.",
                    "example_id": rid,
                    "similarity": sim,
                }
            )
            continue

        if q_norm in seen_questions:
            rejected.append(
                {
                    "id": rid,
                    "example_type": kind,
                    "reason": "duplicate_question",
                    "duplicate_of": seen_questions[q_norm],
                }
            )
            warnings.append(
                {
                    "code": "duplicate_question",
                    "message": f"Excluded duplicate normalized question {rid[:8]}.",
                    "example_id": rid,
                }
            )
            continue

        seen_questions[q_norm] = rid
        eligible.append(row)

    # Group examples into leak-free connected components.
    group_names = sorted({_source_group(r) for r in eligible})
    uf = _UnionFind(group_names)
    near_dup_pairs = 0
    shared_quote_pairs = 0

    meta = [
        (
            str(r["id"]),
            _source_group(r),
            token_set(str(r["question"])),
            question_key(str(r.get("quote", "") or "")) if example_type(r) == "positive" else "",
        )
        for r in eligible
    ]
    for i in range(len(meta)):
        id_a, grp_a, tok_a, quote_a = meta[i]
        for j in range(i + 1, len(meta)):
            id_b, grp_b, tok_b, quote_b = meta[j]
            sim = jaccard(tok_a, tok_b)
            if sim >= cfg.near_dup_threshold:
                near_dup_pairs += 1
                uf.union(grp_a, grp_b)
                warnings.append(
                    {
                        "code": "near_duplicate_grouped",
                        "message": (
                            f"Near-duplicate questions ({sim:.2f}) grouped together "
                            "to prevent cross-split leakage."
                        ),
                        "similarity": round(sim, 4),
                        "example_ids": [id_a, id_b],
                    }
                )
            if quote_a and quote_a == quote_b and len(quote_a) >= 20 and grp_a != grp_b:
                shared_quote_pairs += 1
                uf.union(grp_a, grp_b)
                warnings.append(
                    {
                        "code": "shared_quote_grouped",
                        "message": (
                            "Shared passage quote across different sources grouped together "
                            "to prevent cross-split leakage."
                        ),
                        "example_ids": [id_a, id_b],
                    }
                )

    components_map: dict[str, list[dict]] = defaultdict(list)
    for row in eligible:
        root = uf.find(_source_group(row))
        components_map[root].append(row)

    # Sort examples inside each component stably for deterministic checksums.
    for rows in components_map.values():
        rows.sort(key=lambda r: (question_key(r["question"]), str(r["id"])))

    components = sorted(
        components_map.items(),
        key=lambda item: (-len(item[1]), _stable_rank(cfg.seed, item[0])),
    )

    assignments: dict[str, list[dict]] = {"train": [], "validation": [], "test": []}
    if cfg.mode == "legacy_all_train":
        for _, rows in components:
            assignments["train"].extend(rows)
        targets = {"train": len(eligible), "validation": 0, "test": 0}
        ratios = {"train": 1.0, "validation": 0.0, "test": 0.0}
    else:
        ratios = {
            "train": round(cfg.train_ratio, 6),
            "validation": round(cfg.val_ratio, 6),
            "test": round(cfg.test_ratio, 6),
        }
        targets = _largest_remainder_targets(len(eligible), ratios)
        active_splits = [name for name in SPLIT_NAMES if ratios[name] > 0.0]
        for _, rows in components:
            best = max(
                active_splits,
                key=lambda name: (targets[name] - len(assignments[name]), -SPLIT_NAMES.index(name)),
            )
            assignments[best].extend(rows)

    leakage = _verify_isolation(assignments, external_keys, manual_keys, cfg.near_dup_threshold)
    if not leakage["passed"]:
        raise RuntimeError(f"Split isolation self-check failed: {leakage}")

    train_positive = [r for r in assignments["train"] if example_type(r) == "positive"]
    train_behavior = [r for r in assignments["train"] if example_type(r) != "positive"]
    val_rows = assignments["validation"]
    auto_test_rows = assignments["test"]

    # Deterministic order for every exported/frozen list.
    for bucket in (train_positive, train_behavior, val_rows, auto_test_rows):
        bucket.sort(key=lambda r: (question_key(r["question"]), str(r["id"])))

    # Source-backed lineage across all splits so deleting any source retires dependent runs.
    lineage = [
        _strip_frozen(r)
        for r in (*train_positive, *train_behavior, *val_rows, *auto_test_rows)
        if r.get("file_id") and r.get("passage_id") and r.get("sha256")
    ]
    source_files_map: dict[tuple[str, int, str], dict] = {}
    for row in lineage:
        key = (str(row["filename"]), int(row["version"]), str(row["sha256"]))
        source_files_map[key] = {
            "file_id": str(row["file_id"]),
            "filename": str(row["filename"]),
            "version": int(row["version"]),
            "sha256": str(row["sha256"]),
        }
    source_lineage = sorted(
        source_files_map.values(), key=lambda x: (x["filename"], x["version"], x["sha256"])
    )

    by_type = Counter(example_type(r) for r in eligible)
    by_split_and_type = {
        name: dict(Counter(example_type(r) for r in assignments[name])) for name in SPLIT_NAMES
    }
    unique_source_groups = len(
        {_source_group(r) for r in eligible if _is_file_group(_source_group(r))}
    )
    unique_total_groups = len(group_names)

    # Honest dataset sufficiency assessment.
    reasons: list[dict] = []
    if not eligible:
        reasons.append(
            {"code": "no_approved_examples", "message": "No eligible approved examples available."}
        )
    elif not train_positive:
        reasons.append(
            {
                "code": "no_positive_train_examples",
                "message": (
                    "No grounded positive examples landed in train "
                    "(notebook 04 requires at least one positive training row)."
                ),
            }
        )
    if cfg.mode == "auto_split":
        if cfg.val_ratio > 0 and len(val_rows) == 0:
            reasons.append(
                {
                    "code": "empty_validation_split",
                    "message": (
                        "Validation split is empty. Add more distinct source groups "
                        "or adjust split ratios."
                    ),
                }
            )
        if cfg.test_ratio > 0 and len(auto_test_rows) == 0 and len(manual_reserved) == 0:
            reasons.append(
                {
                    "code": "empty_test_split",
                    "message": (
                        "Test split is empty and no manual evaluation questions are reserved."
                    ),
                }
            )
        if cfg.test_ratio > 0 and len(auto_test_rows) == 0 and len(manual_reserved) > 0:
            warnings.append(
                {
                    "code": "test_covered_by_manual_reserved_only",
                    "message": (
                        "No separate auto-test group fit the requested ratio; "
                        f"all {len(manual_reserved)} manually reserved questions remain isolated."
                    ),
                }
            )
        needed_groups = sum(1 for name in SPLIT_NAMES if ratios[name] > 0)
        if len(components) < needed_groups:
            reasons.append(
                {
                    "code": "insufficient_source_groups",
                    "message": (
                        f"Only {len(components)} independent group(s) exist for "
                        f"{needed_groups} requested non-zero splits."
                    ),
                }
            )
        if unique_source_groups == 1 and len(eligible) > 1:
            warnings.append(
                {
                    "code": "single_source_group",
                    "message": (
                        "All source-backed examples come from one document group; "
                        "grouped splitting keeps them together to prevent leakage."
                    ),
                }
            )

    if len(eligible) < 10:
        warnings.append(
            {
                "code": "small_dataset",
                "message": (
                    f"Small dataset ({len(eligible)} eligible approved examples). "
                    "Metrics on small splits have high variance."
                ),
            }
        )
    if sum(by_type[k] for k in BEHAVIOR_TYPES) == 0 and eligible:
        warnings.append(
            {
                "code": "no_behavior_examples",
                "message": (
                    "No negative, missing-information or clarification examples are approved. "
                    "Model abstention and clarification behavior will be under-represented."
                ),
            }
        )
    if train_behavior:
        warnings.append(
            {
                "code": "behavior_examples_local_only",
                "message": (
                    f"{len(train_behavior)} approved behavior training example(s) are frozen "
                    "locally but excluded from notebook 04 export (which requires answer in quote)."
                ),
            }
        )

    sufficiency = {
        "status": (
            "legacy"
            if cfg.mode == "legacy_all_train" and train_positive
            else ("sufficient" if not reasons else "insufficient")
        ),
        "sufficient": not reasons,
        "can_queue_legacy": bool(train_positive),
        "reasons": reasons,
    }

    export_train = [_strip_export(r) for r in train_positive]
    frozen_behavior = [_strip_frozen(r) for r in train_behavior]
    frozen_val = [_strip_frozen(r) for r in val_rows]
    frozen_auto_test = [_strip_frozen(r) for r in auto_test_rows]

    manual_norm = sorted(
        question_key(reserved_text(item)) for item in manual_reserved if reserved_text(item)
    )
    checksums = {
        "train_sha256": canonical_digest(export_train),
        "train_behavior_sha256": canonical_digest(frozen_behavior),
        "validation_sha256": canonical_digest(frozen_val),
        "auto_test_sha256": canonical_digest(frozen_auto_test),
        "manual_reserved_sha256": canonical_digest(manual_norm),
        "source_lineage_sha256": canonical_digest(source_lineage),
    }
    counts = {
        "train": len(assignments["train"]),
        "train_positive": len(train_positive),
        "train_behavior": len(train_behavior),
        "validation": len(val_rows),
        "auto_test": len(auto_test_rows),
        "manual_reserved": len(manual_reserved),
        "effective_test": len(auto_test_rows) + len(manual_reserved),
        "eligible_approved": len(eligible),
    }
    total_elig = len(eligible)
    actual_ratios = {
        name: round(len(assignments[name]) / total_elig, 4) if total_elig else 0.0
        for name in SPLIT_NAMES
    }
    checksums["split_manifest_sha256"] = canonical_digest(
        {
            "mode": cfg.mode,
            "seed": cfg.seed,
            "target_ratios": ratios,
            "near_dup_threshold": cfg.near_dup_threshold,
            "counts": counts,
            "checksums": checksums,
        }
    )

    quality_metrics = {
        "total_examples": len(examples),
        "approved_examples": len(eligible)
        + sum(1 for r in rejected if r["reason"] != "admin_rejected"),
        "pending_examples": pending_count,
        "rejected_examples": len(rejected),
        "rejected_leakage_count": sum(
            1
            for r in rejected
            if r["reason"]
            in (
                "overlaps_global_holdout",
                "overlaps_manual_reserved",
                "near_duplicate_of_global_holdout",
                "near_duplicate_of_manual_reserved",
                "duplicate_question",
            )
        ),
        "unique_sources": len(source_lineage),
        "unique_source_groups": unique_source_groups,
        "unique_total_groups": unique_total_groups,
        "connected_components": len(components),
        "near_duplicate_pairs_grouped": near_dup_pairs,
        "shared_quote_pairs_grouped": shared_quote_pairs,
        "by_type": {k: by_type.get(k, 0) for k in EXAMPLE_TYPES},
        "by_split_and_type": by_split_and_type,
        "citation_grounded_count": sum(1 for r in eligible if r.get("file_id") and r.get("quote")),
        "avg_question_chars": (
            round(sum(len(str(r.get("question", ""))) for r in eligible) / total_elig, 1)
            if total_elig
            else 0.0
        ),
        "avg_answer_chars": (
            round(sum(len(str(r.get("answer", ""))) for r in eligible) / total_elig, 1)
            if total_elig
            else 0.0
        ),
    }

    public_summary = {
        "mode": cfg.mode,
        "seed": cfg.seed,
        "target_ratios": ratios,
        "actual_ratios": actual_ratios,
        "near_dup_threshold": cfg.near_dup_threshold,
        "counts": counts,
        "checksums": checksums,
        "leakage_checks": leakage,
        "sufficiency": sufficiency,
        "quality_metrics": quality_metrics,
        "warnings": warnings[:_MAX_DETAIL_ITEMS],
        "warnings_total": len(warnings),
        "rejected_examples": rejected[:_MAX_DETAIL_ITEMS],
        "rejected_total": len(rejected),
        "source_lineage": source_lineage[:_MAX_DETAIL_ITEMS],
        "source_lineage_total": len(source_lineage),
        "notebook_04_export": {
            "included_train_positive": len(export_train),
            "excluded_train_behavior": len(frozen_behavior),
            "excluded_validation": len(frozen_val),
            "excluded_auto_test": len(frozen_auto_test),
            "excluded_manual_reserved": len(manual_reserved),
        },
    }

    assignments_by_id = {str(r["id"]): name for name in SPLIT_NAMES for r in assignments[name]}
    preview = {
        **public_summary,
        "assignments": [
            {
                "id": str(r["id"]),
                "split": assignments_by_id[str(r["id"])],
                "example_type": example_type(r),
                "source_group": _source_group(r),
                "exported_to_notebook_04": (
                    assignments_by_id[str(r["id"])] == "train" and example_type(r) == "positive"
                ),
            }
            for r in eligible
        ],
    }

    return {
        "export_train": export_train,
        "train_behavior": frozen_behavior,
        "validation": frozen_val,
        "auto_test": frozen_auto_test,
        "lineage": lineage,
        "public_summary": public_summary,
        "preview": preview,
    }
