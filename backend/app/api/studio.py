"""Administrator-only training preparation, offline handoff, evaluation gates and releases."""

import hashlib
from collections import Counter
from datetime import UTC, datetime
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, BackgroundTasks, HTTPException, Request, UploadFile
from pydantic import BaseModel, ConfigDict, Field, ValidationError
from sqlalchemy import select, text

from backend.app.api.auth import DB, Admin, User, audit
from backend.app.db.access import visible_datasets
from backend.app.db.models import ActiveRelease, CandidateEvaluation, Dataset, Studio, TrainingRun
from backend.app.services import adapter_store
from backend.app.services import auto_eval as auto_eval_service
from backend.app.services import dataset_split as split_service
from backend.app.services import releases as release_service
from backend.app.services import studio as service
from backend.app.services import training_pipeline as pipeline_service
from backend.app.services.document_processing.examples import question_key
from backend.app.services.eval_cases import ReservedCase
from backend.app.services.eval_runner import lease_active, run_comparison

router = APIRouter(prefix="/api/studio/{dataset_id}", tags=["training studio"])
releases_router = APIRouter(prefix="/api", tags=["releases"])


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class Reservation(Input):
    questions: list[str | ReservedCase] = Field(min_length=1, max_length=20)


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
    split: split_service.SplitConfig | None = None
    parent_adapter: Literal["fresh_base", "shared_sft", "shared_cpt"] = "fresh_base"


class ExampleCreate(Input):
    example_type: Literal["positive", "negative", "missing_info", "clarification"]
    question: str = Field(min_length=1, max_length=800)
    answer: str = Field(min_length=1, max_length=1200)
    file_id: UUID | None = None
    passage_id: UUID | None = None
    quote: str = Field(default="", max_length=1200)


class Report(Input):
    run_id: UUID
    digest: str
    provider: Literal["colab", "kaggle"]
    adapter_sha256: str = Field(pattern="^[a-f0-9]{64}$")
    losses: list[float] = Field(min_length=1, max_length=200)
    gpu: Literal["T4", "L4"]
    seconds: float = Field(gt=0, allow_inf_nan=False)
    eval_loss: float | None = Field(default=None, ge=0, lt=1000, allow_inf_nan=False)
    peak_vram_gib: float | None = Field(default=None, gt=0, lt=200, allow_inf_nan=False)
    resumed_from_step: int | None = Field(default=None, ge=0, le=200)
    base_model: str | None = Field(default=None, max_length=200)
    base_revision: str | None = Field(default=None, max_length=64)
    parent_adapter_id: str | None = Field(default=None, max_length=40)
    parent_adapter_sha256: str | None = Field(default=None, pattern="^[a-f0-9]{64}$")
    checkpoint_sha256: str | None = Field(default=None, pattern="^[a-f0-9]{64}$")
    resumed_from_checkpoint_sha256: str | None = Field(default=None, pattern="^[a-f0-9]{64}$")


class FailureReport(Input):
    reason: Literal[
        "colab_runtime_disconnected",
        "free_gpu_unavailable",
        "cuda_oom",
        "non_finite_loss",
        "checkpoint_corrupted",
        "parent_adapter_mismatch",
        "operator_interrupted",
        "other",
    ]
    step: int | None = Field(default=None, ge=0, le=200)
    notes: str | None = Field(default=None, max_length=300)


class GradeSubmission(Input):
    review: list[dict] = Field(min_length=1, max_length=release_service.MAX_EVAL_CASES)
    notes: str | None = Field(default=None, max_length=500)


class PublishRequest(Input):
    reason: str = Field(min_length=5, max_length=300)
    override_reason: str | None = Field(default=None, max_length=500)
    override_kind: Literal["synthetic_demo", "production_admin"] = "production_admin"


class RollbackRequest(Input):
    reason: str = Field(min_length=5, max_length=300)
    target_run_id: UUID | None = None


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


