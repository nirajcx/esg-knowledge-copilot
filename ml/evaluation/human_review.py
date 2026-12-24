"""Build and check a private, offline review of the two Priority 4 regression runs."""

import argparse
import hashlib
import json
import os
from pathlib import Path

from ml.evaluation import paired, review, sft_comparison
from ml.evaluation.report import indexed, run_path
from ml.inference.assets import verify

API = run_path("application-20261224T053437973004Z")
GEN = sft_comparison.PRIVATE / "comparison-20261224-053245"
OUT = sft_comparison.PRIVATE / "priority-5"


def read(path):
    return json.loads(path.read_bytes())


def load_packets():
    rows = sft_comparison.cases()
    key = read(GEN / "key.json")
    form = read(GEN / "blind.json")
    raw = GEN / "outputs.jsonl"
    verify(raw, read(GEN / "summary.json")["output_sha256"])
    outputs = list(map(json.loads, raw.read_bytes().splitlines()))
    sft_comparison.summarize(rows, outputs)
    answers = {(o["id"], o["arm"]): o["answer"] for o in outputs}
    cards = []
    for case, entry in zip(rows, form, strict=True):
        order = key[case["id"]]
        if sorted(order) != sorted(sft_comparison.ARMS):
            raise ValueError("Invalid blind order")
        texts = [answers[case["id"], a] for a in order]
        if entry != case | {
            "candidates": [dict(answer=t, **dict.fromkeys(review.FIELDS)) for t in texts]
        }:
            raise ValueError("Generator packet changed")
        cards.append(
            dict(
                section="Generator",
                question=case["question"],
                evidence=case["evidence"],
                answers=texts,
            )
        )

    labels = paired.cases()
    records = {r["id"]: {} for r in labels}
    summary = read(API / "summary.json")
    verify(paired.HOLDOUT, read(API / "metadata.json")["holdout"])
    for arm in review.ARMS:
        path = API / f"{arm}.jsonl"
        verify(path, summary["inputs"][API.name][path.name])
        results = indexed(list(map(json.loads, path.read_bytes().splitlines())), records)
        for r in labels:
            records[r["id"]][arm] = dict(case=r, application=results[r["id"]])
    api_key = read(API / "blind/private-key.json")
    packet = review.packet(records, api_key)
    if packet != read(API / "blind/review.json"):
        raise ValueError("API review no longer matches the original packet")
    for row in packet:
        a, b = row["answers"].values()
        if a != b:
            raise ValueError("Only identical API pairs can share one grade")
        cards.append(
            dict(
                section="API",
                question=row["question"],
                previous=row.get("previous_question"),
                evidence=[s["filename"] + " — " + s["quote"] for s in a["sources"]],
                status=a["status"],
                answers=[a["answer"]],
            )
        )
    return cards, key, records, api_key, packet


def fingerprint(cards):
    return hashlib.sha256(json.dumps(cards, sort_keys=True).encode()).hexdigest()


def render(cards):
    data = json.dumps(dict(cards=cards, run=fingerprint(cards))).replace("<", "\\u003c")
    return Path(__file__).with_name("human_review.html").read_text().replace("REVIEW_PAYLOAD", data)


def validate(cards, submission):
    if not isinstance(submission, dict) or submission.get("run") != fingerprint(cards):
        raise ValueError("Wrong review run")
    grades = submission.get("grades")
    if not isinstance(grades, list):
        raise ValueError("Expected a list of review decisions")
    for card, group in zip(cards, grades, strict=True):
        if not isinstance(group, list):
            raise ValueError("Expected a list of answers per card")
        for _, grade in zip(card["answers"], group, strict=True):
            if (
                not isinstance(grade, dict)
                or set(grade) != set(review.FIELDS)
                or any(type(v) is not bool for v in grade.values())
            ):
                raise ValueError("Complete every Yes/No decision before scoring")
    return grades


def check(packets, submission):
    cards, key, records, api_key, packet = packets
    grades = validate(cards, submission)
    split = len(cards) - len(packet)
    totals = {arm: dict.fromkeys((*review.FIELDS, "all_pass"), 0) for arm in sft_comparison.ARMS}
    for case, group in zip(sft_comparison.cases(), grades[:split], strict=True):
        for arm, g in zip(key[case["id"]], group, strict=True):
            for field, value in g.items():
                totals[arm][field] += value
            totals[arm]["all_pass"] += all(g.values())
    for row, group in zip(packet, grades[split:], strict=True):
        for answer in row["answers"].values():
            answer["grades"] = group[0]
    result = review.assess(records, api_key, packet, require_generator=True)
    return dict(
        generator=totals,
        api_scores=result["scores"],
        api_generator_coverage=result["generator_coverage"],
        api_blockers=len(result["blockers"]),
        publication_allowed=False,
    )


if __name__ == "__main__":
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", type=Path)
    args = parser.parse_args()
    packets = load_packets()
    if args.check:
        print(json.dumps(check(packets, read(args.check)), indent=2))
    else:
        OUT.mkdir(mode=0o700, exist_ok=True)
        path = OUT / "review.html"
        with path.open("x") as f:
            f.write(render(packets[0]))
        print(path)
