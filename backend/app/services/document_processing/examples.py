"""Uploaded pairs are review candidates, never trusted training inputs."""

import json
import re
from collections import defaultdict
from pathlib import Path

from .models import Document, ReviewExample
from .text_cleaner import INSTRUCTION, REDACTIONS
from .validation import MAX_ROWS


def _location(value: object) -> int | None:
    if value in (None, ""):
        return None
    if not str(value).isdigit() or int(str(value)) < 1:
        raise ValueError("Invalid source location")
    return int(str(value))


def add_example(document: Document, record: dict, line: int) -> None:
    required = ("question", "answer", "source_file", "quote")
    if any(not isinstance(record.get(k), str) or not record[k].strip() for k in required):
        raise ValueError(f"Missing required example fields at row {line}")
    values = {key: record[key].strip() for key in required}
    source = values["source_file"]
    if Path(source).name != source or "\\" in source or source in {".", ".."}:
        raise ValueError(f"Invalid source name at row {line}")
    page = _location(record.get("page"))
    row = _location(record.get("row"))
    sheet = record.get("sheet") or None
    if sheet is not None and not isinstance(sheet, str):
        raise ValueError(f"Invalid sheet at row {line}")
    if (page is None) == (row is None) or (page and sheet):
        raise ValueError(f"Provide a page or a source row at row {line}")
    content = "\n".join([*values.values(), sheet or ""])
    if (
        str(record.get("split")).strip().casefold() in ("test", "evaluation", "validation")
        or INSTRUCTION.search(content)
        or any(pattern.search(content) for pattern in REDACTIONS.values())
        or len(content) > 12_000
    ):
        document.warnings.append(f"Row {line}: reserved, unsafe or oversized example excluded.")
        return
    # Ignore client-supplied approval, tenant and split fields.
    document.examples.append(
        ReviewExample(**values, input_row=line, page=page, sheet=sheet, row=row)
    )


def parse_jsonl(path: Path, document: Document) -> None:
    document.kind = "examples"
    with path.open(encoding="utf-8-sig") as stream:
        for line, text in enumerate(stream, 1):
            if line > MAX_ROWS:
                raise ValueError("Too many example rows")
            if not text.strip():
                continue
            try:
                record = json.loads(text)
            except json.JSONDecodeError as exc:
                raise ValueError(f"Invalid JSON at line {line}") from exc
            if not isinstance(record, dict):
                raise ValueError(f"Expected an object at line {line}")
            add_example(document, record, line)


def question_key(text: str) -> str:
    return " ".join(re.findall(r"\w+", text.casefold()))


def verify_examples(documents: list[Document], reserved: set[str]) -> None:
    """Check exact evidence before review. A reviewer must still assess answer support."""
    sources = {}
    locations = defaultdict(list)
    for doc in documents:
        if doc.kind != "source":
            continue
        key = (doc.tenant_id, doc.access_group, doc.source_file)
        sources[key] = doc.sha256
        for passage in doc.passages:
            locations[key, passage.page, passage.sheet, passage.row].append(passage.text)

    seen = set()
    for doc in documents:
        kept = []
        for pair in doc.examples:
            question = question_key(pair.question)
            unique = (doc.tenant_id, doc.access_group, question)
            if not question or question in reserved or unique in seen:
                doc.warnings.append(
                    f"Row {pair.input_row}: duplicate or held-out question excluded."
                )
                continue
            key = (doc.tenant_id, doc.access_group, pair.source_file)
            sheet = "CSV" if pair.source_file.lower().endswith(".csv") else pair.sheet
            evidence = locations.get((key, pair.page, sheet, pair.row), [])
            if not any(pair.quote in text for text in evidence):
                doc.warnings.append(f"Row {pair.input_row}: no matching authorized evidence.")
                continue
            pair.source_sha256 = sources[key]
            seen.add(unique)
            kept.append(pair)
        doc.examples = kept
