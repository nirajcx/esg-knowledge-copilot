"""Local ingestion boundary. Tenant and access group come from the trusted caller."""

import json
import re
from dataclasses import asdict
from hashlib import sha256
from pathlib import Path
from tempfile import NamedTemporaryFile

from .examples import parse_jsonl
from .models import AccessGroup, Document
from .table_parser import parse_csv, parse_excel
from .text_cleaner import clean_text
from .text_parser import parse_text
from .validation import validate_file

PARSERS = {".csv": parse_csv, ".xlsx": parse_excel, ".jsonl": parse_jsonl}


def _validate_scope(tenant_id: str, access_group: AccessGroup) -> None:
    if not re.fullmatch(r"[a-zA-Z0-9_-]{1,64}", tenant_id) or access_group not in (
        "staff",
        "finance",
    ):
        raise ValueError("Invalid tenant or access group")


def process_file(path: Path, *, tenant_id: str, access_group: AccessGroup) -> Document:
    _validate_scope(tenant_id, access_group)
    checksum = validate_file(path)
    if clean_text(path.name, []) != path.name or "\\" in path.name or not path.name.isprintable():
        raise ValueError("Unsafe source filename")
    doc = Document(tenant_id, path.name, checksum, access_group)
    if path.name.casefold() == "finance_carbon_budget_memo.docx":
        doc.access_group = "finance"
    if path.name.casefold() == "starter_test_questions.csv":
        doc.kind = "evaluation"
    else:
        parser = PARSERS.get(path.suffix.lower(), parse_text)
        parser(path, doc)
    if doc.kind == "source" and not doc.passages:
        doc.warnings.append("No searchable content.")
    return doc


def storage_key(doc: Document) -> str:
    if not re.fullmatch(r"[a-f0-9]{64}", doc.sha256):
        raise ValueError("Invalid file digest")
    if doc.kind == "examples":
        # A changed holdout may exclude more rows even if the upload itself is unchanged.
        rows = [(example.input_row, example.source_sha256) for example in doc.examples]
        return sha256(f"{doc.sha256}:{rows}".encode()).hexdigest()
    return doc.sha256


def save_document(doc: Document, root: Path) -> bool:
    """Return False when this tenant and group already have identical content."""
    _validate_scope(doc.tenant_id, doc.access_group)
    if doc.kind not in {"source", "examples"}:
        raise ValueError("Reserved files cannot enter the document store")
    if any(pair.source_sha256 is None for pair in doc.examples):
        raise ValueError("Verify examples before saving")
    folder = root / doc.tenant_id / doc.access_group / doc.kind
    folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    target = folder / f"{storage_key(doc)}.json"
    if target.is_file():
        return False
    # Publish only a complete file, even if two imports finish together.
    with NamedTemporaryFile(dir=folder, mode="w", encoding="utf-8", delete_on_close=False) as temp:
        json.dump(asdict(doc), temp, ensure_ascii=False, indent=2)
        temp.close()
        try:
            target.hardlink_to(temp.name)
        except FileExistsError:
            return False
    return True


def dataset_version(documents: list[Document], reserved: dict[str, str]) -> str:
    """Stable snapshot identity regardless of input order or duplicate copies."""
    identities = sorted({(d.tenant_id, d.access_group, d.kind, d.sha256) for d in documents})
    return sha256(json.dumps([identities, reserved], sort_keys=True).encode()).hexdigest()
