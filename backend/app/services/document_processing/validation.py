"""Validate local inputs before invoking a format-specific parser."""

from hashlib import file_digest
from pathlib import Path
from zipfile import BadZipFile, ZipFile

MAX_BYTES = 12 * 1024 * 1024
MAX_ROWS = 100_000
OFFICE = {".docx": "word/document.xml", ".xlsx": "xl/workbook.xml"}
SUPPORTED = {".pdf", ".csv", ".txt", ".md", ".markdown", ".jsonl", *OFFICE}


def _check_office(path: Path) -> None:
    try:
        with ZipFile(path) as archive:
            names = archive.namelist()
            if OFFICE[path.suffix.lower()] not in names or "[Content_Types].xml" not in names:
                raise ValueError("Office contents do not match file extension")
            if len(names) > 2000 or sum(f.file_size for f in archive.infolist()) > 64 * 1024**2:
                raise ValueError("Office archive exceeds expansion limits")
            if any(
                name.startswith("/") or ".." in Path(name).parts or name.lower().endswith(".bin")
                for name in names
            ):
                raise ValueError("Unsupported embedded object or unsafe archive path")
    except BadZipFile as error:
        raise ValueError("Invalid Office file") from error


def validate_file(path: Path) -> str:
    ext = path.suffix.lower()
    if ext not in SUPPORTED or path.is_symlink() or not path.is_file():
        raise ValueError("Expected a supported regular file")
    if not 0 < path.stat().st_size <= MAX_BYTES:
        raise ValueError("Empty file or file larger than 12 MiB")
    if ext in OFFICE:
        _check_office(path)
    elif ext == ".pdf":
        with path.open("rb") as stream:
            if stream.read(5) != b"%PDF-":
                raise ValueError("Invalid PDF signature")
    else:
        text = path.read_text(encoding="utf-8-sig")
        if "\0" in text or text.startswith(("%PDF-", "PK\x03\x04")):
            raise ValueError("Expected UTF-8 text")
    with path.open("rb") as stream:
        return file_digest(stream, "sha256").hexdigest()
