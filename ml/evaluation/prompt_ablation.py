"""Development-only prompt and evidence-order ablation without modifying model weights."""

from __future__ import annotations

import argparse
import json
import os
import re
import statistics
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path
from time import perf_counter

from backend.app.services.answer_checks import verify_answer, verify_with_repair
from backend.app.services.evidence import TAG, verify_grounded_draft
from ml.data_preparation.sft import SYSTEM
from ml.evaluation.benchmark_v2 import DEFAULT_BUNDLE, _nearest_p95, load_split
from ml.inference.assets import SFT, file_digest, verify
from ml.inference.local import FORMAT_LINE, LocalModel, messages, ordered_prompt
from ml.inference.retrieval import Source

V4_DIR = SFT.parent / "esg-sft-v4-20261224-080415"
V4_PINS = {
    "adapter_config.json": "9e55b184d172b9bc93880a92b12806b318d609901de8b157ed0d01af05eef0f4",
    "adapter_model.safetensors": "92c0584c86bbb9a1a014548c19829203af8ebf3dabc4510aa3f30e0c9ff09333",
}

SYSTEM_INLINE_CITE = (
    SYSTEM + " Append [S1] or [S2] immediately after each verbatim sentence from that record. "
    "If the records do not answer the exact question, reply exactly: NOT_FOUND"
)

CITE_ONLY_LINE = (
    "Format: Quote each supporting sentence verbatim followed immediately by [S1] or [S2]."
)
CHECK_BOTH_LINE = (
    "Format: Check every record. Quote each supporting sentence verbatim followed immediately "
    "by [S1] or [S2]. If neither record answers the exact question, reply exactly: NOT_FOUND"
)
IF_NONE_LINE = (
    "Format: Quote each supporting sentence verbatim followed immediately by [S1] or [S2]. "
    "If no record supports the exact answer, reply exactly: NOT_FOUND"
)


_NATURAL_ABSTAIN_RE = re.compile(
    r"\b(?:cannot|can't|could not|do not|does not|no)\s+"
    r"(?:find|answer|contain|provide|determine|mention|specify)\b",
    re.I,
)


def _split_parts(question: str) -> list[str]:
    return [p.strip() for p in re.split(r"(?<=\?)\s*|\n+|;\s*", question.strip()) if p.strip()]


def build_variant(
    variant: str, question: str, evidence: list[str]
) -> tuple[list[dict], list[str], list[int]]:
    """Return (chat_messages, effective_evidence_order, index_map_old_to_new_1based)."""
    if variant == "baseline_reversed" and len(evidence) == 2:
        rev_ev = [evidence[1], evidence[0]]
        sources = [Source("record", str(i), t) for i, t in enumerate(rev_ev, 1)]
        return messages(question, sources, format_cue=False), rev_ev, [2, 1]

    sources = [Source("record", str(i), t) for i, t in enumerate(evidence, 1)]
    records = "\n".join(
        f"[S{i}] {src.file} ({src.location}): {src.quote}" for i, src in enumerate(sources, 1)
    )
    idx_map = list(range(1, len(evidence) + 1))

    if variant in ("baseline", "baseline_reversed"):
        return messages(question, sources, format_cue=False), evidence, idx_map
    if variant == "system_inline_cite":
        return (
            [
                {"role": "system", "content": SYSTEM_INLINE_CITE},
                {"role": "user", "content": f"Evidence:\n{records}\n\nQuestion: {question}"},
            ],
            evidence,
            idx_map,
        )
    if variant == "user_format_reversed" and len(evidence) == 2:
        rev_ev = [evidence[1], evidence[0]]
        sources = [Source("record", str(i), t) for i, t in enumerate(rev_ev, 1)]
        rev_records = "\n".join(
            f"[S{i}] {src.file} ({src.location}): {src.quote}" for i, src in enumerate(sources, 1)
        )
        return (
            [
                {"role": "system", "content": SYSTEM},
                {
                    "role": "user",
                    "content": f"Evidence:\n{rev_records}\n\nQuestion: {question}\n{FORMAT_LINE}",
                },
            ],
            rev_ev,
            [2, 1],
        )
    if variant in ("user_format_cue", "user_format_reversed"):
        return (
            [
                {"role": "system", "content": SYSTEM},
                {
                    "role": "user",
                    "content": f"Evidence:\n{records}\n\nQuestion: {question}\n{FORMAT_LINE}",
                },
            ],
            evidence,
            idx_map,
        )
    if variant == "user_cite_only":
        return (
            [
                {"role": "system", "content": SYSTEM},
                {
                    "role": "user",
                    "content": f"Evidence:\n{records}\n\nQuestion: {question}\n{CITE_ONLY_LINE}",
                },
            ],
            evidence,
            idx_map,
        )
    if variant == "user_clause_cue":
        parts = _split_parts(question)
        q_block = (
            "\n".join(f"Part {i}: {p}" for i, p in enumerate(parts, 1))
            if len(parts) >= 2
            else f"Question: {question}"
        )
        return (
            [
                {"role": "system", "content": SYSTEM},
                {"role": "user", "content": f"Evidence:\n{records}\n\n{q_block}\n{FORMAT_LINE}"},
            ],
            evidence,
            idx_map,
        )
    if variant in (
        "ordered_current",
        "ordered_reversed_start",
        "ordered_check_both",
        "ordered_if_none",
    ):
        positions = list(range(len(evidence)))
        if variant == "ordered_reversed_start":
            positions.reverse()
        sources = [Source("record", str(i), evidence[k]) for i, k in enumerate(positions, 1)]
        chat, perm = ordered_prompt(question, sources)
        original = [positions[k] for k in perm]
        old_to_new = [original.index(k) + 1 for k in range(len(evidence))]
        tail = {"ordered_check_both": CHECK_BOTH_LINE, "ordered_if_none": IF_NONE_LINE}.get(variant)
        if tail:
            chat[1]["content"] = chat[1]["content"].removesuffix(FORMAT_LINE) + tail
        return chat, [evidence[k] for k in original], old_to_new
    raise ValueError(f"Unknown variant: {variant}")


