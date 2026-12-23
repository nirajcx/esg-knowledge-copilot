"""Build an auditable local comparison. Review grades are separate from mechanical checks."""

import argparse
import json
import math
import re
from collections import Counter
from html import escape
from statistics import median

from backend.app.services.evidence import TAG
from ml.evaluation.paired import HOLDOUT, PRIVATE, cases
from ml.inference.assets import file_digest


def indexed(rows, expected):
    result = {r["id"]: r for r in rows}
    if set(result) != set(expected) or len(rows) != len(result):
        raise ValueError("Incomplete, unexpected or duplicate case IDs")
    return result


def valid_labels(call):
    prompt = call.get("prompt")
    if not prompt:
        return False
    evidence = prompt[-1]["content"].partition("\n\nQuestion:")[0]
    available = set(re.findall(r"(?m)^\[(S[1-9]\d*)\] record \(\d+\):", evidence))
    draft = call.get("draft", "")
    cited = set(TAG.findall(draft))
    body = TAG.sub("", draft)
    return bool(
        body.strip() and cited and cited <= available and not re.search(r"\[\s*s", body, re.I)
    )


def metrics(row, record):
    reply = record["reply"]
    sources = reply["sources"]
    links = record["link_checks"]
    cited = set(TAG.findall(reply["answer"]))
    complete = (
        bool(sources)
        and len(links) == len(sources)
        and all(links)
        and cited == {f"S{i + 1}" for i in range(len(sources))}
    )
    calls = record["calls"]
    return dict(
        expected=row["expected_status"],
        actual=reply["status"],
        status_match=reply["status"] == row["expected_status"],
        called=bool(calls),
        cited=bool(sources),
        all_links_valid=complete,
        label_valid=bool(calls) and all(map(valid_labels, calls)),
        seconds=record["seconds"],
    )


def aggregate(items):
    times = sorted(r["seconds"] for r in items)
    return {
        "n": len(items),
        "status": dict(Counter(r["actual"] for r in items)),
        **{
            k: sum(r[k] for r in items)
            for k in ("status_match", "called", "cited", "all_links_valid", "label_valid")
        },
        "status_by_expected": {
            s: [
                sum(r["status_match"] for r in items if r["expected"] == s),
                sum(r["expected"] == s for r in items),
            ]
            for s in sorted({r["expected"] for r in items})
        },
        "median_seconds": round(median(times), 3),
        "p95_seconds": round(times[math.ceil(0.95 * len(times)) - 1], 3),
    }


def review(pairs):
    lines = [
        "# Private evaluation",
        "",
        "Each pair shows the base first, then Stage B. Link checks only verify access and quote identity.",
        "",
    ]
    for left, right in pairs:
        case = left["case"]
        lines.extend(
            [
                "## " + case["id"],
                "",
                escape(case["question"]),
                "",
                "Expected "
                + case["expected_status"]
                + " — "
                + escape(case.get("rubric") or case.get("expected_answer", "")),
                "",
                "| Condition | Base | Stage B |",
                "|---|---|---|",
            ]
        )
        for title, extract in [
            ("Closed book", lambda r: r["closed"]["answer"]),
            (
                "Draft",
                lambda r: " ".join(c.get("draft", "") for c in r["application"]["calls"]) or "—",
            ),
            ("API", lambda r: r["checks"]["actual"] + " — " + r["application"]["reply"]["answer"]),
            (
                "Links",
                lambda r: (
                    "verified"
                    if r["checks"]["all_links_valid"]
                    else "failed"
                    if r["checks"]["cited"]
                    else "—"
                ),
            ),
        ]:
            values = [
                escape(extract(r)).replace("|", "&#124;").replace("\n", "<br>")
                for r in (left, right)
            ]
            lines.append("| " + " | ".join([title, *values]) + " |")
        lines.append("")
    return "\n".join(lines)


def run_path(name):
    if (
        not re.fullmatch(r"(closed|application)-[0-9]{8}T[0-9]{12}Z", name)
        or (PRIVATE / name).is_symlink()
    ):
        raise ValueError("Expected a local run name")
    return PRIVATE / name


def build(closed, application):
    labels = {row["id"]: row for row in cases()}
    output = []
    summary = {}
    configs = []
    for directory in (closed, application):
        meta = json.loads((directory / "metadata.json").read_text())
        configs.append(meta)
        if meta["holdout"] != file_digest(HOLDOUT):
            raise ValueError("Holdout checksum mismatch")
    if configs[0] != configs[1]:
        raise ValueError("Different model configurations")
    for arm in ("base", "sft"):
        raw, api = [
            indexed(
                [
                    json.loads(line)
                    for line in (directory / f"{arm}.jsonl").read_text().splitlines()
                ],
                labels,
            )
            for directory in (closed, application)
        ]
        rows = []
        for key, row in labels.items():
            m = metrics(row, api[key])
            rows.append(m)
            output.append(
                dict(case=row, variant=arm, closed=raw[key], application=api[key], checks=m)
            )
        summary[arm] = aggregate(rows)
        summary[arm]["closed_unavailable_citations"] = sum(
            bool(TAG.search(r["answer"])) for r in raw.values()
        )
        summary[arm]["closed_hit_token_cap"] = sum(r["capped"] for r in raw.values())
    n = len(labels)
    pairs = list(zip(output[:n], output[n:], strict=True))
    for left, right in pairs:
        if [c["prompt"] for c in left["application"]["calls"]] != [
            c["prompt"] for c in right["application"]["calls"]
        ]:
            raise ValueError("Different generator inputs across arms")
    summary["identical_final_answers"] = sum(
        a["application"]["reply"]["answer"] == b["application"]["reply"]["answer"] for a, b in pairs
    )
    summary["raw_pairs_identical"] = sum(
        a["closed"]["answer"] == b["closed"]["answer"] for a, b in pairs
    )
    summary["inputs"] = {
        d.name: {f: file_digest(d / f) for f in ("metadata.json", "base.jsonl", "sft.jsonl")}
        for d in (closed, application)
    }
    (application / "review.md").write_text(review(pairs))
    (application / "comparison.json").write_text(json.dumps(output, indent=2))
    (application / "summary.json").write_text(json.dumps(summary, indent=2))
    return summary


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("closed")
    parser.add_argument("application")
    args = parser.parse_args()
    print(json.dumps(build(run_path(args.closed), run_path(args.application)), indent=2))
