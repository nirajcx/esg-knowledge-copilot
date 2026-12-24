"""Authenticated owner-only threads. Each message ID addresses one assistant reply."""

from datetime import UTC, datetime
from time import perf_counter
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, HTTPException, Query, Request
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import func, select

from backend.app.api.auth import DB, User, audit
from backend.app.api.chat import (
    Answer,
    Chat,
    blocked,
    calculator,
    record_usage,
    run_chat,
    stream_answer,
)
from backend.app.api.search import Question
from backend.app.db.models import (
    Conversation,
    Dataset,
    FeedbackReview,
    SourceFile,
    Turn,
)
from backend.app.services.calculations import CannotAnswer
from backend.app.services.document_processing.text_cleaner import clean_text
from backend.app.services.followups import resolve
from backend.app.services.retrieval import Citation, verify_quotes

router = APIRouter(prefix="/api", tags=["conversations"])
Limit = Annotated[int, Query(ge=1, le=50)]


class NewThread(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    title: str = Field(default="New conversation", min_length=1, max_length=100)


class ThreadInfo(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    title: str
    updated_at: datetime
    turn_count: int


class Message(Question):
    scope: Literal["tenant", "shared", "both"] | None = None
    model: str | None = Field(default=None, max_length=80)


class Feedback(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    rating: Literal["up", "down"]
    category: (
        Literal[
            "inaccurate_answer",
            "missing_information",
            "incorrect_citation",
            "incomplete_answer",
            "unsafe_response",
        ]
        | None
    ) = None
    reason: str | None = Field(default=None, max_length=500)
    correction: str | None = Field(default=None, max_length=1200)


class SavedAnswer(Answer):
    message_id: UUID
    conversation_id: UUID
    position: int
    latency_ms: int


class HistoryItem(BaseModel):
    message_id: UUID
    position: int
    created_at: datetime
    question: str
    scope: str
    response: Answer
    latency_ms: int
    feedback: dict | None


def safe_text(value):
    if "\x00" in value or "<|" in value or "|>" in value or clean_text(value, []) != value:
        raise HTTPException(422, "Remove sensitive data or embedded instructions.")
    return value


def owned(model, user):
    return select(model).where(model.tenant_id == user.tenant_id, model.owner_id == user.id)


def thread(db, user, key, *, lock=False):
    query = owned(Conversation, user).where(Conversation.id == key)
    item = db.scalar(query.with_for_update() if lock else query)
    if item is None:
        raise HTTPException(404, "Conversation not found")
    return item


def visible(item, request, db, user):
    sources = [Citation.model_validate(row) for row in item.response["sources"]]
    if not sources:
        return True
    if not request.app.state.settings.enable_shared and any(c.shared for c in sources):
        return False
    try:
        return verify_quotes(db, user, sources)
    except (ValueError, OSError):
        return False


@router.post("/conversations", status_code=201)
def create(body: NewThread, request: Request, db: DB, user: User) -> ThreadInfo:
    item = Conversation(tenant_id=user.tenant_id, owner_id=user.id, title=safe_text(body.title))
    db.add(item)
    db.flush()
    audit(db, request, user, "conversation.create", item.id)
    return ThreadInfo.model_validate(item)


@router.get("/conversations")
def listing(
    db: DB, user: User, limit: Limit = 25, offset: Annotated[int, Query(ge=0)] = 0
) -> list[ThreadInfo]:
    query = (
        owned(Conversation, user)
        .order_by(Conversation.updated_at.desc(), Conversation.id)
        .offset(offset)
        .limit(limit)
    )
    return db.scalars(query).all()


@router.delete("/conversations/{conversation_id}", status_code=204)
def remove(conversation_id: UUID, request: Request, db: DB, user: User):
    db.delete(thread(db, user, conversation_id, lock=True))
    audit(db, request, user, "conversation.delete", conversation_id)


def _format_feedback(t: Turn) -> dict | None:
    if not t.rating:
        return None
    out = {"rating": t.rating, "reason": t.reason}
    if t.feedback_category:
        out["category"] = t.feedback_category
    if t.feedback_correction:
        out["correction"] = t.feedback_correction
    return out


@router.get("/conversations/{conversation_id}/messages")
def history(
    conversation_id: UUID,
    request: Request,
    db: DB,
    user: User,
    limit: Limit = 25,
    before: Annotated[int | None, Query(ge=1)] = None,
) -> list[HistoryItem]:
    thread(db, user, conversation_id)
    query = owned(Turn, user).where(Turn.conversation_id == conversation_id)
    if before is not None:
        query = query.where(Turn.position < before)
    rows = db.scalars(query.order_by(Turn.position.desc()).limit(limit)).all()
    audit(db, request, user, "conversation.read", conversation_id)
    return [
        HistoryItem(
            message_id=t.id,
            position=t.position,
            question=t.question,
            scope=t.scope,
            response={**t.response, "active_adapter": None},
            created_at=t.created_at,
            latency_ms=t.latency_ms,
            feedback=_format_feedback(t),
        )
        for t in reversed(rows)
        if visible(t, request, db, user)
    ]


@router.post(
    "/conversations/{conversation_id}/messages",
    response_model=SavedAnswer,
    responses={200: {"content": {"text/event-stream": {}}}},
)
def send(
    conversation_id: UUID, body: Message, request: Request, db: DB, user: User, stream: bool = False
):
    start = perf_counter()
    if "\x00" in body.question:
        raise HTTPException(422, "Invalid text")
    # Serialize only this conversation. A concurrent follow-up must see the last committed turn.
    parent = thread(db, user, conversation_id, lock=True)
    prior = db.scalar(
        owned(Turn, user).where(
            Turn.conversation_id == conversation_id, Turn.position == parent.turn_count
        )
    )
    if prior and not visible(prior, request, db, user):
        prior = None
    scope = body.scope or (prior.scope if prior else "tenant")
    if scope != "tenant" and not request.app.state.settings.enable_shared:
        raise HTTPException(403, "Shared library unavailable")
    if prior and (
        scope != prior.scope
        or (not prior.context and prior.response["status"] not in ("answered", "partial"))
    ):
        prior = None
    question = body.question
    resolved = question
    spec = None
    try:
        if not blocked(question):
            resolved, spec = resolve(
                question, prior.question if prior else None, prior.context if prior else None
            )
            if len(resolved) > 800:
                raise CannotAnswer("Please shorten the question.")
    except CannotAnswer as exc:
        reply = Answer(
            request_id=request.state.request_id, status=exc.status, answer=str(exc), mode="guard"
        )
    else:
        if spec:
            reply = calculator(request, db, user, spec=spec)
            reply.selected_model = body.model or "auto"
        else:
            reply = run_chat(
                Chat(question=resolved, scope=scope, model=body.model), request, db, user
            )
    parent.turn_count += 1
    parent.updated_at = func.clock_timestamp()
    saved = Turn(
        conversation_id=parent.id,
        tenant_id=user.tenant_id,
        owner_id=user.id,
        position=parent.turn_count,
        question="[Withheld]" if reply.status == "refused" else safe_text(question),
        scope=scope,
        # Dataset membership can change independently of the cited passages.
        response=reply.model_dump(mode="json", exclude={"active_adapter"}),
        context=reply.calculation.model_dump(mode="json") if reply.calculation else None,
        latency_ms=round((perf_counter() - start) * 1000),
    )
    db.add(saved)
    db.flush()
    record_usage(db, user, reply, saved.latency_ms)
    audit(db, request, user, "conversation.message", saved.id)
    result = SavedAnswer(
        **dict(reply),
        message_id=saved.id,
        conversation_id=parent.id,
        position=saved.position,
        latency_ms=saved.latency_ms,
    )
    return stream_answer(result) if stream else result


def _primary_source_meta(db, user, turn: Turn) -> dict:
    """Resolve the most restrictive tenant dataset boundary cited by a turn."""
    sources = [s for s in turn.response.get("sources", []) if not s.get("shared")]
    best: dict = {
        "dataset_id": None,
        "source_file_id": None,
        "source_passage_id": None,
        "source_sha256": None,
        "source_location": None,
        "restricted": False,
    }
    for s in sources:
        fid = s.get("file_id")
        if not fid:
            continue
        src = db.scalar(
            select(SourceFile).where(
                SourceFile.id == UUID(fid), SourceFile.tenant_id == user.tenant_id
            )
        )
        if not src:
            continue
        ds = db.get(Dataset, src.dataset_id)
        is_finance = bool(ds and ds.access_group == "finance")
        # If any source is in finance, anchor the review to finance so staff admins cannot view it.
        if best["dataset_id"] is None or (is_finance and not best["restricted"]):
            best = {
                "dataset_id": src.dataset_id,
                "source_file_id": src.id,
                "source_passage_id": UUID(s["passage_id"]) if s.get("passage_id") else None,
                "source_sha256": src.sha256,
                "source_location": {
                    "filename": s.get("filename"),
                    "version": src.version,
                    "page": s.get("page"),
                    "sheet": s.get("sheet"),
                    "row": s.get("row"),
                },
                "restricted": is_finance,
            }
    if best["source_location"]:
        best["source_location"]["dependencies"] = [
            {k: s.get(k) for k in ("file_id", "passage_id", "sha256")} for s in sources
        ]
    best.pop("restricted", None)
    return best


@router.post("/messages/{message_id}/feedback")
def feedback(message_id: UUID, body: Feedback, request: Request, db: DB, user: User) -> Feedback:
    item = db.scalar(owned(Turn, user).where(Turn.id == message_id).with_for_update())
    if not item or not visible(item, request, db, user):
        raise HTTPException(404, "Message not found")
    reason = safe_text(body.reason) if body.reason else None
    correction = safe_text(body.correction) if body.correction else None
    item.rating = body.rating
    item.reason = reason
    item.feedback_category = body.category
    item.feedback_correction = correction

    # Lock against concurrent conversion. Plain ratings carry no review text.
    existing = db.scalar(
        select(FeedbackReview)
        .where(
            FeedbackReview.tenant_id == user.tenant_id,
            FeedbackReview.message_id == item.id,
        )
        .with_for_update()
    )
    needs_review = body.rating == "down" or bool(body.category or correction)
    if existing is None:
        existing = FeedbackReview(
            tenant_id=user.tenant_id,
            message_id=item.id,
            owner_id=user.id,
            **_primary_source_meta(db, user, item),
        )
        db.add(existing)
    existing.rating = body.rating
    if existing.status != "converted":
        existing.question = item.question if needs_review else "[Withheld]"
        existing.assistant_answer = (
            str(item.response.get("answer", ""))[:2000] if needs_review else ""
        )
        existing.category = body.category
        existing.reason = reason if needs_review else None
        existing.correction = correction
        existing.status = "pending" if needs_review else "rating_only"
        existing.reviewed_by = existing.reviewed_at = existing.review_note = None
    existing.updated_at = datetime.now(UTC)
    audit(db, request, user, "message.feedback", item.id)
    return Feedback(
        rating=item.rating,
        category=item.feedback_category,
        reason=item.reason,
        correction=item.feedback_correction,
    )
