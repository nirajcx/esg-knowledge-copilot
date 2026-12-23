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
from backend.app.services.estimates import estimate_request, join_estimate, missing_evidence
from backend.app.services.evidence import TAG
from backend.app.services.facts import ConflictingFacts, direct_fact
from backend.app.services.policy_answers import compliance_summary, historical_rule, policy_answer
from backend.app.services.questions import numeric_intent, parse_calculation
from backend.app.services.relations import domain_answer
from backend.app.services.releases import active_release_labels
from backend.app.services.retrieval import (
    Citation,
    citation,
    eligible,
    records,
    retrieve,
    verify_quotes,
)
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
    active_adapter: str | None = None
    sources: list[Citation] = Field(default_factory=list)
    helper_calls: list[Result] = Field(default_factory=list)
    mode: Literal["calculator", "extractive", "model", "guard"]
    calculation: Calculation | None = Field(default=None, exclude=True)


def attach_release(db, user, scope, reply):
    """Surface active published adapter metadata without misattributing extractive answers."""
    if scope != "shared":
        labels = [r["label"] for r in active_release_labels(db, user) if r.get("label")]
        if labels:
            reply.active_adapter = ", ".join(labels)
    return reply


def checked(db, user, reply):
    if reply.sources and not verify_quotes(db, user, reply.sources):
        return Answer(
            request_id=reply.request_id, status="not_found", answer=NO_EVIDENCE, mode="guard"
        )
    return reply


def table_rows(db, user):
    return [
        TableRow.from_fields(p.fields, citation(p, name, digest))
        for p, name, digest in records(db, user, tables=True)
        if p.fields
    ]


def calculator(request, db, user, *, spec=None, question=None):
    request_id = request.state.request_id
    rows = table_rows(db, user)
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
    culinary = re.search(r"\b(?:recipe|recipes|cooking instructions)\b", q, re.I) and not re.search(
        r"\b(?:emissions?|waste|carbon|energy|water|sustainability|esg|footprint)\b", q, re.I
    )
    return bool(unsafe(q) or "<|" in q or PRIVATE.search(q) or OFF_TOPIC.search(q) or culinary)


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
        match = estimate_request(q)
        if match and body.scope != "shared":
            # Facility identifiers belong to the row clause. Only require numbers
            # from the deadline clause to appear in the tenant policy.
            deadline = re.split(r"\s+and\s+", q, flags=re.I)[1]
            policies = eligible(db, user, deadline, prose=True)
            combined = join_estimate(match, table_rows(db, user), policies.values())
            if combined:
                answer, result, source = combined
                return checked(
                    db,
                    user,
                    Answer(
                        request_id=request_id,
                        mode="calculator",
                        status="answered",
                        answer=answer,
                        sources=[*result.sources, source],
                        helper_calls=[result],
                    ),
                )
        items = eligible(
            db, user, q, tenant=body.scope != "shared", shared=body.scope != "tenant", prose=True
        )
        supported = None
        if body.scope != "shared":
            # Validate date arguments and scope qualifiers in their own clauses.
            # The general retrieval path still requires every requested number.
            policies = items
            historical = re.search(r"\b(?:recalculate|restate|revise)\b", q, re.I)
            if (historical or re.search(r"\b(?:baseline|scope)\b", q, re.I)) and re.search(
                r"\d", q
            ):
                policies = eligible(db, user, "", prose=True)
            if historical:
                supported = historical_rule(q, policies.values(), table_rows(db, user))
            supported = supported or policy_answer(q, policies.values())
        supported = (
            supported or missing_evidence(q, items.values()) or domain_answer(q, items.values())
        )
        if not supported:
            fact = direct_fact(q, items.values())
            if fact:
                text, source = fact
                supported = (f"{text} [S1]", [source])
        if supported:
            answer, sources = supported
            return checked(
                db,
                user,
                Answer(
                    request_id=request_id,
                    mode="extractive",
                    status="answered",
                    answer=answer,
                    sources=sources,
                ),
            )
        summary = compliance_summary(q, items.values())
        if summary:
            answer, sources = summary
            return checked(
                db,
                user,
                Answer(
                    request_id=request_id,
                    mode="extractive",
                    status="partial",
                    answer=answer,
                    sources=sources,
                ),
            )
        matches = retrieve(
            db,
            user,
            q,
            items=items,
            embeddings=settings.enable_embeddings,
            tenant=body.scope != "shared",
            prose=True,
            shared=body.scope != "tenant",
        )
    except CannotAnswer as exc:
        return stop(exc.status, str(exc))
    except ConflictingFacts:
        return stop(
            "needs_clarification",
            "Multiple source statements match. Specify the document or version.",
        )
    except (OSError, ValueError):
        raise HTTPException(503, "Source library unavailable") from None
    if not matches:
        return stop()
    # A year mentioned in prose is not verified reporting-year metadata.
    # Keep matching excerpts available without sending undated sources to the model.
    if settings.enable_inference and not re.search(r"\b(?:19|20)\d{2}\b", q):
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
                selected = [matches[int(label[1:]) - 1] for label in result.citations]
                # Only accept a complete verbatim passage. Substring checks can lose negation.
                claim = TAG.sub("", result.answer).strip()
                if len(selected) == 1 and claim == selected[0].quote.strip():
                    return checked(
                        db,
                        user,
                        Answer(
                            request_id=request_id,
                            mode="model",
                            status="answered",
                            answer=f"{claim} [S1]",
                            sources=selected,
                            model_version="esg-sft-20261222-200057",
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
        ),
    )


@router.post("/chat")
def chat(body: Chat, request: Request, db: DB, user: User) -> Answer:
    reply = attach_release(db, user, body.scope, grounded(body, request, db, user))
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
