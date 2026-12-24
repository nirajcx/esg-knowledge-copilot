"""Offline, aggregate-only replay on the two archived synthetic regression panels."""

import json
from collections import Counter

from backend.app.services.answer_checks import verify_answer, verify_with_repair
from ml.evaluation.sft_comparison import PRIVATE, cases, reference_controls
from ml.inference.assets import verify

RUNS = ("sft-v3-eval-20261224-074243", "sft-v4-eval-20261224-081522")


def evaluate(rows, outputs):
    by_id = {r["id"]: r for r in rows}
    if (
        len(by_id) != len(rows)
        or len(outputs) != len(rows)
        or {o["id"] for o in outputs} != set(by_id)
        or len({o["arm"] for o in outputs}) != 1
    ):
        raise ValueError("Incomplete or mixed panel")
    counts = {"single": Counter(), "multi": Counter(), "negative": Counter()}
    for output in outputs:
        row = by_id[output["id"]]
        expected = set(row["support"])
        group = counts["negative" if not expected else "single" if len(expected) == 1 else "multi"]
        group["total"] += 1
        # Gold support is used only after the verifier has returned its decision.
        args = row["question"], output["answer"], row["evidence"]
        for key, fn in (("guard", verify_answer), ("with_repair", verify_with_repair)):
            result = fn(*args)
            if not result.accepted:
                continue
            actual = {i + 1 for i in result.citation_indices}
            group[
                key + "_supported" if expected and actual == expected else key + "_unsupported"
            ] += 1
    return dict(counts=counts, controls=reference_controls(rows))


def replay(run):
    folder = PRIVATE / run
    panels = json.loads((folder / "summary.json").read_bytes())["panels"]
    result = {}
    for name in ("comparison", "challenge"):
        path = folder / f"{name}_outputs.jsonl"
        verify(path, panels[name]["output_sha256"])
        rows = cases(challenge=name == "challenge")
        outputs = list(map(json.loads, path.read_text().splitlines()))
        result[name] = evaluate(rows, outputs)
    return result


if __name__ == "__main__":
    print(json.dumps({run: replay(run) for run in RUNS}, indent=2))