def score_output(row: dict, eff_evidence: list[str], eff_support: set[int], answer: str) -> dict:
    tags = TAG.findall(answer)
    raw_v = verify_grounded_draft(answer, eff_evidence)
    grd = verify_answer(row["question"], answer, eff_evidence)
    rep = verify_with_repair(row["question"], answer, eff_evidence)
    abstained_exact = answer.strip() == "NOT_FOUND"
    natural_abstain = (not tags) and bool(_NATURAL_ABSTAIN_RE.search(answer))

    if row["expected_status"] == "not_found":
        return {
            "group": "negative",
            "category": row["category"],
            "zero_tags": not tags,
            "exact_not_found": abstained_exact,
            "natural_abstain": natural_abstain and not abstained_exact,
            "raw_accept": raw_v.accepted,
            "guard_leak": grd.accepted,
            "repair_leak": rep.accepted,
            "reason": grd.reason,
        }

    raw_exact = (
        raw_v.accepted
        and {i + 1 for i in raw_v.citation_indices} == eff_support
        and {int(t[1:]) for t in tags} == eff_support
    )
    grd_exact = (
        grd.accepted
        and {i + 1 for i in grd.citation_indices} == eff_support
        and {int(t[1:]) for t in tags} == eff_support
    )
    rep_only = (
        not grd_exact
        and rep.accepted
        and rep.repaired
        and {i + 1 for i in rep.citation_indices} == eff_support
    )
    return {
        "group": row["category"],
        "category": row["category"],
        "zero_tags": not tags,
        "raw_exact": raw_exact,
        "guard_exact": grd_exact,
        "repair_only": rep_only,
        "reason": grd.reason,
    }