def eval_summary(ev: CandidateEvaluation):
    result = dict(ev.result or {})
    if ev.status == "pending":
        result.pop("comparison", None)
        if result.get("job_state") == "running" and not lease_active(result, datetime.now(UTC)):
            result["job_state"] = "retryable"
            result["execution_error"] = "lease_expired"
    return {
        "id": ev.id,
        "run_id": ev.run_id,
        "baseline_run_id": ev.baseline_run_id,
        "independent_set_sha256": ev.independent_set_sha256,
        "cases_count": ev.cases_count,
        "generator_calls": ev.generator_calls,
        "status": ev.status,
        "result": result or None,
        "created_at": ev.created_at,
        "graded_at": ev.graded_at,
    }


def summary(run, *, lineage=None, evaluations=None):
    data = {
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
            "evaluation",
        )
    }
    data["handoff"] = pipeline_service.handoff_summary(run)
    if lineage is not None:
        data["lineage"] = lineage
    if evaluations is not None:
        data["evaluations"] = evaluations
    return data


def _reserved_summary(studio: Studio | None) -> dict | None:
    if not studio:
        return None
    by_status: Counter[str] = Counter()
    by_category: Counter[str] = Counter()
    norm_questions: list[str] = []
    for item in studio.reserved:
        if isinstance(item, str):
            by_status["answered"] += 1
            by_category["unclassified"] += 1
            norm_questions.append(question_key(item))
        else:
            by_status[item.get("expected_status", "answered")] += 1
            by_category[item.get("category", "unclassified")] += 1
            norm_questions.append(question_key(item.get("question", "")))
    return {
        "count": len(studio.reserved),
        "by_status": dict(by_status),
        "by_category": dict(by_category),
        "sha256": split_service.canonical_digest(sorted(norm_questions)),
    }


def _dataset_report(studio: Studio | None, config: split_service.SplitConfig | None = None):
    if not studio:
        return None
    cfg = config or split_service.SplitConfig(mode="auto_split")
    return split_service.build_split(
        studio.examples,
        studio.reserved,
        service.reserved_keys(),
        cfg,
    )


@router.get("")
def overview(dataset_id: UUID, db: DB, user: Admin):
    studio = workspace(db, user, dataset_id, optional=True)
    eval_rows = db.scalars(
        select(CandidateEvaluation)
        .where(CandidateEvaluation.dataset_id == dataset_id)
        .order_by(CandidateEvaluation.created_at.desc())
    ).all()
    by_run: dict[UUID, list[dict]] = {}
    for ev in eval_rows:
        by_run.setdefault(ev.run_id, []).append(eval_summary(ev))
    run_rows = db.scalars(runs(dataset_id)).all()
    release = db.get(ActiveRelease, dataset_id)
    report = _dataset_report(studio)
    return dict(
        revision=studio.revision if studio else 0,
        reserved=len(studio.reserved) if studio else 0,
        reserved_summary=_reserved_summary(studio),
        dataset_report=report["preview"] if report else None,
        examples=studio.examples if studio else [],
        release=release_service.release_summary(release),
        runs=[
            summary(
                run,
                lineage=release_service.lineage_status(db, run),
                evaluations=by_run.get(run.id, []),
            )
            for run in run_rows
        ],
    )


@router.post("/reserve")
def reserve(dataset_id: UUID, body: Reservation, request: Request, db: DB, user: Admin):
    db.execute(
        text("SELECT pg_advisory_xact_lock(hashtextextended(:key, 1))"), {"key": str(dataset_id)}
    )
    if workspace(db, user, dataset_id, optional=True):
        raise HTTPException(409, "Test set already locked")
    cases = [
        item.model_dump(exclude_none=True)
        if isinstance(item, ReservedCase)
        else {"question": item, "expected_status": "answered"}
        for item in body.questions
    ]
    questions = [case["question"] for case in cases]
    keys = {question_key(q) for q in questions}
    if (
        "" in keys
        or len(keys) != len(body.questions)
        or any(len(q) > 300 or service.unsafe(q) or "<|" in q or "\x00" in q for q in questions)
    ):
        raise HTTPException(422, "Use distinct, non-sensitive test questions up to 300 characters.")
    service.reserved_keys()
    db.add(
        Studio(tenant_id=user.tenant_id, owner_id=user.id, dataset_id=dataset_id, reserved=cases)
    )
    audit(db, request, user, "studio.reserve", dataset_id)
    return {"reserved": len(keys)}


