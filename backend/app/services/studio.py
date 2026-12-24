"""Local review and handoff. This module never loads a model or sends data."""

import csv
import io
import json
import math
import re
from datetime import UTC, datetime
from uuid import uuid4

from fastapi import HTTPException
from sqlalchemy import select

from backend.app.db.models import Dataset, Passage, SourceFile
from backend.app.services.dataset_split import (
    BEHAVIOR_TYPES,
    EXAMPLE_TYPES,
    canonical_digest,
    example_type,
    validate_behavior_answer,
)
from backend.app.services.document_processing.examples import add_example, question_key
from backend.app.services.document_processing.models import Document
from ml.data_preparation.passages import unsafe
from ml.data_preparation.sft import MODEL, REVISION, SYSTEM
from ml.inference.assets import ROOT, file_digest

NOTEBOOK = ROOT / "ml/notebooks/04_tenant_adapter.ipynb"
CAPACITY = 100
PRESETS = {"conservative": (1, 0.00002), "standard": (2, 0.00005)}


def digest(data):
    return canonical_digest(data)


def event(user, action):
    return dict(actor=str(user.id), action=action, time=datetime.now(UTC).isoformat())


def locked_keys(studio):
    return reserved_keys() | {
        question_key(item if isinstance(item, str) else item["question"])
        for item in studio.reserved
    }


def reserved_keys():
    from ml.evaluation.paired import cases

    try:
        return {question_key(r["question"]) for r in cases()}
    except (OSError, ValueError, KeyError, TypeError) as exc:
        raise HTTPException(
            409, "Restore the original 50-case reservation before preparing examples."
        ) from exc


def _safe_text(value: str, limit: int, *, required: bool = True) -> bool:
    if not required and not value:
        return True
    normalized = question_key(value)
    return bool(
        normalized
        and len(value) <= limit
        and not unsafe(value)
        and "<|" not in value
        and "\x00" not in value
        and "|>" not in value
        and not re.search(r"\[(?:REDACTED|PHONE|SECRET|NAME|EMAIL|S\d+)\]", value, re.I)
    )


def validate(row, reserved):
    kind = example_type(row)
    if kind not in EXAMPLE_TYPES:
        raise HTTPException(422, "Unknown example type.")
    quote = str(row.get("quote") or "")
    for key, limit, required in (
        ("question", 800, True),
        ("quote", 1200, kind == "positive"),
        ("answer", 1200, True),
    ):
        value = quote if key == "quote" else str(row.get(key) or "")
        if not _safe_text(value, limit, required=required):
            raise HTTPException(422, "Unsafe, empty or oversized example.")
        if value:
            normalized = question_key(value)
            if any(f" {held} " in f" {normalized} " for held in reserved if held):
                raise HTTPException(422, "Example overlaps a reserved question.")
    error = validate_behavior_answer(kind, str(row.get("answer") or ""), quote)
    if error is not None:
        raise HTTPException(422, error)


def source(db, studio, key):
    item = db.scalar(
        select(SourceFile).where(
            SourceFile.id == key,
            SourceFile.dataset_id == studio.dataset_id,
            SourceFile.tenant_id == studio.tenant_id,
            SourceFile.status == "ready",
        )
    )
    if item is None:
        raise HTTPException(404, "Ready source not found")
    return item


def candidate(file, p, question, answer, quote, *, kind="positive"):
    return dict(
        id=str(uuid4()),
        file_id=str(file.id) if file is not None else None,
        filename=file.filename if file is not None else None,
        version=file.version if file is not None else None,
        sha256=file.sha256 if file is not None else None,
        passage_id=str(p.id) if p is not None else None,
        page=p.page if p is not None else None,
        sheet=p.sheet if p is not None else None,
        row=p.row if p is not None else None,
        question=question,
        answer=answer,
        quote=quote,
        example_type=kind,
        status="pending",
    )


def _match_passage(db, file, pair_quote, page, sheet, row, entry_num):
    sheet_name = "CSV" if file.filename.lower().endswith(".csv") else sheet
    matches = (
        select(Passage)
        .where(
            Passage.file_id == file.id,
            Passage.page == page,
            Passage.row == row,
            Passage.sheet == sheet_name,
        )
        .order_by(Passage.id)
    )
    passage = next((p for p in db.scalars(matches) if pair_quote in p.text), None)
    if passage is None:
        raise HTTPException(422, f"No matching source quote for entry {entry_num}.")
    return passage


def _parse_int(value):
    if value in (None, ""):
        return None
    if isinstance(value, bool) or not str(value).isdigit() or int(str(value)) < 1:
        raise ValueError("Invalid location")
    return int(str(value))


