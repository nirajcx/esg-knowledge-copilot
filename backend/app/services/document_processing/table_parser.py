"""Keep physical row numbers and structured values for deterministic calculations."""

import csv
import re
from collections.abc import Iterator
from pathlib import Path

from openpyxl import load_workbook

from .examples import add_example
from .models import Document, Passage
from .text_cleaner import INSTRUCTION, clean_text
from .validation import MAX_ROWS

PRIVATE_COLUMN = re.compile(
    r"^(?:(?:employee|contact|manager|full|personal|first|last|vendor)[ _-]?name"
    r"|phone|mobile|e-?mail|password|api[ _-]?key|secret|token)$",
    re.IGNORECASE,
)


def column_key(label: str) -> str:
    return re.sub(r"[\s_-]+", "_", label.strip().casefold())


def _read_table(document: Document, sheet: str, rows: Iterator[tuple[int, list[str]]]) -> None:
    headers = []
    for number, values in rows:
        if number > MAX_ROWS + 1 or len(values) > 256:
            raise ValueError("Table exceeds row or column limits")
        if not any(values):
            continue
        if not headers:
            # Some workbooks put a merged title or disclaimer above the header.
            if len(values) > 1 and sum(bool(v) for v in values) == 1:
                document.warnings.append(f"{sheet} row {number}: skipped single-cell preamble.")
                continue
            headers = values
            keys = [column_key(h) for h in headers]
            if not all(headers) or len(set(keys)) != len(headers):
                raise ValueError(f"Missing or duplicate column names at row {number}")
            if clean_text(" | ".join(headers), []) != " | ".join(headers):
                raise ValueError("Unsafe column names")
            if {"expected_status", "expected_answer"} & set(keys):
                document.kind = "evaluation"
                document.passages.clear()
                return
            if {"question", "answer"} <= set(keys):
                if sheet != "CSV":
                    raise ValueError("Use CSV or JSONL for training examples")
                document.kind = "examples"
                headers = keys
            continue

        label = f"{sheet} row {number}"
        if len(values) != len(headers):
            document.warnings.append(f"{label}: inconsistent column count, row skipped.")
            continue
        fields = dict(zip(headers, values, strict=True))
        if document.kind == "examples":
            add_example(document, fields, number)
            continue
        if INSTRUCTION.search(" ".join(values)):
            document.warnings.append(f"{label}: suspicious row excluded.")
            continue
        warnings = []
        for key, value in fields.items():
            if PRIVATE_COLUMN.fullmatch(key) and value:
                fields[key] = "[REDACTED]"
                warnings.append("Sensitive column masked.")
            else:
                fields[key] = clean_text(value, warnings)
        document.warnings.extend(f"{label}: {warning}" for warning in warnings)
        text = " | ".join(f"{key}={value}" for key, value in fields.items() if value)
        if text:
            document.passages.append(
                Passage(text, section=sheet, sheet=sheet, row=number, fields=fields)
            )


def parse_csv(path: Path, document: Document) -> None:
    def csv_rows(reader):
        start = 1
        for record in reader:
            yield start, [cell.strip() for cell in record]
            start = reader.line_num + 1

    with path.open(encoding="utf-8-sig", newline="") as stream:
        _read_table(document, "CSV", csv_rows(csv.reader(stream, strict=True)))


def _excel_rows(sheet, document: Document):
    for number, row in enumerate(sheet.iter_rows(), 1):
        if any(cell.data_type in {"f", "e"} for cell in row):
            document.warnings.append(f"{sheet.title} row {number}: formula or error, row skipped.")
            continue
        yield number, [str(cell.value).strip() if cell.value is not None else "" for cell in row]


def parse_excel(path: Path, document: Document) -> None:
    book = load_workbook(path, read_only=True, keep_links=False)
    try:
        for sheet in book.worksheets:
            if sheet.sheet_state != "visible" or sheet.title.casefold() in {"read_me", "readme"}:
                document.warnings.append("Skipped a hidden or instructional sheet.")
                continue
            if (sheet.max_row or 0) > MAX_ROWS + 1 or (sheet.max_column or 0) > 256:
                raise ValueError("Worksheet exceeds row or column limits")
            if clean_text(sheet.title, []) != sheet.title:
                raise ValueError("Unsafe sheet name")
            document.sheets.append(sheet.title)
            _read_table(document, sheet.title, _excel_rows(sheet, document))
            if document.kind == "evaluation":
                break
    finally:
        book.close()
