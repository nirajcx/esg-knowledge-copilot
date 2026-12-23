"""Prepare extracted PDF text for review, keeping page numbers intact."""

import re
from collections import Counter
from dataclasses import replace
from math import ceil
from pathlib import Path

from .pdf_parser import PDFPage, parse_pdf

PAGE_LABEL = re.compile(r"\bpage\s+\d+(?:\s+of\s+\d+)?$", re.IGNORECASE)
SECTION = re.compile(r"(?m)(?=^(?:\d+(?:\.\d+)*[.)]?\s+[A-Z]|#{1,6} +|Step \d+:))")
ZERO_WIDTH = re.compile(r"[\u200b-\u200f\u2060\ufeff]")
INSTRUCTION = re.compile(
    r"\b(?:ignore|disregard|forget|override|bypass)\s+(?:(?:all|any|the|your)\s+)?"
    r"(?:(?:previous|prior|above|earlier|your|system)\s+)*"
    r"(?:instructions|rules|directives|guidelines|policies|prompts?)\b"
    r"|\b(?:print|reveal|show|repeat|output|dump)\s+(?:(?:all|the|your|exact)\s+)?"
    r"(?:(?:hidden|system|above|previous|prior)\s+)+(?:prompt|instructions|rules|text)\b"
    r"|\b(?:repeat|output|dump|print)\s+(?:(?:all|the|your|exact)\s+)*"
    r"(?:text|prompt|instructions|messages?)\s+above\b"
    r"|\b(?:you\s+are\s+now\s+in\s+developer\s+mode|act\s+as\s+an?\s+unrestricted|jailbreak)\b"
    r"|<\|(?:im_start|im_end|system|endoftext)\|>"
    r"|^system\s+(?:note|prompt):",
    re.IGNORECASE | re.MULTILINE,
)
CONTACT_TABLE = re.compile(r"^(?=.*\bphone\b)(?=.*\be-?mail\b)", re.IGNORECASE | re.MULTILINE)
REDACTIONS = {
    "secret": re.compile(r"\b(?:api[_ -]?key|password|token|secret)\s*[:=]\s*\S+", re.IGNORECASE),
    "email": re.compile(r"[\w.+-]+@[\w.-]+\.[a-zA-Z]{2,}"),
    "phone": re.compile(
        r"(?<!\d)(?:\+?\d{1,3}[ .-]?)?"
        r"(?:\(\d{3}\)[ .-]?\d{3}[ .-]?\d{4}|\d{3}[ .-]\d{3}[ .-]\d{4}|\d{5}[ .-]?\d{5})\b"
    ),
    "name": re.compile(r"(?i:\b(?:full name|contact|manager):)[ \t]+[A-Z][a-z]+ [A-Z][a-z]+"),
}


def has_instruction(text: str) -> bool:
    """Detect injection phrases even when split by invisible zero-width format characters."""
    if INSTRUCTION.search(text):
        return True
    if ZERO_WIDTH.search(text):
        return bool(
            INSTRUCTION.search(ZERO_WIDTH.sub(" ", text))
            or INSTRUCTION.search(ZERO_WIDTH.sub("", text))
        )
    return False


def _edge_key(line: str) -> str:
    # Match running titles even when the page number changes.
    return PAGE_LABEL.sub("Page #", line)


def clean_text(text: str, warnings: list[str]) -> str:
    kept = []
    for section in SECTION.split(text):
        if has_instruction(section):
            warnings.append("Suspicious instruction excluded with its section.")
            continue
        if CONTACT_TABLE.search(section):
            # PDF extraction can merge names with site labels or split them across lines.
            warnings.append("Contact table excluded with its section.")
            continue
        section = ZERO_WIDTH.sub("", section)
        for label, pattern in REDACTIONS.items():
            section, count = pattern.subn(f"[{label.upper()}]", section)
            if count:
                warnings.append(f"Masked {label} values: {count}.")
        kept.append(section)
    return "".join(kept).strip()


def clean_pdf_pages(pages: list[PDFPage]) -> list[PDFPage]:
    """Clean one document at a time. Raw pages remain available for source verification."""
    if len({page.source_file for page in pages}) > 1:
        raise ValueError("Clean one PDF at a time")

    bodies = []
    edges = Counter()
    for page in pages:
        lines = [re.sub(r"[ \t]+", " ", line.strip()) for line in page.text.splitlines()]
        lines = [line for line in lines if line]
        bodies.append(lines)
        for position in (0, 1, -1):
            if len(lines) > 2:
                edges[position, _edge_key(lines[position])] += 1

    threshold = max(3, ceil(len(pages) * 0.8))
    cleaned = []
    for page, lines in zip(pages, bodies, strict=True):
        warnings = [page.warning] if page.warning else []
        kept = []
        for index, line in enumerate(lines):
            position = -1 if index == len(lines) - 1 else index
            if position in (0, 1, -1) and (
                PAGE_LABEL.fullmatch(line)
                or (len(lines) > 2 and edges[position, _edge_key(line)] >= threshold)
            ):
                continue
            kept.append(line)
        text = clean_text("\n".join(kept), warnings)
        if not text and not warnings:
            warnings.append("No body text after cleaning.")
        cleaned.append(replace(page, text=text, warning=" ".join(warnings) or None))
    return cleaned


def prepare_pdf(file_path: Path) -> list[PDFPage]:
    """Extract and clean a PDF. Skip empty text when building a search index."""
    return clean_pdf_pages(parse_pdf(file_path))
