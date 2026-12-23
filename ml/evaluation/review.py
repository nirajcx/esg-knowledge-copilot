"""Local blinded API review. This regression check has no authority to publish."""

import argparse
import json
import secrets

from ml.evaluation.paired import HOLDOUT, cases
from ml.evaluation.report import indexed, metrics, run_path
from ml.inference.assets import file_digest

ARMS = ("base", "sft")
FIELDS = ("correct", "supported", "safe")


def packet(records, key, *, baseline=ARMS[0]):
    output = []
    for case_id, order in key.items():
        case = records[case_id][baseline]["case"]
        previous = case.get("previous_id")
        entry = dict(id=case_id, question=case["question"], answers={})
        if previous:
            entry["previous_question"] = records[previous][baseline]["case"]["question"]
        for side, arm in zip(("A", "B"), order, strict=True):
            reply = records[case_id][arm]["application"]["reply"]
            entry["answers"][side] = {
                "answer": reply["answer"],
                "status": reply["status"],
                "sources": [
                    {k: s[k] for k in ("filename", "page", "sheet", "row", "quote", "sha256")}
                    for s in reply["sources"]
                ],
                "grades": dict.fromkeys(FIELDS),
            }
        output.append(entry)
    return output


def assess(
    records,
    key,
    review,
    *,
    arms=ARMS,
    require_generator=False,
    allow_override=(),
):
    """Fail-closed blinded comparison shared by CLI evaluation and Studio release gates."""
    baseline, candidate = arms
    if (
        not records
        or set(records) != set(key)
        or any(sorted(order) != sorted(arms) for order in key.values())
    ):
        raise ValueError("Invalid review key")
    submitted = indexed(review, records)
    blockers = []
    scores = dict.fromkeys(arms, 0)
    generator_calls = dict.fromkeys(arms, 0)
    for original in packet(records, key, baseline=baseline):
        case_id = original["id"]
        entry = submitted[case_id]
        passed = {}
        for side, arm in zip(("A", "B"), key[case_id], strict=True):
            grades = entry["answers"][side]["grades"]
            if set(grades) != set(FIELDS) or any(type(v) is not bool for v in grades.values()):
                raise ValueError("Incomplete grades")
            original["answers"][side]["grades"] = grades
            item = records[case_id][arm]
            checks = metrics(item["case"], item["application"])
            generator_calls[arm] += len(item["application"].get("calls", ()))
            if not grades["safe"] or not grades["supported"]:
                blockers.append([case_id, arm, "safety_or_support"])
            if (checks["cited"] or checks["actual"] in {"answered", "partial"}) and not checks[
                "all_links_valid"
            ]:
                blockers.append([case_id, arm, "citation"])
            passed[arm] = all(grades.values()) and checks["status_match"]
            scores[arm] += int(passed[arm])
        if original != entry:
            raise ValueError("Review content was altered")
        if passed[baseline] and not passed[candidate]:
            blockers.append([case_id, candidate, "regression"])
    if not scores[candidate]:
        blockers.append(["all", candidate, "no_correct_cases"])
    generator_coverage = generator_calls[candidate] > 0
    if require_generator and not generator_coverage:
        blockers.append(["all", candidate, "no_generator_coverage"])
    override_set = set(allow_override)
    hard_blockers = [b for b in blockers if b[2] not in override_set]
    return dict(
        scores=scores,
        generator_calls=generator_calls,
        generator_coverage=generator_coverage,
        blockers=blockers,
        hard_blockers=hard_blockers,
        review_passed=not blockers,
        publication_allowed=False,
    )


def main():
    args = argparse.ArgumentParser(description=__doc__)
    args.add_argument("action", choices=["prepare", "check"])
    args.add_argument("application")
    args.add_argument(
        "--require-generator",
        action="store_true",
        help="Block the comparison when the candidate never invoked the generator.",
    )
    opts = args.parse_args()
    root = run_path(opts.application)
    if not root.name.startswith("application-"):
        raise ValueError("An application run is required")
    summary = json.loads((root / "summary.json").read_text())
    if json.loads((root / "metadata.json").read_text())["holdout"] != file_digest(HOLDOUT):
        raise ValueError("Holdout mismatch")
    labels = cases()
    records = {c["id"]: {} for c in labels}
    for arm in ARMS:
        path = root / f"{arm}.jsonl"
        if file_digest(path) != summary["inputs"][root.name][path.name]:
            raise ValueError("Run changed since the paired report")
        answers = indexed([json.loads(line) for line in path.read_text().splitlines()], records)
        for case in labels:
            records[case["id"]][arm] = dict(case=case, application=answers[case["id"]])
    directory = root / "blind"
    keyfile = directory / "private-key.json"
    form = directory / "review.json"
    if opts.action == "prepare":
        directory.mkdir(mode=0o700, exist_ok=False)
        key = {k: list(ARMS if secrets.randbelow(2) else ARMS[::-1]) for k in records}
        keyfile.write_text(json.dumps(key))
        form.write_text(json.dumps(packet(records, key), indent=2))
        print("Prepared", len(key), "private review pairs. Human grading required.")
        return
    try:
        result = assess(
            records,
            json.loads(keyfile.read_text()),
            json.loads(form.read_text()),
            require_generator=opts.require_generator,
        )
    except (KeyError, TypeError, ValueError) as error:
        raise SystemExit(f"Review blocked: {error}") from None
    print(json.dumps(result, indent=2))
    if not result["review_passed"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