def append(studio, items, *, generated=False):
    reserved = service.locked_keys(studio)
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


@router.post("/examples")
def add_example_item(dataset_id: UUID, body: ExampleCreate, request: Request, db: DB, user: Admin):
    from backend.app.db.models import Passage

    studio = workspace(db, user, dataset_id)
    if body.example_type == "positive" and not body.file_id:
        raise HTTPException(422, "Positive examples require a ready source file.")
    file = None
    passage = None
    quote = body.quote
    if body.file_id:
        file = service.source(db, studio, body.file_id)
        if not quote:
            raise HTTPException(422, "Provide an exact source quote when linking a source file.")
        if body.passage_id:
            passage = db.scalar(
                select(Passage).where(Passage.id == body.passage_id, Passage.file_id == file.id)
            )
            if not passage or quote not in passage.text:
                raise HTTPException(422, "Quote does not match the specified source passage.")
        else:
            passage = next(
                (
                    p
                    for p in db.scalars(
                        select(Passage).where(Passage.file_id == file.id).order_by(Passage.id)
                    )
                    if quote in p.text
                ),
                None,
            )
            if not passage:
                raise HTTPException(422, "Quote not found in the selected source file.")
    row = service.candidate(
        file, passage, body.question, body.answer, quote, kind=body.example_type
    )
    result = append(studio, [row])
    audit(db, request, user, "studio.example.add", dataset_id)
    return {**result, "revision": studio.revision, "example": row}


@router.get("/pipeline")
def pipeline_info(
    dataset_id: UUID,
    db: DB,
    user: Admin,
    preset: Literal["conservative", "standard"] = "conservative",
):
    studio = workspace(db, user, dataset_id, optional=True)
    split = _dataset_report(studio)
    return _pipeline(db, user, dataset_id, preset, split["export_train"] if split else [])


def _pipeline(db, user, dataset_id, preset, approved):
    return {
        "remote_orchestration": False,
        "parent_adapters": pipeline_service.parent_options(),
        "eligibility": pipeline_service.check_training_eligibility(
            db,
            tenant_id=user.tenant_id,
            dataset_id=dataset_id,
            examples=approved,
            preset=preset,
        ),
        "failure_reasons": list(pipeline_service.FAILURE_REASONS),
    }


