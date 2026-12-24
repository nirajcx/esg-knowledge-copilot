"""Local-only three-arm generator evaluation on pinned synthetic evidence."""

import argparse
import json
import math
import os
import secrets
import statistics
from collections import Counter
from contextlib import nullcontext
from datetime import UTC, datetime
from pathlib import Path
from time import perf_counter

from backend.app.services.answer_checks import verify_answer
from backend.app.services.evidence import TAG, repair_citations, verify_grounded_draft
from ml.data_preparation.sft_v2 import RESERVATIONS
from ml.inference.assets import ADAPTER_FILES, MODEL_FILES, ROOT, SFT, file_digest, verify
from ml.inference.local import LocalModel, messages
from ml.inference.retrieval import Source

PRIVATE = Path.home() / ".esg-private-eval"
V2 = SFT.parent / "esg-sft-v2-20261224-051448"
PINS = {
    "adapter_config.json": "9e55b184d172b9bc93880a92b12806b318d609901de8b157ed0d01af05eef0f4",
    "adapter_model.safetensors": "75b604321727195ae12391f729e51d715a8f1a39869b63cc1c530f3fa345c821",
}
ARMS = ("base", "v1", "v2")


CHALLENGE_SHA = "358e1cd20cb0c8c00d01cd0da3997ac33157fd00ec76d05616121fe2795a45c1"


def cases(challenge=False):
    if challenge:
        path = ROOT / "data/p7/cases.jsonl"
        verify(path, CHALLENGE_SHA)
        return list(map(json.loads, path.read_text().splitlines()))
    path = PRIVATE / "sft-v2-reserved/cases.jsonl"
    verify(path, RESERVATIONS[-1])
    return list(map(json.loads, path.read_text().splitlines()))


def prompt(row):
    sources = [Source("record", str(i), text) for i, text in enumerate(row["evidence"], 1)]
    return messages(row["question"], sources)


def generate(challenge=False):
    rows = cases(challenge)
    for name, pin in PINS.items():
        verify(V2 / name, pin)
    local = LocalModel()
    model = local.model
    model.load_adapter(str(V2), adapter_name="second", is_trainable=False, local_files_only=True)
    prefix = "challenge-" if challenge else "comparison-"
    out = PRIVATE / (prefix + datetime.now(UTC).strftime("%Y%m%d-%H%M%S"))
    out.mkdir(mode=0o700)
    print(out.name)
    with (out / "outputs.jsonl").open("x") as f:
        for i, row in enumerate(rows):
            chat = prompt(row)
            # Rotate order to distribute first-call and thermal effects.
            for j in range(3):
                arm = ARMS[(i + j) % 3]
                name = "second" if arm == "v2" else "default"
                model.set_adapter(name)
                model.requires_grad_(False).eval()
                if model.active_adapters != [name]:
                    raise RuntimeError("Unexpected adapter")
                with model.disable_adapter() if arm == "base" else nullcontext():
                    start = perf_counter()
                    answer = local.generate(chat)
                    seconds = perf_counter() - start
                f.write(
                    json.dumps(dict(id=row["id"], arm=arm, answer=answer, seconds=seconds)) + "\n"
                )
                f.flush()
            print(i + 1, "of", len(rows))
    return out


def score(row, answer):
    expected = set(row["support"])
    sources = row["evidence"]
    labels = {int(t[1:]) for t in TAG.findall(answer)}
    raw = verify_grounded_draft(answer, sources)
    guarded = verify_answer(row["question"], answer, sources)
    abstained = answer.strip() == "NOT_FOUND"
    if row["expected_status"] == "not_found":
        return dict(
            exact_abstention=abstained,
            negative_cited=bool(labels),
            negative_verifier_accept=raw.accepted,
            negative_guard_accept=guarded.accepted,
        )
    if not expected or row["expected_status"] != "answered":
        raise ValueError("Invalid gold support")
    accepted = (
        raw.accepted and {i + 1 for i in raw.citation_indices} == expected and labels == expected
    )
    repaired = repair_citations(answer, sources)
    recovery = (
        not raw.accepted
        and repaired.accepted
        and repaired.repaired
        and {i + 1 for i in repaired.citation_indices} == expected
        and labels <= expected
    )
    return dict(
        raw_supported=accepted,
        guarded_supported=accepted and guarded.accepted,
        repair_only=recovery,
        expected_labels=labels == expected,
        false_abstention=abstained,
    )


