"""Administrator-only feedback review queue and safe conversion to pending Studio drafts."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, HTTPException, Query, Request
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import or_, select, text

from backend.app.api.auth import DB, Admin, audit
from backend.app.db.access import visible_datasets
from backend.app.db.models import Dataset, FeedbackReview, Passage, SourceFile, Studio
from backend.app.services import dataset_split as split_service
from backend.app.services import studio as studio_service
from backend.app.services.document_processing.examples import question_key

router = APIRouter(prefix="/api/feedback", tags=["feedback review"])

FEEDBACK_CATEGORIES = (
    "inaccurate_answer",
    "missing_information",
    "incorrect_citation",
    "incomplete_answer",
    "unsafe_response",
)
FeedbackCategory = Literal[
    "inaccurate_answer",
    "missing_information",
    "incorrect_citation",
    "incomplete_answer",
    "unsafe_response",
]
FeedbackStatus = Literal["pending", "converted", "dismissed", "rejected_unsafe"]


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class ConvertFeedback(Input):
    dataset_id: UUID
    example_type: Literal["positive", "negative", "missing_info", "clarification"]
    question: str = Field(min_length=1, max_length=800)
    answer: str = Field(min_length=1, max_length=1200)
    file_id: UUID | None = None
    passage_id: UUID | None = None
    quote: str = Field(default="", max_length=1200)
    review_note: str | None = Field(default=None, max_length=300)
    rights_confirmed: Literal[True]


class ResolveFeedback(Input):
    review_note: str | None = Field(default=None, max_length=300)


def _source_status(db, item: FeedbackReview) -> tuple[str, dict | None]:
    if not item.source_file_id:
        return "none", item.source_location
    location = dict(item.source_location or {})
    dependencies = location.pop("dependencies", None) or [
        {
            "file_id": str(item.source_file_id),
            "passage_id": str(item.source_passage_id) if item.source_passage_id else None,
            "sha256": item.source_sha256,
        }
    ]
    for ref in dependencies:
        src = db.get(SourceFile, UUID(ref["file_id"]))
        if not src or src.tenant_id != item.tenant_id or src.status == "deleted":
            return "deleted", None
        if src.status != "ready" or (ref["sha256"] and src.sha256 != ref["sha256"]):
            return "changed", None
        if ref["passage_id"]:
            passage = db.scalar(
                select(Passage.id).where(
                    Passage.id == UUID(ref["passage_id"]), Passage.file_id == src.id
                )
            )
            if passage is None:
                return "changed", None
    return "intact", location


def _review_scope(user):
    # RLS also permits owners to update their own ratings after a role change.
    return (
        FeedbackReview.tenant_id == user.tenant_id,
        FeedbackReview.status != "rating_only",
        or_(
            FeedbackReview.dataset_id.is_(None),
            FeedbackReview.dataset_id.in_(visible_datasets(user).with_only_columns(Dataset.id)),
        ),
    )


def _serialize(db, item: FeedbackReview, datasets_map: dict[UUID, Dataset]) -> dict:
    src_state, src_loc = _source_status(db, item)
    hidden = src_state in ("deleted", "changed")
    ds = datasets_map.get(item.dataset_id) if item.dataset_id else None
    return {
        "id": str(item.id),
        "dataset_id": str(item.dataset_id) if item.dataset_id else None,
        "dataset_name": ds.name if ds else None,
        "access_group": ds.access_group if ds else None,
        "source_file_id": str(item.source_file_id)
        if src_state == "intact" and item.source_file_id
        else None,
        "source_passage_id": str(item.source_passage_id)
        if src_state == "intact" and item.source_passage_id
        else None,
        "source_location": src_loc if src_state == "intact" else None,
        "source_status": src_state,
        "question": "[Withheld]" if hidden else item.question,
        "assistant_answer": "[Withheld]" if hidden else item.assistant_answer,
        "rating": item.rating,
        "category": item.category,
        "reason": None if hidden else item.reason,
        "correction": None if hidden else item.correction,
        "status": item.status,
        "converted_dataset_id": str(item.converted_dataset_id)
        if item.converted_dataset_id
        else None,
        "converted_example_id": str(item.converted_example_id)
        if item.converted_example_id
        else None,
        "review_note": None if hidden else item.review_note,
        "reviewed_at": item.reviewed_at.isoformat() if item.reviewed_at else None,
        "created_at": item.created_at.isoformat() if item.created_at else None,
    }


def _load_for_admin(db, user, review_id: UUID, *, lock: bool = False) -> FeedbackReview:
    query = select(FeedbackReview).where(
        FeedbackReview.id == review_id,
        *_review_scope(user),
    )
    item = db.scalar(query.with_for_update() if lock else query)
    if item is None:
        raise HTTPException(404, "Feedback review item not found")
    return item


@router.get("")
def list_feedback(
    db: DB,
    user: Admin,
    status: Literal["pending", "converted", "dismissed", "rejected_unsafe", "all"] = "pending",
    category: FeedbackCategory | None = None,
    dataset_id: UUID | None = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
):
    query = select(FeedbackReview).where(*_review_scope(user))
    if status != "all":
        query = query.where(FeedbackReview.status == status)
    if category is not None:
        query = query.where(FeedbackReview.category == category)
    if dataset_id is not None:
        ds = db.scalar(visible_datasets(user).where(Dataset.id == dataset_id))
        if ds is None:
            raise HTTPException(404, "Dataset not found")
        query = query.where(FeedbackReview.dataset_id == dataset_id)
    rows = db.scalars(
        query.order_by(FeedbackReview.created_at.desc(), FeedbackReview.id).limit(limit)
    ).all()
    ds_rows = db.scalars(visible_datasets(user)).all()
    ds_map = {d.id: d for d in ds_rows}
    return [_serialize(db, item, ds_map) for item in rows]


@router.post("/{review_id}/convert")
def convert_feedback(
    review_id: UUID,
    body: ConvertFeedback,
    request: Request,
    db: DB,
    user: Admin,
):
    """Convert vetted feedback into a PENDING editable Studio draft (never auto-approved)."""
    item = _load_for_admin(db, user, review_id, lock=True)
    if item.status != "pending":
        raise HTTPException(409, f"Feedback item is already {item.status}.")
    if item.question == "[Withheld]":
        raise HTTPException(422, "Withheld unsafe questions cannot become training drafts.")
    if item.dataset_id and item.dataset_id != body.dataset_id:
        raise HTTPException(403, "Feedback must stay within its original dataset boundary.")

    ds = db.scalar(visible_datasets(user).where(Dataset.id == body.dataset_id))
    if ds is None:
        raise HTTPException(404, "Dataset not found")

    # Lock Studio workspace to preserve revision integrity and prevent duplicates.
    db.execute(
        text("SELECT pg_advisory_xact_lock(hashtextextended(:key, 1))"),
        {"key": str(body.dataset_id)},
    )
    studio_ws = db.get(Studio, body.dataset_id)
    if studio_ws is None:
        raise HTTPException(409, "Reserve test questions in Training Studio before converting.")

    src_state, _ = _source_status(db, item)
    if src_state in ("deleted", "changed"):
        raise HTTPException(
            409,
            f"Original source document is {src_state}; feedback cannot be converted to a draft.",
        )

    if body.example_type == "positive" and not body.file_id:
        raise HTTPException(422, "Positive training drafts require a ready source file.")
    file = None
    passage = None
    quote = body.quote
    if body.file_id:
        file = studio_service.source(db, studio_ws, body.file_id)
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

    draft = studio_service.candidate(
        file, passage, body.question, body.answer, quote, kind=body.example_type
    )
    # Explicit safety, PII, injection, behavior-cue and exact reserved-overlap checks.
    reserved = studio_service.locked_keys(studio_ws)
    studio_service.validate(draft, reserved)

    # Near-duplicate reserved holdout check (prevents paraphrased/plural leakage).
    q_tok = split_service.token_set(body.question)
    if any(split_service.jaccard(q_tok, split_service.token_set(h)) >= 0.80 for h in reserved if h):
        raise HTTPException(422, "Draft is too similar to a reserved evaluation question.")

    # Duplicate normalized question check against existing Studio workspace examples.
    q_norm = question_key(body.question)
    if any(question_key(r["question"]) == q_norm for r in studio_ws.examples):
        raise HTTPException(422, "Duplicate question already exists in Training Studio.")
    if len(studio_ws.examples) >= studio_service.CAPACITY:
        raise HTTPException(409, "Training Studio 100-example capacity reached.")

    now = datetime.now(UTC)
    draft["provenance"] = {
        "source": "feedback",
        "feedback_review_id": str(item.id),
        "category": item.category,
        "submitted_at": item.created_at.isoformat() if item.created_at else None,
        "reviewed_by": str(user.id),
        "reviewed_at": now.isoformat(),
    }
    # Always enters Studio as PENDING — never auto-approved or auto-trained!
    draft["status"] = "pending"

    studio_ws.examples = [*studio_ws.examples, draft]
    studio_ws.revision += 1

    item.status = "converted"
    item.converted_dataset_id = body.dataset_id
    item.converted_example_id = UUID(draft["id"])
    item.reviewed_by = user.id
    item.review_note = body.review_note
    item.reviewed_at = now
    item.updated_at = now

    audit(db, request, user, "feedback.convert", item.id)
    ds_rows = db.scalars(visible_datasets(user)).all()
    return {
        "feedback": _serialize(db, item, {d.id: d for d in ds_rows}),
        "example_id": draft["id"],
        "studio_revision": studio_ws.revision,
    }


@router.post("/{review_id}/dismiss")
def dismiss_feedback(
    review_id: UUID,
    body: ResolveFeedback,
    request: Request,
    db: DB,
    user: Admin,
):
    item = _load_for_admin(db, user, review_id, lock=True)
    if item.status != "pending":
        raise HTTPException(409, f"Feedback item is already {item.status}.")
    now = datetime.now(UTC)
    item.status = "dismissed"
    item.reviewed_by = user.id
    item.review_note = body.review_note
    item.reviewed_at = now
    item.updated_at = now
    audit(db, request, user, "feedback.dismiss", item.id)
    ds_rows = db.scalars(visible_datasets(user)).all()
    return _serialize(db, item, {d.id: d for d in ds_rows})


@router.post("/{review_id}/reject")
def reject_unsafe_feedback(
    review_id: UUID,
    body: ResolveFeedback,
    request: Request,
    db: DB,
    user: Admin,
):
    item = _load_for_admin(db, user, review_id, lock=True)
    if item.status != "pending":
        raise HTTPException(409, f"Feedback item is already {item.status}.")
    now = datetime.now(UTC)
    item.status = "rejected_unsafe"
    item.reviewed_by = user.id
    item.review_note = body.review_note
    item.reviewed_at = now
    item.updated_at = now
    audit(db, request, user, "feedback.reject_unsafe", item.id)
    ds_rows = db.scalars(visible_datasets(user)).all()
    return _serialize(db, item, {d.id: d for d in ds_rows})