@router.post("/split/preview")
def preview_split(
    dataset_id: UUID,
    body: split_service.SplitConfig,
    db: DB,
    user: Admin,
    preset: Literal["conservative", "standard"] = "conservative",
):
    studio = workspace(db, user, dataset_id)
    report = _dataset_report(studio, body)
    return {
        **report["preview"],
        "pipeline": _pipeline(db, user, dataset_id, preset, report["export_train"]),
    }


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
    parent_lineage = pipeline_service.resolve_parent_adapter(body.parent_adapter)
    cfg = body.split or split_service.SplitConfig(mode="legacy_all_train")
    split_result = split_service.build_split(
        studio.examples, studio.reserved, service.reserved_keys(), cfg
    )
    public_summary = split_result["public_summary"]
    export_train = split_result["export_train"]
    if not export_train:
        raise HTTPException(
            409,
            "Insufficient dataset: no approved positive training examples remain after "
            "splitting and leakage checks.",
        )
    if (
        cfg.mode == "auto_split"
        and not public_summary["sufficiency"]["sufficient"]
        and not cfg.allow_insufficient
    ):
        reasons = "; ".join(r["message"] for r in public_summary["sufficiency"]["reasons"])
        raise HTTPException(409, f"Insufficient dataset for requested split: {reasons}")
    # Serialize cross-dataset reservations before reading this tenant's quota.
    db.execute(
        text("SELECT pg_advisory_xact_lock(hashtextextended(:key, 2))"),
        {"key": str(user.tenant_id)},
    )
    eligibility = pipeline_service.check_training_eligibility(
        db,
        tenant_id=user.tenant_id,
        dataset_id=dataset_id,
        examples=export_train,
        preset=body.preset,
    )
    if not eligibility["eligible"]:
        failed = [c for c in eligibility["checks"] if not c["ok"]]
        detail = "; ".join(f"{c['message']} {c['action']}" for c in failed)
        status_code = (
            429
            if any(c["code"] in ("daily_runs_tenant", "open_handoffs_tenant") for c in failed)
            else 409
        )
        raise HTTPException(status_code, f"Training eligibility check failed: {detail}")
    snapshot = service.snapshot(
        export_train,
        body.preset,
        body.provider,
        split_summary=public_summary if body.split is not None else None,
        parent_adapter=parent_lineage,
    )
    note = (
        f"rights confirmed and queued · {cfg.mode} · parent={parent_lineage['id']} · "
        f"train={public_summary['counts']['train_positive']} "
        f"val={public_summary['counts']['validation']} "
        f"test={public_summary['counts']['auto_test']}"
        f"+{public_summary['counts']['manual_reserved']}m"
    )
    if cfg.mode == "auto_split" and not public_summary["sufficiency"]["sufficient"]:
        note += " · insufficient_acknowledged"
    run = TrainingRun(
        tenant_id=user.tenant_id,
        dataset_id=dataset_id,
        owner_id=user.id,
        version=1 + len(prior),
        status="queued",
        snapshot={
            "pack": snapshot,
            "lineage": split_result["lineage"],
            "splits": {
                "summary": public_summary,
                "train_behavior_examples": split_result["train_behavior"],
                "validation_examples": split_result["validation"],
                "auto_test_examples": split_result["auto_test"],
            },
        },
        digest=service.digest(snapshot),
        # Detailed source names, record IDs and diagnostics stay local.
        settings={**snapshot["settings"], **({"split": public_summary} if body.split else {})},
        events=[service.event(user, note)],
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


@router.post("/runs/{run_id}/publish")
def publish(
    dataset_id: UUID,
    run_id: UUID,
    body: PublishRequest,
    request: Request,
    db: DB,
    user: Admin,
):
    studio, run = lookup(db, user, dataset_id, run_id)
    previous = db.get(ActiveRelease, dataset_id)
    replaced_id = previous.run_id if previous else None
    gate = run.evaluation or {}
    if gate.get("evaluation_source") == "manual_import" and db.scalar(
        select(CandidateEvaluation.id)
        .where(
            CandidateEvaluation.run_id == run.id,
            CandidateEvaluation.baseline_run_id == replaced_id,
            CandidateEvaluation.result["evaluation_source"].astext == "auto_local",
            CandidateEvaluation.result["execution_completed"].astext == "true",
        )
        .limit(1)
    ):
        raise HTTPException(409, "Use the completed local comparison for this baseline.")
    override = release_service.verify_publish_gate(
        run,
        body.override_reason,
        current_release_run_id=replaced_id,
        enforce_baseline=True,
    )
    release = release_service.promote(
        db,
        studio,
        user,
        run,
        body.reason,
        action="publish",
        override_reason=override,
        override_kind=body.override_kind if override else None,
        store_root=request.app.state.settings.adapter_store_dir or None,
    )
    if replaced_id and hasattr(request.app.state, "adapter_manager"):
        request.app.state.adapter_manager.evict(run_id=str(replaced_id))
    audit(db, request, user, "studio.publish", run.id)
    return {"run": summary(run), "release": release_service.release_summary(release)}


@router.post("/runs/{run_id}/failure")
def record_failure(
    dataset_id: UUID,
    run_id: UUID,
    body: FailureReport,
    request: Request,
    db: DB,
    user: Admin,
):
    """Record a manual GPU interruption or failure without discarding prior checkpoints."""
    _, run = lookup(db, user, dataset_id, run_id)
    if run.status != "exported":
        raise HTTPException(409, "Failures can only be recorded for exported manual handoffs.")
    parts = [f"failure · {body.reason}"]
    if body.step is not None:
        if body.step > run.settings["steps"]:
            raise HTTPException(422, "Failure step cannot exceed planned steps.")
        parts.append(f"step {body.step}")
    if body.notes:
        parts.append(body.notes)
    run.events = [*run.events, service.event(user, " · ".join(parts))]
    audit(db, request, user, "studio.failure", run.id)
    return summary(run)


@router.post("/runs/{run_id}/compare", status_code=202)
def compare(
    dataset_id: UUID,
    run_id: UUID,
    request: Request,
    db: DB,
    user: Admin,
    background: BackgroundTasks,
):
    studio, run = lookup(db, user, dataset_id, run_id)
    settings = request.app.state.settings
    if not settings.enable_inference:
        raise HTTPException(503, "Enable local inference to run comparisons.")
    job = auto_eval_service.maybe_create_auto_evaluation(
        db, studio, run, user, store_root=settings.adapter_store_dir or None
    )
    if not job or job.status != "pending" or job.result.get("execution_completed"):
        raise HTTPException(409, "No runnable comparison for this release and candidate.")
    if job.result.get("job_state") == "failed" or lease_active(job.result, datetime.now(UTC)):
        raise HTTPException(409, "Comparison is already running or has exhausted retries.")
    audit(db, request, user, "studio.compare", job.id)
    background.add_task(run_comparison, request.app.state, user.id, job.id)
    return {"id": job.id}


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
    if action == "retire" and run.status == "published":
        raise HTTPException(409, "Roll back before retiring a published version.")
    if action == "retire" and run.status == "candidate":
        record(db, request, user, run, "retired")
        if hasattr(request.app.state, "adapter_manager"):
            request.app.state.adapter_manager.evict(run_id=str(run.id))
    elif action == "cancel" and run.status in ("queued", "exported"):
        record(db, request, user, run, "cancelled")
        if hasattr(request.app.state, "adapter_manager"):
            request.app.state.adapter_manager.evict(run_id=str(run.id))
    elif action == "export" and run.status in ("queued", "exported"):
        service.verify(db, studio, run.snapshot["lineage"])
        # Defense-in-depth: never export non-train, reserved, or non-positive rows.
        frozen_splits = run.snapshot.get("splits") or {}
        blocked_qs = {
            question_key(r["question"])
            for r in (
                *frozen_splits.get("validation_examples", []),
                *frozen_splits.get("auto_test_examples", []),
            )
        } | service.locked_keys(studio)
        for ex in run.snapshot["pack"].get("examples", []):
            ex_q = question_key(ex.get("question", ""))
            if (
                ex.get("example_type", "positive") != "positive"
                or ex.get("status") != "approved"
                or ex_q in blocked_qs
            ):
                raise HTTPException(409, "Export blocked by split isolation check.")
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


@router.post("/runs/{run_id}/evaluations/files")
def create_evaluation(
    dataset_id: UUID,
    run_id: UUID,
    file: UploadFile,
    request: Request,
    db: DB,
    user: Admin,
):
    studio, run = lookup(db, user, dataset_id, run_id)
    if run.status not in ("candidate", "published"):
        raise HTTPException(409, "Register a complete candidate before evaluating.")
    raw = file.file.read(release_service.MAX_EVAL_BYTES + 1)
    prepared = release_service.prepare_evaluation(raw)
    if prepared["baseline_run_id"]:
        baseline = db.scalar(runs(dataset_id).where(TrainingRun.id == prepared["baseline_run_id"]))
        if baseline and baseline.id == run.id:
            raise HTTPException(422, "Baseline must be a different run.")
        if not baseline:
            raise HTTPException(404, "Baseline run not found in this dataset.")
    ev = CandidateEvaluation(
        tenant_id=user.tenant_id,
        dataset_id=dataset_id,
        owner_id=user.id,
        run_id=run.id,
        **prepared,
        result={"evaluation_source": "manual_import", "self_reported": True},
    )
    db.add(ev)
    db.flush()
    run.events = [*run.events, service.event(user, f"evaluation prepared · {ev.cases_count} cases")]
    audit(db, request, user, "studio.eval.prepare", ev.id)
    return {**eval_summary(ev), "blind_packet": ev.blind_packet}


@router.get("/runs/{run_id}/evaluations/{eval_id}")
def get_evaluation(dataset_id: UUID, run_id: UUID, eval_id: UUID, db: DB, user: Admin):
    lookup(db, user, dataset_id, run_id)
    ev = db.scalar(
        select(CandidateEvaluation).where(
            CandidateEvaluation.id == eval_id,
            CandidateEvaluation.dataset_id == dataset_id,
            CandidateEvaluation.run_id == run_id,
        )
    )
    if not ev:
        raise HTTPException(404, "Evaluation not found")
    return {**eval_summary(ev), "blind_packet": ev.blind_packet}


@router.post("/runs/{run_id}/evaluations/{eval_id}/cancel")
def cancel_evaluation(
    dataset_id: UUID,
    run_id: UUID,
    eval_id: UUID,
    request: Request,
    db: DB,
    user: Admin,
):
    lookup(db, user, dataset_id, run_id)
    ev = db.scalar(
        select(CandidateEvaluation)
        .where(
            CandidateEvaluation.id == eval_id,
            CandidateEvaluation.dataset_id == dataset_id,
            CandidateEvaluation.run_id == run_id,
        )
        .with_for_update()
    )
    if not ev:
        raise HTTPException(404, "Evaluation not found")
    res = dict(ev.result or {})
    if res.get("evaluation_source") != "auto_local" or res.get("job_state") in (
        "cancelled",
        "failed",
    ):
        raise HTTPException(409, "Only active local comparisons can be cancelled.")
    if ev.status != "pending" or res.get("execution_completed"):
        raise HTTPException(409, "Completed or graded evaluations cannot be cancelled.")
    ev.result = {**res, "job_state": "cancelled", "lease_until": None}
    audit(db, request, user, "studio.eval.cancel", ev.id)
    return eval_summary(ev)


@router.post("/runs/{run_id}/evaluations/{eval_id}/grades")
def grade_evaluation(
    dataset_id: UUID,
    run_id: UUID,
    eval_id: UUID,
    body: GradeSubmission,
    request: Request,
    db: DB,
    user: Admin,
):
    _, run = lookup(db, user, dataset_id, run_id)
    ev = db.scalar(
        select(CandidateEvaluation).where(
            CandidateEvaluation.id == eval_id,
            CandidateEvaluation.dataset_id == dataset_id,
            CandidateEvaluation.run_id == run_id,
        )
    )
    if not ev:
        raise HTTPException(404, "Evaluation not found")
    if ev.status == "graded":
        raise HTTPException(409, "Evaluation already graded.")
    if (ev.result or {}).get("evaluation_source") == "auto_local" and not ev.result.get(
        "execution_completed"
    ):
        raise HTTPException(409, "Local comparison has not produced measurements yet.")
    result = release_service.evaluate_submission(ev, body.review, user, notes=body.notes)
    ev.status = "graded"
    ev.result = result
    ev.graded_by = user.id
    ev.graded_at = datetime.now(UTC)
    current = run.evaluation or {}
    # A later manual packet must not replace a measured decision on the same baseline.
    if not (
        result["self_reported"]
        and current.get("evaluation_source") == "auto_local"
        and current.get("baseline_run_id") == result["baseline_run_id"]
    ):
        run.evaluation = result
    status_note = "passed" if result["review_passed"] else ",".join(result["blocker_codes"])
    run.events = [*run.events, service.event(user, f"evaluation graded · {status_note}")]
    audit(db, request, user, "studio.eval.grade", ev.id)
    return eval_summary(ev)


@router.post("/rollback")
def rollback(
    dataset_id: UUID,
    body: RollbackRequest,
    request: Request,
    db: DB,
    user: Admin,
):
    studio = workspace(db, user, dataset_id)
    release = db.get(ActiveRelease, dataset_id)
    if not release or not release.run_id:
        raise HTTPException(409, "No active release to roll back.")
    target_id = body.target_run_id or release.previous_run_id
    if not target_id:
        raise HTTPException(409, "No previous version recorded for rollback.")
    target = db.scalar(runs(dataset_id).where(TrainingRun.id == target_id))
    if not target or target.status != "candidate" or not target.report:
        raise HTTPException(409, "Rollback target is unavailable or retired.")
    # Only restore a previously approved version under the same evaluation.
    approval = next(
        (
            entry
            for entry in reversed(release.history)
            if entry.get("action") == "publish" and entry.get("to_run_id") == str(target.id)
        ),
        None,
    )
    if (
        not approval
        or not target.evaluation
        or not approval.get("evaluation_id")
        or (approval["evaluation_id"] != target.evaluation.get("evaluation_id"))
    ):
        raise HTTPException(409, "Publish this candidate through its current evaluation first.")
    replaced_id = release.run_id
    release_service.verify_publish_gate(target, approval.get("override_reason"))
    updated = release_service.promote(
        db,
        studio,
        user,
        target,
        body.reason,
        action="rollback",
        store_root=request.app.state.settings.adapter_store_dir or None,
    )
    if replaced_id and hasattr(request.app.state, "adapter_manager"):
        request.app.state.adapter_manager.evict(run_id=str(replaced_id))
    audit(db, request, user, "studio.rollback", target.id)
    return {"run": summary(target), "release": release_service.release_summary(updated)}


@releases_router.get("/releases")
def list_releases(request: Request, db: DB, user: User):
    """Active published version metadata for datasets the caller can read."""
    return release_service.active_release_labels(
        db, user, store_root=request.app.state.settings.adapter_store_dir or None
    )


@releases_router.get("/models")
def list_models(request: Request, db: DB, user: User):
    """Authorized selectable model options for chat (separate from source scope)."""
    settings = request.app.state.settings
    return release_service.selectable_models(
        db,
        user,
        enable_inference=settings.enable_inference,
        store_root=settings.adapter_store_dir or None,
    )


@router.post("/runs/{run_id}/result/files")
def register(
    background: BackgroundTasks,
    dataset_id: UUID,
    run_id: UUID,
    report: UploadFile,
    adapter: UploadFile,
    request: Request,
    db: DB,
    user: Admin,
    config: UploadFile | None = None,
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
        config_bytes = None
        if config is not None:
            config_bytes = config.file.read(adapter_store.MAX_CONFIG_BYTES + 1)
            adapter_store.validate_adapter_config(config_bytes)
    except (ValueError, ValidationError, RecursionError, adapter_store.AdapterStoreError) as exc:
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
    result_dump = result.model_dump(mode="json")
    pipeline_service.validate_result_lineage(run=run, result_data=result_dump)
    parent = run.settings.get("parent_adapter") or pipeline_service.fresh_base_lineage()
    try:
        adapter_store.store_adapter(
            tenant_id=run.tenant_id,
            dataset_id=run.dataset_id,
            run_id=run.id,
            weights=weights,
            expected_sha256=result.adapter_sha256,
            config_bytes=config_bytes,
            parent_adapter_id=parent.get("id", "fresh_base"),
            parent_adapter_sha256=parent.get("adapter_sha256"),
            root=request.app.state.settings.adapter_store_dir or None,
        )
    except adapter_store.AdapterStoreError as exc:
        raise HTTPException(422, f"Adapter storage validation failed: {exc}") from exc
    run.report = result_dump
    if len(result.losses) == run.settings["steps"]:
        record(db, request, user, run, "candidate")
        studio_ws = db.get(Studio, dataset_id)
        job = auto_eval_service.maybe_create_auto_evaluation(
            db,
            studio_ws,
            run,
            user,
            store_root=request.app.state.settings.adapter_store_dir or None,
        )
        if job and request.app.state.settings.enable_inference:
            background.add_task(run_comparison, request.app.state, user.id, job.id)
    else:
        ckpt_note = f" · ckpt {result.checkpoint_sha256[:12]}" if result.checkpoint_sha256 else ""
        run.events = [
            *run.events,
            service.event(
                user,
                f"checkpoint · {len(result.losses)} updates · {result.adapter_sha256}{ckpt_note}",
            ),
        ]
        audit(db, request, user, "studio.checkpoint", run.id)
    return summary(run)


@router.get("/notebook")
def notebook(dataset_id: UUID, db: DB, user: Admin):
    from fastapi.responses import Response

    workspace(db, user, dataset_id, optional=True)
    return Response(service.NOTEBOOK.read_bytes(), media_type="application/json")