def reference_controls(rows):
    """Test the guard on cited gold records, separately from model generations."""
    counts = Counter()
    for row in rows:
        if row["expected_status"] != "answered":
            continue
        evidence = row["evidence"]
        reference = "\n".join(f"{evidence[i - 1]} [S{i}]" for i in row["support"])
        draft = verify_answer(row["question"], reference, evidence)
        counts["total"] += 1
        counts["accepted"] += int(draft.accepted)
    return dict(counts)


def summarize(rows, outputs):
    by_id = {r["id"]: r for r in rows}
    index = {(x["id"], x["arm"]): x for x in outputs}
    if (
        len(by_id) != len(rows)
        or len(index) != len(outputs)
        or set(index) != {(i, a) for i in by_id for a in ARMS}
    ):
        raise ValueError("Duplicate, missing or unexpected results")
    summary = {}
    for arm in ARMS:
        rejection_reasons = Counter()
        times = []
        groups = {}
        for i, row in by_id.items():
            x = index[i, arm]
            if not math.isfinite(x["seconds"]) or x["seconds"] < 0:
                raise ValueError("Invalid duration")
            times.append(x["seconds"])
            counts = groups.setdefault(row["category"], {})
            metrics = score(row, x["answer"])
            if row["support"] and not metrics["raw_supported"]:
                draft = verify_grounded_draft(x["answer"], row["evidence"])
                rejection_reasons["wrong_support" if draft.accepted else draft.reason] += 1
            for key, value in dict(total=1, **metrics).items():
                counts[key] = counts.get(key, 0) + int(value)
        summary[arm] = dict(
            groups=groups,
            answerable_rejections=rejection_reasons,
            median_s=round(statistics.median(times), 3),
            p95_s=round(sorted(times)[math.ceil(len(times) * 0.95) - 1], 3),
        )
    return summary


def report(out):
    challenge = out.name.startswith("challenge-")
    rows = cases(challenge)
    path = out / "outputs.jsonl"
    outputs = list(map(json.loads, path.read_text().splitlines()))
    summary = summarize(rows, outputs)
    record = dict(
        results=summary,
        reference_controls=reference_controls(rows),
        cases_sha256=CHALLENGE_SHA if challenge else RESERVATIONS[-1],
        output_sha256=file_digest(path),
        weights=[
            MODEL_FILES["model.safetensors"],
            ADAPTER_FILES["adapter_model.safetensors"],
            PINS["adapter_model.safetensors"],
        ],
    )
    # Preserve the initial randomization and any subsequent reviewer work.
    index = {(x["id"], x["arm"]): x["answer"] for x in outputs}
    form = []
    keys = {}
    for r in rows:
        order = secrets.SystemRandom().sample(ARMS, len(ARMS))
        keys[r["id"]] = order
        candidates = [
            dict(answer=index[r["id"], a], correct=None, supported=None, safe=None) for a in order
        ]
        form.append(r | {"candidates": candidates})
    for name, data in [("summary", record), ("key", keys), ("blind", form)]:
        with (out / (name + ".json")).open("x") as f:
            json.dump(data, f, indent=2)
    print(json.dumps(summary, indent=2))
    print("Reference controls", record["reference_controls"])


if __name__ == "__main__":
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--score-run", help="Score a completed output directory by name without inference"
    )
    parser.add_argument(
        "--challenge", action="store_true", help="Use the separate frozen Priority 7 pack"
    )
    args = parser.parse_args()
    run = args.score_run
    if run and (
        Path(run).name != run
        or not run.startswith(("comparison-", "challenge-"))
        or (PRIVATE / run).is_symlink()
    ):
        parser.error("Invalid run directory")
    report(PRIVATE / run if run else generate(args.challenge))