def import_pairs(file, filename, content, db):
    doc = Document(
        str(file.tenant_id),
        file.filename,
        file.sha256,
        db.get(Dataset, file.dataset_id).access_group,
    )
    behavior_rows = []
    try:
        stream = io.StringIO(content.decode("utf-8-sig"))
        if filename.lower().endswith(".jsonl"):
            raw_rows = [json.loads(line) for line in stream if line.strip()]
        elif filename.lower().endswith(".csv"):
            raw_rows = list(csv.DictReader(stream, strict=True))
        else:
            raise ValueError
        for i, r in enumerate(raw_rows, 1):
            if (
                i > CAPACITY
                or not isinstance(r, dict)
                or r.get("split", "") not in ("", "train")
                or r.get("expected_answer") is not None
            ):
                raise ValueError
            kind = str(r.get("example_type") or "positive").strip()
            if kind not in EXAMPLE_TYPES:
                raise ValueError
            if kind == "positive":
                if r.get("source_file") != file.filename:
                    raise ValueError
                add_example(doc, r, i)
            else:
                question = str(r.get("question") or "").strip()
                answer = str(r.get("answer") or "").strip()
                quote = str(r.get("quote") or "").strip()
                src = str(r.get("source_file") or "").strip()
                if not question or not answer or (src and src != file.filename):
                    raise ValueError
                if quote:
                    page = _parse_int(r.get("page"))
                    row_num = _parse_int(r.get("row"))
                    sheet = str(r.get("sheet")).strip() if r.get("sheet") else None
                    if (page is None) == (row_num is None) or (page and sheet):
                        raise ValueError
                else:
                    page = row_num = sheet = None
                behavior_rows.append((i, kind, question, answer, quote, page, sheet, row_num))
        if doc.warnings or (not doc.examples and not behavior_rows):
            raise ValueError
    except (ValueError, TypeError, csv.Error, RecursionError) as exc:
        raise HTTPException(
            422, "Check file format, source name, split and required fields."
        ) from exc
    for pair in doc.examples:
        passage = _match_passage(
            db, file, pair.quote, pair.page, pair.sheet, pair.row, pair.input_row
        )
        yield candidate(file, passage, pair.question, pair.answer, pair.quote, kind="positive")
    for entry_num, kind, question, answer, quote, page, sheet, row_num in behavior_rows:
        if quote:
            passage = _match_passage(db, file, quote, page, sheet, row_num, entry_num)
            yield candidate(file, passage, question, answer, quote, kind=kind)
        else:
            yield candidate(None, None, question, answer, "", kind=kind)


def generate(db, file, existing):
    query = (
        select(Passage)
        .where(Passage.file_id == file.id)
        .order_by(Passage.page, Passage.sheet, Passage.row, Passage.id)
    )
    seen = {r["passage_id"] for r in existing}
    for p in db.scalars(query.limit(200)):
        if str(p.id) in seen:
            continue
        quote = p.text[:1000].strip()
        sentence = next(
            (s.strip() for s in re.split(r"(?<=[.!?])\s+|\n", quote) if len(s.strip()) >= 12), quote
        )
        label = p.section or (f"{p.sheet} row {p.row}" if p.row else f"page {p.page}")
        question = f"What does {file.filename} say about {label}?"
        yield candidate(file, p, question, sentence, quote)


def verify(db, studio, rows):
    reserved = locked_keys(studio)
    for row in rows:
        validate(row, reserved)
        kind = example_type(row)
        if kind in BEHAVIOR_TYPES and not row.get("file_id"):
            continue
        file = source(db, studio, row["file_id"])
        p = db.scalar(
            select(Passage).where(Passage.id == row["passage_id"], Passage.file_id == file.id)
        )
        if (
            not p
            or row["quote"] not in p.text
            or file.sha256 != row["sha256"]
            or (p.page, p.sheet, p.row) != (row["page"], row["sheet"], row["row"])
        ):
            raise HTTPException(409, "Source changed. Review the evidence again.")


def snapshot(rows, preset, provider, *, split_summary=None, parent_adapter=None):
    epochs, lr = PRESETS[preset]
    settings = dict(
        base=MODEL,
        revision=REVISION,
        provider=provider,
        preset=preset,
        epochs=epochs,
        learning_rate=lr,
        rank=8,
        max_length=1024,
        examples=len(rows),
        steps=len(rows) * epochs,
        notebook_sha256=file_digest(NOTEBOOK),
    )
    if split_summary is not None:
        # Only aggregates and digests may cross the notebook boundary.
        settings["split"] = {
            k: v
            for k, v in split_summary.items()
            if k not in {"source_lineage", "warnings", "rejected_examples", "assignments"}
        }
    if parent_adapter is not None:
        settings["parent_adapter"] = parent_adapter
    # Keep user identities, feedback IDs and administrative review details in the local database.
    examples = [
        {
            k: v
            for k, v in row.items()
            if k not in ("review", "provenance", "id", "file_id", "passage_id")
        }
        for row in rows
    ]
    return dict(settings=settings, system=SYSTEM, examples=examples)


def adapter_shapes():
    """Expected PEFT names for the pinned 28-layer, rank-8 Qwen q/v projections."""
    for layer in range(28):
        for projection, width in (("q", 1536), ("v", 256)):
            prefix = f"base_model.model.model.layers.{layer}.self_attn.{projection}_proj.lora_"
            yield prefix + "A.weight", [8, 1536]
            yield prefix + "B.weight", [width, 8]


def check_adapter(weights):
    """Check the safetensors envelope without importing torch or deserializing weights."""
    length = int.from_bytes(weights[:8], "little")
    if not 0 < length < min(len(weights) - 8, 1024 * 1024):
        raise ValueError
    header = json.loads(weights[8 : 8 + length])
    if not isinstance(header, dict):
        raise ValueError
    header.pop("__metadata__", None)
    shapes = dict(adapter_shapes())
    if header.keys() != shapes.keys():
        raise ValueError
    spans = []
    for key, shape in shapes.items():
        tensor = header[key]
        if (
            not isinstance(tensor, dict)
            or tensor.get("shape") != shape
            or tensor.get("dtype") != "F32"
        ):
            raise ValueError
        offsets = tensor.get("data_offsets")
        if (
            not isinstance(offsets, list)
            or len(offsets) != 2
            or any(type(n) is not int for n in offsets)
        ):
            raise ValueError
        start, end = offsets
        if end - start != math.prod(shape) * 4:
            raise ValueError
        spans.append((start, end))
    cursor = 0
    for start, end in sorted(spans):
        if start != cursor:
            raise ValueError
        cursor = end
    if cursor != len(weights) - 8 - length:
        raise ValueError
