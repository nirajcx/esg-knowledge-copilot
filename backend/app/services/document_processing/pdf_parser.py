from dataclasses import dataclass
from pathlib import Path

from pypdf import PdfReader


@dataclass
class PDFPage:
    source_file: str
    page_number: int
    text: str
    warning: str | None = None


def parse_pdf(file_path: Path) -> list[PDFPage]:
    """Extract raw, untrusted text while preserving the original page numbers."""
    pages = []

    with file_path.open("rb") as stream:
        reader = PdfReader(stream)
        if reader.is_encrypted or len(reader.pages) > 500:
            raise ValueError("Encrypted PDF or more than 500 pages")
        for number, page in enumerate(reader.pages, start=1):
            text = page.extract_text().strip()
            pages.append(
                PDFPage(
                    source_file=file_path.name,
                    page_number=number,
                    text=text,
                    warning=None if text else "No text found. Page may be blank or scanned.",
                )
            )

    return pages
