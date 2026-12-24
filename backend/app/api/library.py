"""Authorized dataset, processing job and cleaned source views."""

from datetime import UTC, datetime
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, HTTPException, Query, Request, Response, UploadFile
from pydantic import BaseModel, ConfigDict
from sqlalchemy import func, select, text

from backend.app.api.auth import DB, Admin, User, audit
from backend.app.db.access import visible_datasets, visible_files
from backend.app.db.models import (
    ActiveRelease,
    Conversation,
    Dataset,
    Passage,
    SourceFile,
    Studio,
    TrainingRun,
    Turn,
)
from backend.app.services import studio as studio_service
from backend.app.services.document_processing.validation import MAX_BYTES, validate_file
from backend.app.services.uploads import temporary_source

router = APIRouter(prefix="/api", tags=["library"])


class DatasetInfo(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    name: str
    access_group: str


class Job(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    dataset_id: UUID
    version: int
    filename: str
    sha256: str
    status: str
    attempts: int
    pages: int
    passage_count: int
    warnings: list[str]
    error: str | None


class Excerpt(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    text: str
    page: int | None
    sheet: str | None
    row: int | None
    section: str | None


def found(record):
    if record is None:
        raise HTTPException(404, "Resource not found")
    return record


@router.get("/datasets")
def datasets(db: DB, user: User) -> list[DatasetInfo]:
    return db.scalars(visible_datasets(user).order_by(Dataset.name)).all()


@router.post("/datasets/{dataset_id}/files", status_code=202, responses={200: {"model": Job}})
def upload(
    dataset_id: UUID, file: UploadFile, request: Request, response: Response, db: DB, user: Admin
) -> Job:
    dataset = found(db.scalar(visible_datasets(user).where(Dataset.id == dataset_id)))
    filename = file.filename or ""
    content = file.file.read(MAX_BYTES + 1)
    if len(content) > MAX_BYTES:
        raise HTTPException(413, "File exceeds 12 MiB")
    if (
        filename.casefold() == "finance_carbon_budget_memo.docx"
        and dataset.access_group != "finance"
    ):
        raise HTTPException(422, "Restricted source requires Finance dataset")
    try:
        with temporary_source(filename, content) as path:
            digest = validate_file(path)
    except (ValueError, OSError):
        raise HTTPException(422, "Invalid or unsupported source file") from None

    # Serialize only the short version allocation transaction for this dataset.
    db.execute(
        text("SELECT pg_advisory_xact_lock(hashtextextended(:dataset, 0))"),
        {"dataset": str(dataset_id)},
    )
    files = visible_files(user).where(SourceFile.dataset_id == dataset_id)
    existing = db.scalar(files.where(SourceFile.sha256 == digest))
    if existing:
        response.status_code = 200
        return Job.model_validate(existing)
    latest = db.scalar(files.with_only_columns(func.max(SourceFile.version))) or 0
    source = SourceFile(
        tenant_id=user.tenant_id,
        dataset_id=dataset_id,
        uploaded_by=user.id,
        filename=filename,
        content=content,
        sha256=digest,
        version=latest + 1,
        request_id=request.state.request_id,
    )
    db.add(source)
    db.flush()
    audit(db, request, user, "upload", source.id)
    return Job.model_validate(source)


@router.get("/datasets/{dataset_id}/versions")
def versions(
    dataset_id: UUID,
    db: DB,
    user: User,
    before: Annotated[int | None, Query(ge=1)] = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 25,
) -> list[Job]:
    found(db.scalar(visible_datasets(user).where(Dataset.id == dataset_id)))
    query = visible_files(user).where(SourceFile.dataset_id == dataset_id)
    if before is not None:
        query = query.where(SourceFile.version < before)
    return db.scalars(query.order_by(SourceFile.version.desc()).limit(limit)).all()


@router.get("/datasets/{dataset_id}/versions/{version}")
def version_info(dataset_id: UUID, version: int, db: DB, user: User) -> Job:
    return found(
        db.scalar(
            visible_files(user).where(
                SourceFile.dataset_id == dataset_id, SourceFile.version == version
            )
        )
    )


@router.get("/jobs/{job_id}")
def job_info(job_id: UUID, db: DB, user: User) -> Job:
    return found(db.scalar(visible_files(user).where(SourceFile.id == job_id)))


@router.get("/files/{file_id}/view")
def view(
    file_id: UUID,
    request: Request,
    db: DB,
    user: User,
    page: Annotated[int | None, Query(ge=1)] = None,
    sheet: Annotated[str | None, Query(min_length=1, max_length=128)] = None,
    row: Annotated[int | None, Query(ge=1)] = None,
) -> list[Excerpt]:
    if page is not None and sheet is None and row is None:
        locator = Passage.page == page
    elif page is None and sheet and row:
        locator = (Passage.sheet == sheet) & (Passage.row == row)
    else:
        raise HTTPException(422, "Supply a page or a sheet and row")
    sources = visible_files(user).where(SourceFile.id == file_id, SourceFile.status == "ready")
    results = db.scalars(
        select(Passage).where(
            Passage.tenant_id == user.tenant_id,
            locator,
            Passage.file_id.in_(sources.with_only_columns(SourceFile.id)),
        )
    ).all()
    if not results:
        raise HTTPException(404, "Resource not found")
    audit(db, request, user, "source.view", file_id)
    return results


class DeletionResult(BaseModel):
    file_id: UUID
    status: str
    retired_runs: list[UUID]
    cancelled_runs: list[UUID]
    unlinked_release: bool
    rejected_drafts: int


@router.delete("/files/{file_id}")
def delete_file(
    file_id: UUID,
    request: Request,
    db: DB,
    user: Admin,
    reason: Annotated[str | None, Query(min_length=3, max_length=300)] = None,
) -> DeletionResult:
    """Soft-delete a source version, hide its passages immediately, and retire dependent models."""
    source = found(db.scalar(visible_files(user).where(SourceFile.id == file_id)))
    # Serialize with Studio queue/export/publish/rollback operations on the same dataset.
    db.execute(
        text("SELECT pg_advisory_xact_lock(hashtextextended(:key, 1))"),
        {"key": str(source.dataset_id)},
    )
    db.refresh(source, ["status"], with_for_update=True)
    if source.status == "deleted":
        raise HTTPException(409, "Source version is already deleted")
    source.status = "deleted"
    source.error = reason or "Deleted by administrator"
    file_key = str(source.id)

    retired_runs: list[UUID] = []
    cancelled_runs: list[UUID] = []
    affected_ids: set[UUID] = set()
    runs = db.scalars(select(TrainingRun).where(TrainingRun.dataset_id == source.dataset_id)).all()
    for run in runs:
        lineage = run.snapshot.get("lineage", []) if run.snapshot else []
        if not any(row.get("file_id") == file_key for row in lineage):
            continue
        affected_ids.add(run.id)
        if run.status in ("queued", "exported"):
            run.status = "cancelled"
            run.events = [
                *run.events,
                studio_service.event(
                    user, f"auto-cancelled · source {source.filename} v{source.version} deleted"
                ),
            ]
            cancelled_runs.append(run.id)
        elif run.status in ("candidate", "published"):
            run.status = "retired"
            run.events = [
                *run.events,
                studio_service.event(
                    user, f"auto-retired · source {source.filename} v{source.version} deleted"
                ),
            ]
            retired_runs.append(run.id)

    unlinked_release = False
    release = db.get(ActiveRelease, source.dataset_id)
    if release:
        now = datetime.now(UTC)
        if release.previous_run_id in affected_ids:
            release.previous_run_id = None
        if release.run_id in affected_ids:
            old_id = release.run_id
            old_version = release.release_meta["version"] if release.release_meta else None
            release.run_id = None
            release.previous_run_id = None
            release.release_meta = None
            release.updated_by = user.id
            release.reason = f"Auto-retired after deleting {source.filename} v{source.version}"
            release.updated_at = now
            release.history = [
                *release.history,
                {
                    "action": "auto_retire",
                    "from_run_id": str(old_id),
                    "to_run_id": None,
                    "version": old_version,
                    "actor": str(user.id),
                    "reason": source.error,
                    "override_reason": None,
                    "time": now.isoformat(),
                },
            ]
            unlinked_release = True

    rejected_drafts = 0
    studio = db.get(Studio, source.dataset_id)
    if studio:
        updated_examples = []
        for row in studio.examples:
            if row.get("file_id") == file_key and row.get("status") != "rejected":
                row = {
                    **row,
                    "status": "rejected",
                    "review": studio_service.event(user, "source deleted"),
                }
                rejected_drafts += 1
            updated_examples.append(row)
        if rejected_drafts:
            studio.examples = updated_examples
            studio.revision += 1

    if hasattr(request.app.state, "adapter_manager"):
        for run_id in (*retired_runs, *cancelled_runs):
            request.app.state.adapter_manager.evict(run_id=str(run_id))

    audit(db, request, user, "source.delete", source.id)
    return DeletionResult(
        file_id=source.id,
        status=source.status,
        retired_runs=retired_runs,
        cancelled_runs=cancelled_runs,
        unlinked_release=unlinked_release,
        rejected_drafts=rejected_drafts,
    )


class Overview(BaseModel):
    documents: int
    ready: int
    failed: int
    conversations: int
    replies: int
    cited: int
    not_found: int
    answered: int = 0
    partial: int = 0
    refused: int = 0
    needs_clarification: int = 0
    generator_calls: int = 0
    questions_today: int = 0
    helpful: int
    feedback_down: int = 0
    rated: int
    average_ms: int | None
    p95_ms: int | None = None
    published_models: int = 0
    estimated_cost_usd: float = 0.0
    shared: bool


@router.get("/overview")
def overview(request: Request, db: DB, user: User) -> Overview:
    counts = visible_files(user).with_only_columns(
        func.count(SourceFile.id),
        func.count(SourceFile.id).filter(SourceFile.status == "ready"),
        func.count(SourceFile.id).filter(SourceFile.status == "failed"),
    )
    total, ready, failed = db.execute(counts).one()
    conversations = select(func.count(Conversation.id)).where(
        Conversation.owner_id == user.id, Conversation.tenant_id == user.tenant_id
    )
    published_models = (
        db.scalar(
            select(func.count(ActiveRelease.dataset_id)).where(
                ActiveRelease.tenant_id == user.tenant_id,
                ActiveRelease.dataset_id.in_(visible_datasets(user).with_only_columns(Dataset.id)),
                ActiveRelease.run_id.is_not(None),
            )
        )
        or 0
    )
    # Count only personal organization-scope turns. PostgreSQL also filters revoked sources.
    activity = select(
        func.count(Turn.id).label("replies"),
        func.count(Turn.id)
        .filter(func.jsonb_array_length(Turn.response["sources"]) > 0)
        .label("cited"),
        func.count(Turn.id)
        .filter(Turn.response["status"].astext == "not_found")
        .label("not_found"),
        func.count(Turn.id).filter(Turn.response["status"].astext == "answered").label("answered"),
        func.count(Turn.id).filter(Turn.response["status"].astext == "partial").label("partial"),
        func.count(Turn.id).filter(Turn.response["status"].astext == "refused").label("refused"),
        func.count(Turn.id)
        .filter(Turn.response["status"].astext == "needs_clarification")
        .label("needs_clarification"),
        func.count(Turn.id)
        .filter(
            (Turn.response["mode"].astext == "model")
            | (Turn.response["used_generator"].astext == "true")
        )
        .label("generator_calls"),
        func.count(Turn.id)
        .filter(func.date_trunc("day", Turn.created_at) == func.date_trunc("day", func.now()))
        .label("questions_today"),
        func.count(Turn.id).filter(Turn.rating == "up").label("helpful"),
        func.count(Turn.id).filter(Turn.rating == "down").label("feedback_down"),
        func.count(Turn.rating).label("rated"),
        func.round(func.avg(Turn.latency_ms)).label("average_ms"),
        func.round(func.percentile_cont(0.95).within_group(Turn.latency_ms)).label("p95_ms"),
    ).where(Turn.tenant_id == user.tenant_id, Turn.owner_id == user.id, Turn.scope == "tenant")
    stats = dict(db.execute(activity).mappings().one())
    # Illustrative planning estimate from SCALING.md midpoint ($0.41 / 1,000 requests), not billed.
    est_cost = round((stats["replies"] or 0) * 0.00041, 4)
    return Overview(
        **stats,
        documents=total,
        ready=ready,
        failed=failed,
        conversations=db.scalar(conversations),
        published_models=published_models,
        estimated_cost_usd=est_cost,
        shared=request.app.state.settings.enable_shared,
    )
