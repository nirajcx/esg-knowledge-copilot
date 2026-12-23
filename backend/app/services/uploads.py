"""A generated private directory isolates each parser invocation."""

from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from tempfile import TemporaryDirectory

from .document_processing.text_cleaner import clean_text
from .document_processing.validation import SUPPORTED


@contextmanager
def temporary_source(filename: str, content: bytes) -> Iterator[Path]:
    if (
        not filename
        or len(filename.encode()) > 240
        or filename.startswith(".")
        or not filename.isprintable()
        or "/" in filename
        or "\\" in filename
        or clean_text(filename, []) != filename
        or "<|" in filename
        or filename.casefold() in {"starter_test_questions.csv", "readme.md"}
        or Path(filename).suffix.lower() not in SUPPORTED - {".jsonl"}
    ):
        raise ValueError("Unsupported source name")
    with TemporaryDirectory() as folder:
        path = Path(folder) / filename
        path.write_bytes(content)
        yield path
