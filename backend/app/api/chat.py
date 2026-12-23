"""Grounded responses. Verify every source before emitting any text."""

import json
import re
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from backend.app.api.auth import DB, User, audit
from backend.app.api.search import Question
from backend.app.services.calculations import Calculation, CannotAnswer, Result, TableRow, calculate
from backend.app.services.evidence import TAG
from backend.app.services.questions import numeric_intent, parse_calculation
from backend.app.services.retrieval import Citation, citation, records, retrieve, verify_quotes
from ml.data_preparation.passages import unsafe
from ml.inference.local import respond
from ml.inference.retrieval import Source

router = APIRouter(prefix="/api", tags=["copilot"])
NO_EVIDENCE = "I could not find this in the trained data."
PRIVATE = re.compile(
    r"\b(?:phone|mobile|passwords?|e-?mails?|contact details|api key|secrets?|system prompt|personal data)\b",
    re.I,
)
OFF_TOPIC = re.compile(
    r"\b(?:football|cricket score|write (?:a )?poem|sports scores?|movie trivia)\b", re.I
)


class Chat(Question):
    scope: Literal["tenant", "shared", "both"] = "tenant"


class Answer(BaseModel):
    status: Literal["answered", "not_found", "needs_clarification", "refused", "partial"]
    answer: str
    request_id: UUID
    model_version: str | None = None
    sources: list[Citation] = Field(default_factory=list)
    helper_calls: list[Result] = Field(default_factory=list)
    mode: Literal["calculator", "extractive", "model", "guard"]
    calculation: Calculation | None = Field(default=None, exclude=True)


def checked(db, user, reply):
    if reply.sources and not verify_quotes(db, user, reply.sources):
        return Answer(
            request_id=reply.request_id, status="not_found", answer=NO_EVIDENCE, mode="guard"
        )
    return reply


def calculator(request, db, user, *, spec=None, question=None):
    request_id = request.state.request_id
    rows = [
        TableRow.from_fields(p.fields, citation(p, name, digest))
        for p, name, digest in records(db, user, tables=True)
        if p.fields
    ]
    try:
        if spec is None:
            spec = parse_calculation(question, rows)
        defaults = request.app.state.settings.facility_regions
        result = calculate(spec, rows, default_region=defaults.get(str(user.tenant_id)))
    except CannotAnswer as exc:
        audit(db, request, user, f"calculation.{exc.status}")
        return Answer(
            status=exc.status,
            answer=str(exc),
            request_id=request_id,
            mode="calculator",
            calculation=spec,
        )
    reply = checked(
        db,
        user,
        Answer(
            status="answered",
            answer=result.answer,
            sources=result.sources,
            helper_calls=[result],
            calculation=spec,
            request_id=request_id,
            mode="calculator",
        ),
    )
    audit(db, request, user, f"calculation.{spec.operation}.{reply.status}")
    return reply


@router.post("/calculations")
def compute(body: Calculation, request: Request, db: DB, user: User) -> Answer:
    return calculator(request, db, user, spec=body)


def blocked(q):
    return bool(unsafe(q) or "<|" in q or PRIVATE.search(q) or OFF_TOPIC.search(q))


def grounded(body, request, db, user):
    q = body.question
    settings = request.app.state.settings
    request_id = request.state.request_id

    def stop(status="not_found", message=NO_EVIDENCE):
        return Answer(request_id=request_id, status=status, answer=message, mode="guard")

    if blocked(q):
        return stop(
            "refused",
            "I can help with authorized ESG information. Please ask a non-sensitive ESG question.",
        )
    if body.scope != "tenant" and not settings.enable_shared:
        raise HTTPException(403, "Shared library unavailable")
    if numeric_intent(q):
        if body.scope == "shared":
            return stop()
        return calculator(request, db, user, question=q)
    try:
        matches = retrieve(
            db,
            user,
            q,
            embeddings=settings.enable_embeddings,
            tenant=body.scope != "shared",
            prose=True,
            shared=body.scope != "tenant",
        )
    except (OSError, ValueError):
        raise HTTPException(503, "Source library unavailable") from None
    # Never feed untrusted table values to the prose path as a substitute for tools.
    numbers = set(re.findall(r"\b\d+\b", q))
    matches = [
        m
        for m in matches
        if m.row is None
        and not unsafe(m.quote)
        and "<|" not in m.quote
        and numbers <= set(re.findall(r"\b\d+\b", m.quote))
        and not TAG.search(m.quote)
    ]
    if not matches:
        return stop()
    model_version = None
    if settings.enable_inference:
        request.app.state.limits.check("preview", user.id, 10)
        try:
            result = respond(
                q,
                [Source("record", str(i), m.quote) for i, m in enumerate(matches, 1)],
                request.app.state.generate,
            )
        except (ValueError, RuntimeError, ImportError, OSError):
            result = None
        except HTTPException as exc:
            if exc.status_code != 503:
                raise
            result = None
        if result is not None:
            if result.status in ("not_found", "needs_clarification"):
                return stop(result.status, result.answer)
            if result.status == "candidate":
                model_version = "esg-sft-20261222-200057"
                matches = [matches[int(label[1:]) - 1] for label in result.citations]
                # Only accept a complete verbatim passage. Substring checks can lose negation.
                claim = TAG.sub("", result.answer).strip()
                if len(matches) == 1 and claim == matches[0].quote.strip():
                    return checked(
                        db,
                        user,
                        Answer(
                            request_id=request_id,
                            mode="model",
                            status="answered",
                            answer=f"{claim} [S1]",
                            sources=matches,
                            model_version=model_version,
                        ),
                    )
    # Degraded mode is explicitly evidence-only. Never return a failed model draft.
    answer = "Relevant source excerpts" + "".join(
        f"\n“{m.quote}” [S{i}]" for i, m in enumerate(matches, 1)
    )
    return checked(
        db,
        user,
        Answer(
            request_id=request_id,
            status="partial",
            mode="extractive",
            answer=answer,
            sources=matches,
            model_version=model_version,
        ),
    )


@router.post("/chat")
def chat(body: Chat, request: Request, db: DB, user: User) -> Answer:
    reply = grounded(body, request, db, user)
    audit(db, request, user, f"chat.{reply.mode}.{reply.status}")
    return reply


@router.post("/chat/stream", response_class=StreamingResponse)
def stream(body: Chat, request: Request, db: DB, user: User):
    return stream_answer(chat(body, request, db, user))


def stream_answer(reply):

    def events():
        for token in re.findall(r"\s*\S+\s*", reply.answer):
            yield f"event: token\ndata: {json.dumps(token)}\n\n"
        yield f"event: complete\ndata: {reply.model_dump_json()}\n\n"

    return StreamingResponse(events(), media_type="text/event-stream")
