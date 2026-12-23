"""Administrator-only training preparation, offline handoff and result registry."""

import hashlib
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, HTTPException, Request, UploadFile
from pydantic import BaseModel, ConfigDict, Field, ValidationError
from sqlalchemy import select, text

from backend.app.api.auth import DB, Admin, audit
from backend.app.db.access import visible_datasets
from backend.app.db.models import Dataset, Studio, TrainingRun
from backend.app.services import studio as service
from backend.app.services.document_processing.examples import question_key

router = APIRouter(prefix="/api/studio/{dataset_id}", tags=["training studio"])


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class Reservation(Input):
    questions: list[str] = Field(min_length=1, max_length=20)


class Review(Input):
    revision: int
    action: Literal["approve", "reject", "edit", "remove"]
    question: str | None = Field(None, max_length=800)
    answer: str | None = Field(None, max_length=1200)


class Plan(Input):
    revision: int
    provider: Literal["colab", "kaggle"]
    preset: Literal["conservative", "standard"]
    rights_confirmed: Literal[True]


class Report(Input):
    run_id: UUID
    digest: str
    provider: Literal["colab", "kaggle"]
    adapter_sha256: str = Field(pattern="^[a-f0-9]{64}$")
    losses: list[float] = Field(min_length=1, max_length=200)
    gpu: Literal["T4", "L4"]
    seconds: float = Field(gt=0, allow_inf_nan=False)


def workspace(db, user, key, *, optional=False):
    dataset = db.scalar(visible_datasets(user).where(Dataset.id == key))
    if not dataset:
        raise HTTPException(404, "Dataset not found")
    if not optional:
        db.execute(
            text("SELECT pg_advisory_xact_lock(hashtextextended(:key, 1))"), {"key": str(key)}
        )
    studio = db.get(Studio, key)
    if not optional and not studio:
        raise HTTPException(409, "Reserve test questions first")
    return studio


def runs(key):
    return (
        select(TrainingRun)
        .where(TrainingRun.dataset_id == key)
        .order_by(TrainingRun.version.desc())
    )


def summary(run):
    return {
        field: getattr(run, field)
        for field in (
            "id",
            "version",
            "settings",
            "digest",
            "owner_id",
            "status",
            "events",
            "created_at",
            "report",
        )
    }


@router.get("")
def overview(dataset_id: UUID, db: DB, user: Admin):
    studio = workspace(db, user, dataset_id, optional=True)
    return dict(
        revision=studio.revision if studio else 0,
        reserved=len(studio.reserved) if studio else 0,
        examples=studio.examples if studio else [],
        runs=[summary(run) for run in db.scalars(runs(dataset_id))],
    )


@router.post("/reserve")
def reserve(dataset_id: UUID, body: Reservation, request: Request, db: DB, user: Admin):
    db.execute(
        text("SELECT pg_advisory_xact_lock(hashtextextended(:key, 1))"), {"key": str(dataset_id)}
    )
    if workspace(db, user, dataset_id, optional=True):
        raise HTTPException(409, "Test set already locked")
    keys = {question_key(q) for q in body.questions}
    if (
        "" in keys
        or len(keys) != len(body.questions)
        or any(
            len(q) > 300 or service.unsafe(q) or "<|" in q or "\x00" in q for q in body.questions
        )
    ):
        raise HTTPException(422, "Use distinct, non-sensitive test questions up to 300 characters.")
    service.reserved_keys()
    db.add(
        Studio(
            tenant_id=user.tenant_id, owner_id=user.id, dataset_id=dataset_id, reserved=sorted(keys)
        )
    )
    audit(db, request, user, "studio.reserve", dataset_id)
    return {"reserved": len(keys)}


def append(studio, items, *, generated=False):
    reserved = service.reserved_keys() | set(studio.reserved)
    seen = {question_key(row["question"]) for row in studio.examples}
    added = []
    for row in items:
        try:
            service.validate(row, reserved)
            key = question_key(row["question"])
            if key in seen:
                raise HTTPException(422, "Duplicate question. Edit the existing example.")
        except HTTPException:
            if generated:
                continue
            raise
        seen.add(key)
        added.append(row)
        if generated and (len(added) == 10 or len(seen) >= service.CAPACITY):
            break
    if not added or len(seen) > service.CAPACITY:
        raise HTTPException(409, "No new eligible examples or 100-example capacity reached.")
    studio.examples = studio.examples + added
    studio.revision += 1
    return {"added": len(added)}


@router.post("/generate/{file_id}")
def generate(dataset_id: UUID, file_id: UUID, request: Request, db: DB, user: Admin):
    studio = workspace(db, user, dataset_id)
    file = service.source(db, studio, file_id)
    audit(db, request, user, "studio.generate", file_id)
    return append(studio, service.generate(db, file, studio.examples), generated=True)


@router.post("/pairs/{file_id}/files")
def pairs(dataset_id: UUID, file_id: UUID, file: UploadFile, request: Request, db: DB, user: Admin):
    studio = workspace(db, user, dataset_id)
    source = service.source(db, studio, file_id)
    data = file.file.read(1024 * 1024 + 1)
    if len(data) > 1024 * 1024:
        raise HTTPException(413, "Pair file exceeds 1 MiB")
    audit(db, request, user, "studio.import", file_id)
    return append(studio, service.import_pairs(source, file.filename or "", data, db))


def current(studio, revision):
    if studio.revision != revision:
        raise HTTPException(409, "Review changed. Refresh before proceeding.")


