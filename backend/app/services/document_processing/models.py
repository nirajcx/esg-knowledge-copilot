"""Document metadata applies to every passage and review example in the same file."""

from dataclasses import dataclass, field
from typing import Literal

AccessGroup = Literal["staff", "finance"]


@dataclass
class Passage:
    text: str
    section: str | None = None
    page: int | None = None
    sheet: str | None = None
    row: int | None = None
    fields: dict[str, str] | None = None


@dataclass
class ReviewExample:
    question: str
    answer: str
    quote: str
    source_file: str
    input_row: int
    page: int | None = None
    sheet: str | None = None
    row: int | None = None
    status: str = "pending_review"
    source_sha256: str | None = None


@dataclass
class Document:
    tenant_id: str
    source_file: str
    sha256: str
    access_group: AccessGroup
    kind: Literal["source", "examples", "evaluation", "metadata"] = "source"
    page_count: int = 0
    sheets: list[str] = field(default_factory=list)
    passages: list[Passage] = field(default_factory=list)
    examples: list[ReviewExample] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