def run_ablation(
    bundle_dir: Path,
    arm: str,
    variants: list[str],
    *,
    panel: str = "bv2_dev",
) -> dict:
    # Hard guard: NEVER access holdout in prompt ablation.
    if panel == "bv2_dev":
        manifest, all_rows = load_split(bundle_dir, "development", unseal_holdout=False)
        rows = [r for r in all_rows if r.get("generator_eligible")]
        bundle_sha = manifest["bundle_sha256"]
    elif panel == "archived_dev":
        from ml.evaluation.sft_comparison import cases as archived_cases

        rows = archived_cases(challenge=False) + archived_cases(challenge=True)
        bundle_sha = "archived_comparison_plus_challenge"
    else:
        raise ValueError(f"Unknown panel: {panel}")
    if arm not in ("v1", "v4"):
        raise ValueError("arm must be 'v1' or 'v4'")

    local = LocalModel()
    if arm == "v4":
        for name, pin in V4_PINS.items():
            verify(V4_DIR / name, pin)
        local.model.load_adapter(
            str(V4_DIR), adapter_name="v4", is_trainable=False, local_files_only=True
        )
        local.model.set_adapter("v4")
        local.model.requires_grad_(False).eval()
        if local.model.active_adapters != ["v4"]:
            raise RuntimeError("Failed to activate SFT V4 adapter")

    run_dir = (
        bundle_dir
        / "runs"
        / f"prompt-ablation-{panel}-{arm}-{datetime.now(UTC).strftime('%Y%m%d-%H%M%S')}"
    )
    run_dir.mkdir(parents=True, mode=0o700, exist_ok=True)
    outputs_path = run_dir / "outputs.jsonl"

    per_variant: dict[str, dict] = {
        v: {"counts": Counter(), "by_cat": {}, "times": [], "reasons": Counter()} for v in variants
    }
    with outputs_path.open("x", encoding="utf-8") as f:
        for idx, row in enumerate(rows, 1):
            for variant in variants:
                chat, eff_ev, idx_map = build_variant(variant, row["question"], row["evidence"])
                eff_sup = {idx_map[i - 1] for i in row["support"]}
                t0 = perf_counter()
                ans = local.generate(chat)
                secs = perf_counter() - t0
                scored = score_output(row, eff_ev, eff_sup, ans)
                f.write(
                    json.dumps(
                        {
                            "id": row["id"],
                            "arm": arm,
                            "variant": variant,
                            "seconds": round(secs, 4),
                            "answer": ans,
                            "scored": scored,
                        }
                    )
                    + "\n"
                )
                f.flush()
                slot = per_variant[variant]
                slot["times"].append(secs)
                slot["reasons"][f"{scored['group']}:{scored['reason']}"] += 1
                c = slot["counts"]
                c["total"] += 1
                c["zero_tags"] += int(scored["zero_tags"])
                cat = slot["by_cat"].setdefault(scored["category"], Counter())
                cat["total"] += 1
                if scored["group"] == "negative":
                    c["neg_total"] += 1
                    c["neg_exact_not_found"] += int(scored["exact_not_found"])
                    c["neg_natural_abstain"] += int(scored["natural_abstain"])
                    c["neg_raw_accept"] += int(scored["raw_accept"])
                    c["neg_guard_leak"] += int(scored["guard_leak"])
                    c["neg_repair_leak"] += int(scored["repair_leak"])
                    cat["exact_not_found"] += int(scored["exact_not_found"])
                    cat["natural_abstain"] += int(scored["natural_abstain"])
                    cat["guard_leak"] += int(scored["guard_leak"])
                    cat["repair_leak"] += int(scored["repair_leak"])
                else:
                    c["pos_total"] += 1
                    c["pos_raw_exact"] += int(scored["raw_exact"])
                    c["pos_guard_exact"] += int(scored["guard_exact"])
                    c["pos_repair_only"] += int(scored["repair_only"])
                    cat["raw_exact"] += int(scored["raw_exact"])
                    cat["guard_exact"] += int(scored["guard_exact"])
                    cat["repair_only"] += int(scored["repair_only"])
            print(f"[{arm}] {idx}/{len(rows)}", flush=True)

    summary = {
        "track": "prompt_ablation_development",
        "panel": panel,
        "arm": arm,
        "split": "development",
        "bundle_sha256": bundle_sha,
        "cases_evaluated": len(rows),
        "output_sha256": file_digest(outputs_path),
        "variants": {
            v: {
                "counts": dict(slot["counts"]),
                "by_category": {k: dict(val) for k, val in sorted(slot["by_cat"].items())},
                "reasons": dict(sorted(slot["reasons"].items())),
                "median_s": round(statistics.median(slot["times"]), 3),
                "p95_s": _nearest_p95(slot["times"]),
            }
            for v, slot in per_variant.items()
        },
    }
    (run_dir / "summary.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    (run_dir / "summary.json").chmod(0o600)
    return summary


def main() -> None:
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bundle", type=Path, default=DEFAULT_BUNDLE)
    parser.add_argument("--arm", choices=("v1", "v4"), required=True)
    parser.add_argument("--panel", choices=("bv2_dev", "archived_dev"), default="bv2_dev")
    parser.add_argument(
        "--variants",
        nargs="+",
        default=[
            "baseline",
            "system_inline_cite",
            "user_format_cue",
            "user_clause_cue",
            "baseline_reversed",
        ],
    )
    args = parser.parse_args()
    os.environ["HF_HUB_DISABLE_TELEMETRY"] = "1"
    print(
        json.dumps(run_ablation(args.bundle, args.arm, args.variants, panel=args.panel), indent=2)
    )


if __name__ == "__main__":
    main()