@router.post("/review/{item}")
def review(dataset_id: UUID, item: UUID, body: Review, request: Request, db: DB, user: Admin):
    studio = workspace(db, user, dataset_id)
    current(studio, body.revision)
    row = next((r.copy() for r in studio.examples if r["id"] == str(item)), None)
    if not row:
        raise HTTPException(404, "Example not found")
    if body.action == "edit":
        if not body.question or not body.answer:
            raise HTTPException(422, "Provide both question and answer")
        row.update(question=body.question, answer=body.answer, status="pending")
        if any(
            r["id"] != str(item) and question_key(r["question"]) == question_key(body.question)
            for r in studio.examples
        ):
            raise HTTPException(422, "Duplicate question")
    elif body.action == "approve":
        row["status"] = "approved"
    else:
        row["status"] = "rejected"
    if body.action in ("edit", "approve"):
        service.verify(db, studio, [row])
    row["review"] = service.event(user, body.action)
    studio.examples = [
        row if r["id"] == str(item) else r
        for r in studio.examples
        if body.action != "remove" or r["id"] != str(item)
    ]
    studio.revision += 1
    audit(db, request, user, "studio." + body.action, item)
    return {"revision": studio.revision}


@router.post("/queue")
def queue(dataset_id: UUID, body: Plan, request: Request, db: DB, user: Admin):
    studio = workspace(db, user, dataset_id)
    current(studio, body.revision)
    rows = [r for r in studio.examples if r["status"] == "approved"]
    if not rows:
        raise HTTPException(409, "Approve at least one example.")
    service.verify(db, studio, rows)
    prior = db.scalars(runs(dataset_id)).all()
    if any(r.status in ("queued", "exported") for r in prior):
        raise HTTPException(409, "One open handoff per dataset. Cancel or register it first.")
    snapshot = service.snapshot(rows, body.preset, body.provider)
    run = TrainingRun(
        tenant_id=user.tenant_id,
        dataset_id=dataset_id,
        owner_id=user.id,
        version=1 + len(prior),
        status="queued",
        snapshot={"pack": snapshot, "lineage": rows},
        digest=service.digest(snapshot),
        settings=snapshot["settings"],
        events=[service.event(user, "rights confirmed and queued")],
    )
    db.add(run)
    db.flush()
    audit(db, request, user, "studio.queue", run.id)
    return summary(run)


def lookup(db, user, key, run_id):
    studio = workspace(db, user, key)
    run = db.scalar(runs(key).where(TrainingRun.id == run_id))
    if not run:
        raise HTTPException(404, "Run not found")
    return studio, run


def record(db, request, user, run, status):
    run.status = status
    run.events = [*run.events, service.event(user, status)]
    audit(db, request, user, "studio." + status, run.id)


@router.post("/runs/{run_id}/{action}")
def transition(
    dataset_id: UUID,
    run_id: UUID,
    action: Literal["export", "cancel", "retire"],
    request: Request,
    db: DB,
    user: Admin,
):
    studio, run = lookup(db, user, dataset_id, run_id)
    if action == "retire" and run.status == "candidate":
        record(db, request, user, run, "retired")
    elif action == "cancel" and run.status in ("queued", "exported"):
        record(db, request, user, run, "cancelled")
    elif action == "export" and run.status in ("queued", "exported"):
        service.verify(db, studio, run.snapshot["lineage"])
        if (
            service.digest(run.snapshot["pack"]) != run.digest
            or service.file_digest(service.NOTEBOOK) != run.settings["notebook_sha256"]
        ):
            raise HTTPException(409, "Snapshot or notebook changed. Cancel and queue again.")
        record(db, request, user, run, "exported")
        return dict(run_id=run.id, digest=run.digest, snapshot=run.snapshot["pack"])
    else:
        raise HTTPException(409, "Invalid run transition")
    return summary(run)


@router.post("/runs/{run_id}/result/files")
def register(
    dataset_id: UUID,
    run_id: UUID,
    report: UploadFile,
    adapter: UploadFile,
    request: Request,
    db: DB,
    user: Admin,
):
    _, run = lookup(db, user, dataset_id, run_id)
    if run.status != "exported":
        raise HTTPException(409, "Expected an exported run")
    try:
        raw = report.file.read(16385)
        if len(raw) > 16384:
            raise ValueError
        result = Report.model_validate_json(raw, strict=True)
        weights = adapter.file.read()
        service.check_adapter(weights)
    except (ValueError, ValidationError, RecursionError) as exc:
        raise HTTPException(422, "Invalid notebook report or adapter header") from exc
    if (
        result.run_id != run.id
        or result.digest != run.digest
        or result.provider != run.settings["provider"]
        or len(result.losses) > run.settings["steps"]
        or (len(result.losses) != run.settings["steps"] and len(result.losses) % 10 != 0)
        or (
            run.report
            and (
                len(result.losses) <= len(run.report["losses"])
                or result.losses[: len(run.report["losses"])] != run.report["losses"]
                or result.seconds < run.report["seconds"]
            )
        )
        or not all(0 <= loss < 1000 for loss in result.losses)
        or result.adapter_sha256 != hashlib.sha256(weights).hexdigest()
    ):
        raise HTTPException(422, "Result does not match the planned run and supplied adapter.")
    run.report = result.model_dump(mode="json")
    if len(result.losses) == run.settings["steps"]:
        record(db, request, user, run, "candidate")
    else:
        run.events = [
            *run.events,
            service.event(
                user, f"checkpoint · {len(result.losses)} updates · {result.adapter_sha256}"
            ),
        ]
        audit(db, request, user, "studio.checkpoint", run.id)
    return summary(run)


@router.get("/notebook")
def notebook(dataset_id: UUID, db: DB, user: Admin):
    from fastapi.responses import Response

    workspace(db, user, dataset_id, optional=True)
    return Response(service.NOTEBOOK.read_bytes(), media_type="application/json")
