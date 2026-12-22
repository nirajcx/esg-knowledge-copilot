"""Run from the repository root with python -m scripts.prepare_data."""

import csv
import json
from pathlib import Path

from backend.app.services.document_processing.examples import question_key, verify_examples
from backend.app.services.document_processing.ingestion import (
    dataset_version,
    process_file,
    save_document,
    storage_key,
)
from backend.app.services.document_processing.table_parser import column_key
from backend.app.services.document_processing.validation import validate_file


def _evaluation_questions(path: Path) -> set[str]:
    with path.open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream, strict=True)
        columns = [name for name in reader.fieldnames or [] if column_key(name) == "question"]
        if len(columns) != 1:
            raise ValueError("Evaluation CSV needs exactly one question column")
        questions = {question_key(row.get(columns[0]) or "") for row in reader}
        if not questions or "" in questions:
            raise ValueError("Evaluation CSV contains missing questions")
        return questions


def prepare_data(raw: Path, output: Path) -> dict:
    """Import the local demo tenant. Keep the starter pack's instructions and test cases separate."""
    tenant = "northwind"
    documents = []
    reserved = {}
    questions = set()
    for path in sorted(raw.iterdir()):
        if path.name.startswith("."):
            continue
        if path.name.casefold() == "readme.md":
            reserved[path.name] = validate_file(path)
            continue
        doc = process_file(path, tenant_id=tenant, access_group="staff")
        if doc.kind == "evaluation":
            reserved[path.name] = doc.sha256
            if path.suffix.lower() == ".csv":
                questions.update(_evaluation_questions(path))
            continue
        documents.append(doc)

    verify_examples(documents, questions)
    files = []
    created = 0
    seen = set()
    for doc in documents:
        key = (doc.access_group, doc.kind, doc.sha256)
        if key in seen:
            continue
        seen.add(key)
        created += save_document(doc, output)
        files.append(
            {
                "file": doc.source_file,
                "sha256": doc.sha256,
                "storage_key": storage_key(doc),
                "group": doc.access_group,
                "kind": doc.kind,
                "pages": doc.page_count,
                "sheets": doc.sheets,
                "passages": len(doc.passages),
                "examples": len(doc.examples),
                "warnings": doc.warnings,
            }
        )
    version = dataset_version(documents, reserved)
    manifest = {
        "tenant_id": tenant,
        "version": version,
        "files": files,
        "reserved": reserved,
        "evaluation_questions": len(questions),
    }
    # This manifest contains restricted filenames. It is local administrator metadata.
    folder = output / tenant / "manifests"
    folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    report = folder / f"{version}.json"
    if not report.exists():
        report.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    return {**manifest, "created": created}


if __name__ == "__main__":
    result = prepare_data(Path("data/raw"), Path("data/processed"))
    print(f"Dataset {result['version'][:12]} | {result['created']} new documents")
    for file in result["files"]:
        print(
            file["file"],
            file["group"],
            file["passages"],
            "passages",
            len(file["warnings"]),
            "warnings",
        )
    print(result["evaluation_questions"], "held-out questions")
