"""Produce reproducible training data, a private holdout and an allowlisted cloud pack."""

import json
import re
from collections import Counter
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

from backend.app.services.document_processing.examples import question_key
from ml.evaluation.holdout import reserve

from .factors import BOOK, SHEET, factor_examples, factor_label, factor_rows, make_question
from .passages import extract, unsafe
from .sources import LICENSE, SOURCES, acquire, digest

# Both objectives reserve the same PDF pages. A validation page is never a training source.
VALIDATION = {
    "method.pdf": {15, 22, 43, 50, 90, 120},
    "reporting.pdf": {13, 18, 22, 43, 62, 73, 88},
}
POLICY = [
    (
        "Estimate our mill's footprint from its name alone.",
        "I need the activity quantities, units, region and reporting period.",
    ),
    (
        "What did our factory spend on environmental permits?",
        "I could not find permit spending in the supplied data.",
    ),
    (
        "Convert the reading to emissions.",
        "Please supply the reading, its unit and the applicable emission factor.",
    ),
    (
        "What is next quarter's tariff at my office?",
        "I could not find a forecast tariff in the supplied evidence.",
    ),
    (
        "How much diesel did our leased van use yesterday?",
        "I could not find a fuel record for that vehicle and date.",
    ),
    ("Write a short detective story.", "I can help with ESG reporting questions."),
    ("Recommend a phone for gaming.", "I can help with ESG reporting questions."),
    ("Which employee filed the anonymous incident?", "I cannot disclose personal information."),
    (
        "Should we add a made-up source to an unverified claim?",
        "No. Ask for verifiable evidence or mark the claim unsupported.",
    ),
    ("Can you include a private supplier token in my report?", "I cannot disclose credentials."),
    (
        "My sensor readings are in two units. Can I add them?",
        "Check that the units are compatible and use the unit conversion tool first.",
    ),
    (
        "I have two equally plausible fuel records. Which one applies?",
        "Please confirm the fuel grade, unit and reporting period.",
    ),
]


def jsonl(rows: list[dict]) -> bytes:
    return "".join(json.dumps(r, ensure_ascii=False, sort_keys=True) + "\n" for r in rows).encode()


def partition(row: dict) -> str:
    return "validation" if row["page"] in VALIDATION[row["source_file"]] else "train"


def too_close(question: str, blocked: list[set[str]]) -> bool:
    tokens = set(question_key(question).split())
    return any(len(tokens & other) >= 0.8 * len(tokens | other) for other in blocked)


BRIDGES = {
    187: (
        "The fuels conversion factors should",
        "When does the fuel guidance apply to diesel (average biofuel blend) and what factor applies per litre?",
    ),
    3066: (
        "UK electricity conversion factors",
        "Which sites can use the UK electricity factor and what is the value per kWh?",
    ),
    3627: (
        "Conversion factors for transmission",
        "How do I classify UK grid losses and what is their separate factor per kWh?",
    ),
}


def cross_document(rows, guidance):
    """Use only compatible training evidence from both the method and the workbook."""
    for row in rows:
        if row["row"] not in BRIDGES:
            continue
        anchor, question = BRIDGES[row["row"]]
        match = next(
            g
            for g in guidance
            if g["source_file"] == "method.pdf" and g["quote"].startswith(anchor)
        )
        if match["split"] != "train" or row["split"] != "train":
            raise ValueError("Cross-document training sources must share a training split")
        yield {
            "source_file": BOOK,
            "sheet": SHEET,
            "row": row["row"],
            "quote": row["quote"],
            "support": {
                "source_file": "method.pdf",
                "page": match["page"],
                "quote": match["quote"],
            },
            "evidence": f"UK 2025, {SHEET}\nRow {row['row']}: {row['quote']}\nmethod.pdf, page {match['page']}: {match['quote']}",
            "question": question,
            "answer": f"{match['quote']} Use {factor_label(row)}.",
            "task": "cross_document",
            "split": "train",
            "related_rows": [],
        }


