"""Convert page text to sections without losing source locations."""

import re
from pathlib import Path

from .docx_parser import read_docx
from .models import Document, Passage
from .pdf_parser import parse_pdf
from .text_cleaner import clean_pdf_pages, clean_text

HEADING = re.compile(r"^(?:#{1,6}\s+|(?:\d+\.)+\s+[A-Z]|Step \d+:|Revision history)")
FINANCE = re.compile(r"\bfinance(?: team)?[- ]only\b", re.IGNORECASE)


def _sections(document: Document, number: int, text: str) -> None:
    section = None
    lines = []
    for line in [*text.splitlines(), ""]:
        line = line.strip()
        if not line or HEADING.match(line):
            if lines:
                document.passages.append(Passage("\n".join(lines), section=section, page=number))
                lines = []
            if line:
                section = line.lstrip("# ").strip()
                line = section
        if line:
            lines.append(line)


def parse_text(path: Path, document: Document) -> None:
    if path.suffix.lower() == ".pdf":
        raw = parse_pdf(path)
        if any(FINANCE.search(page.text) for page in raw):
            document.access_group = "finance"
        document.page_count = len(raw)
        for page in clean_pdf_pages(raw):
            if page.warning:
                document.warnings.append(f"Page {page.page_number}: {page.warning}")
            _sections(document, page.page_number, page.text)
        return

    if path.suffix.lower() == ".docx":
        pages = read_docx(path)
    else:
        pages = path.read_text(encoding="utf-8-sig").split("\f")
    document.page_count = len(pages)
    for number, body in enumerate(pages, start=1):
        if FINANCE.search(body):
            document.access_group = "finance"
        warnings = []
        cleaned = clean_text(body, warnings)
        if not cleaned and not warnings:
            warnings.append("No text found.")
        document.warnings.extend(f"Page {number}: {warning}" for warning in warnings)
        _sections(document, number, cleaned)