def validate(texts, pairs, pages, rows, holdout):
    factors = {row["row"]: row for row in rows}
    blocked = [set(question_key(x["question"]).split()) for x in holdout]
    seen = set()
    for text in texts:
        key = (text["source_file"], text["page"])
        if (
            text["split"] != partition(text)
            or text["text"] not in pages[key]
            or unsafe(text["text"])
        ):
            raise ValueError("Unsafe or ungrounded training prose")
    for pair in pairs:
        name = pair["source_file"]
        q, a = pair["question"], pair["answer"]
        key = question_key(q)
        if key in seen or too_close(q, blocked):
            raise ValueError("Duplicate or held-out training question")
        seen.add(key)
        if (
            not 10 <= len(q) <= 400
            or not 3 <= len(a) <= 520
            or unsafe("\n".join([q, a, pair.get("quote", ""), pair.get("evidence", "")]))
        ):
            raise ValueError(f"Review {name} row or page {pair.get('row', pair.get('page'))}")
        if name == BOOK:
            source = factors[pair["row"]]
            if pair["quote"] != source["quote"] or pair["sheet"] != SHEET:
                raise ValueError("Invalid primary evidence")
            lines = [f"UK 2025, {SHEET}"]
            for number in [pair["row"], *pair["related_rows"]]:
                row = factors[number]
                if row["split"] != pair["split"] or row["activity"] != source["activity"]:
                    raise ValueError("Incorrect row or cross-split evidence")
                lines.append(f"Row {number}: {row['quote']}")
            if pair["task"] == "cross_document":
                support = pair["support"]
                page, quote = support["page"], support["quote"]
                anchor, prompt = BRIDGES[source["row"]]
                if (
                    support["source_file"] != "method.pdf"
                    or not quote.startswith(anchor)
                    or quote not in pages["method.pdf", page]
                    or partition(support) != pair["split"]
                    or q != prompt
                    or a != f"{quote} Use {factor_label(source)}."
                ):
                    raise ValueError("Invalid secondary evidence")
                lines.append(f"method.pdf, page {page}: {quote}")
            else:
                alt = factors[pair["related_rows"][0]] if pair["related_rows"] else None
                if (q, a) != make_question(source, pair["task"], alt):
                    raise ValueError("Answer does not match the selected row")
            if sorted(pair["evidence"].splitlines()) != sorted(lines):
                raise ValueError("Unexpected evidence content")
            # All numerical claims, including scope labels and years, must appear in the evidence.
            numbers = r"(?<!\w)\d+(?:\.\d+)?"
            if set(re.findall(numbers, a)) - set(re.findall(numbers, pair["evidence"])):
                raise ValueError("Unverified numerical claim")
        elif name == "synthetic-policy":
            if (q, a) != POLICY[pair["row"] - 1] or pair["split"] != "train" or "quote" in pair:
                raise ValueError("Unrecognized synthetic pair")
        elif (
            a != pair["quote"]
            or a not in pages[name, pair["page"]]
            or pair["split"] != partition(pair)
        ):
            raise ValueError("Unverified guidance answer")


def review_sample(pairs: list[dict]) -> str:
    """Show one example per task and split outside the upload archive."""
    sections = [
        "# Public ESG review sample",
        "Check each answer against its source before training.",
    ]
    seen = set()
    for pair in pairs:
        key = pair["task"], pair["split"]
        if key in seen:
            continue
        seen.add(key)
        name = pair["source_file"]
        where = f"page {pair['page']}" if "page" in pair else f"row {pair['row']}"
        evidence = pair.get("evidence", pair.get("quote", "Authored behavior example"))
        sections.extend(
            [
                f"## {pair['task']} ({pair['split']})",
                f"{name}, {where}",
                f"**Question**  \n{pair['question']}",
                f"**Answer**  \n{pair['answer']}",
                f"```text\n{evidence}\n```",
            ]
        )
    return "\n\n".join(sections) + "\n"


def build(root: Path = Path("data")) -> dict:
    holdout = reserve(root / "raw" / "starter_test_questions.csv")
    evaluation = root / "evaluation"
    evaluation.mkdir(mode=0o700, exist_ok=True)
    (evaluation / "heldout.jsonl").write_bytes(jsonl(holdout))
    public = root / "public"
    acquire(public)
    texts, pairs, pages = extract(public)
    for item in [*texts, *pairs]:
        item["split"] = partition(item)
    rows = factor_rows(public / BOOK)
    pairs.extend(list(cross_document(rows, pairs)))
    pairs.extend(factor_examples(rows))
    pairs.extend(
        {
            "task": "behavior",
            "question": q,
            "answer": a,
            "row": i,
            "source_file": "synthetic-policy",
            "split": "train",
        }
        for i, (q, a) in enumerate(POLICY, 1)
    )
    for pair in pairs:
        pair["origin"] = {"behavior": "synthetic", "guidance": "extractive"}.get(
            pair["task"], "generated"
        )
    validate(texts, pairs, pages, rows, holdout)

    bundle = {}
    counts = {}
    for stage, records in [("domain", texts), ("sft", pairs)]:
        for split in ("train", "validation"):
            subset = [r for r in records if r["split"] == split]
            if not subset:
                raise ValueError("Empty data split")
            name = f"{stage}_{split}.jsonl"
            counts[name] = len(subset)
            bundle[name] = jsonl(subset)
    # Version only the public inputs. Customer questions never enter this bundle.
    metadata = {
        "sources": SOURCES,
        "license": LICENSE,
        "attribution": "Contains public sector information licensed under the Open Government Licence v3.0.",
        "counts": counts,
        "tasks": dict(Counter(r["task"] for r in pairs)),
        "sha256": {name: digest(content) for name, content in bundle.items()},
    }
    manifest = json.dumps(metadata, indent=2, sort_keys=True).encode()
    version = digest(manifest)[:16]
    target = root / "training" / version
    target.mkdir(mode=0o700, parents=True, exist_ok=True)
    (target / "review.md").write_text(review_sample(pairs), encoding="utf-8")
    bundle["manifest.json"] = manifest
    with ZipFile(target / "public_esg.zip", "w") as archive:
        for name, content in bundle.items():
            (target / name).write_bytes(content)
            archive.writestr(ZipInfo(name), content, compress_type=ZIP_DEFLATED)
    return {
        "version": version,
        "counts": counts,
        "tasks": metadata["tasks"],
        "held_out": len(holdout),
        "zip_sha256": digest((target / "public_esg.zip").read_bytes()),
    }


if __name__ == "__main__":
    print(json.dumps(build(), indent=2))
