"""Grounded responses. Verify every source before emitting any text."""

import json
import re
from time import perf_counter
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy import insert, literal, select

from backend.app.api.auth import DB, User, audit
from backend.app.api.search import Question
from backend.app.db.models import Account, ChatUsageEvent, Passage, SourceFile
from backend.app.services.answer_checks import (
    _GASES,
    _NAMED_SITE,
    _requested_fact_missing,
    generate_checked,
    synthesize_clauses,
    verify_answer,
)
from backend.app.services.calculations import Calculation, CannotAnswer, Result, TableRow, calculate
from backend.app.services.estimates import estimate_request, join_estimate, missing_evidence
from backend.app.services.facts import ConflictingFacts, direct_fact, prose_grid_factor
from backend.app.services.policy_answers import compliance_summary, historical_rule, policy_answer
from backend.app.services.query_guard import blocked
from backend.app.services.questions import AMOUNT, numeric_intent, parse_calculation
from backend.app.services.relations import domain_answer
from backend.app.services.releases import active_release_labels
from backend.app.services.retrieval import (
    Citation,
    authorized,
    citation,
    eligible,
    records,
    retrieve,
    split_clauses,
    verify_quotes,
)
from ml.inference.adapters import (
    SHARED_MODEL_VERSION,
    AdapterKey,
    AdapterUnavailableError,
    ModelBusyError,
)
from ml.inference.retrieval import Source

router = APIRouter(prefix="/api", tags=["copilot"])
NO_EVIDENCE = "I could not find this in the trained data."


class Chat(Question):
    scope: Literal["tenant", "shared", "both"] = "tenant"
    model: str | None = Field(default=None, max_length=80)


class Answer(BaseModel):
    status: Literal["answered", "not_found", "needs_clarification", "refused", "partial"]
    answer: str
    request_id: UUID
    model_version: str | None = None
    used_generator: bool = False
    citation_repaired: bool = False
    active_adapter: str | None = None
    serving_mode: Literal[
        "tenant_adapter",
        "shared_model",
        "extractive_only",
        "calculator",
        "guard",
        "fallback_extractive",
    ] = "extractive_only"
    selected_model: str | None = None
    fallback_reason: str | None = None
    sources: list[Citation] = Field(default_factory=list)
    helper_calls: list[Result] = Field(default_factory=list)
    mode: Literal["calculator", "extractive", "model", "guard"]
    calculation: Calculation | None = Field(default=None, exclude=True)


def _normalize_model(model: str | None) -> str:
    if not model or model == "auto":
        return "auto"
    if model in ("shared", "retrieval_only"):
        return model
    if model.startswith("tenant:"):
        try:
            UUID(model[7:])
            return model
        except ValueError:
            pass
    raise HTTPException(422, "Invalid model selection")


def _resolve_model(db, user, scope: str, model_choice: str, *, store_root=None) -> dict | None:
    """Resolve and authorize a requested model selection. Never grants unauthorized access."""
    if model_choice == "retrieval_only":
        return {"kind": "retrieval_only"}
    if model_choice == "shared":
        return {"kind": "shared", "label": SHARED_MODEL_VERSION}
    if model_choice.startswith("tenant:"):
        target_run_id = model_choice[7:]
        releases = active_release_labels(db, user, store_root=store_root)
        match = next((r for r in releases if r.get("run_id") == target_run_id), None)
        if match is None:
            raise HTTPException(404, "Selected model version not found or not authorized")
        return {"kind": "tenant_adapter", "release": match}
    # auto: prefer authorized published tenant release when available for tenant/both scope
    if scope != "shared":
        releases = active_release_labels(db, user, store_root=store_root)
        if len(releases) == 1:
            return {"kind": "tenant_adapter", "release": releases[0]}
        if len(releases) > 1:
            return {"kind": "tenant_candidates", "releases": releases}
    return {"kind": "shared", "label": SHARED_MODEL_VERSION}


def _select_candidate_release(
    db, user, releases: list[dict], matches: list[Citation]
) -> dict | None:
    """When multiple datasets have active releases, pick the one matching retrieved evidence."""
    source_ids = [m.file_id for m in matches if not m.shared and m.file_id]
    if source_ids:
        ds_ids = set(
            str(d)
            for d in db.scalars(
                select(SourceFile.dataset_id).where(
                    SourceFile.id.in_(source_ids), SourceFile.tenant_id == user.tenant_id
                )
            ).all()
        )
        for rel in releases:
            if rel["dataset_id"] in ds_ids:
                return rel
    return None


def attach_release(db, user, scope, reply, *, store_root=None):
    """Surface active published adapter metadata without misattributing extractive answers."""
    if scope != "shared":
        labels = [
            r["label"]
            for r in active_release_labels(db, user, store_root=store_root)
            if r.get("label")
        ]
        if labels:
            reply.active_adapter = ", ".join(labels)
    return reply


def checked(db, user, reply):
    if reply.sources and not verify_quotes(db, user, reply.sources):
        return Answer(
            request_id=reply.request_id,
            status="not_found",
            answer=NO_EVIDENCE,
            mode="guard",
            serving_mode="guard",
            selected_model=reply.selected_model,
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
            serving_mode="calculator",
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
            serving_mode="calculator",
        ),
    )
    audit(db, request, user, f"calculation.{spec.operation}.{reply.status}")
    return reply


@router.post("/calculations")
def compute(body: Calculation, request: Request, db: DB, user: User) -> Answer:
    return calculator(request, db, user, spec=body)


_CALC_VERB_RE = re.compile(r"^(?:please )?(?:calculate|compute)\b", re.I)
_NON_TABLE_PROSE_CUE_RE = re.compile(
    r"\b(?:location|market)[- ]based\b|\b(?:propane|natural gas|cng|coal|biomass|wood|steam|"
    r"chilled water|refrigerant|biogenic)\b",
    re.I,
)


def _prose_factor_fallback_eligible(question: str, has_table_rows: bool) -> bool:
    """Allow prose fallback when a tenant has no structured CSV rows and the prompt specifies concrete constraints."""
    if has_table_rows or _CALC_VERB_RE.search(question.strip()) or AMOUNT.search(question):
        return False
    return bool(
        re.search(r"\b(?:19|20)\d{2}\b", question)
        or _NAMED_SITE.search(question)
        or _NON_TABLE_PROSE_CUE_RE.search(question)
        or any(gas.search(question.lower()) for gas in _GASES)
    )


def grounded(body, request, db, user):
    q = body.question
    settings = request.app.state.settings
    store_root = getattr(settings, "adapter_store_dir", "") or None
    request_id = request.state.request_id
    selected_model = _normalize_model(body.model)
    resolved_target = _resolve_model(db, user, body.scope, selected_model, store_root=store_root)

    def stop(status="not_found", message=NO_EVIDENCE):
        return Answer(
            request_id=request_id,
            status=status,
            answer=message,
            mode="guard",
            serving_mode="guard",
            selected_model=selected_model,
        )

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
        calc_reply = calculator(request, db, user, question=q)
        calc_reply.selected_model = selected_model
        if calc_reply.status != "needs_clarification":
            return calc_reply
        has_rows = (
            db.scalar(select(Passage.id).where(authorized(user), Passage.row.is_not(None)).limit(1))
            is not None
        )
        if not _prose_factor_fallback_eligible(q, has_rows):
            return calc_reply
        prose_calc_fallback = calc_reply
    else:
        prose_calc_fallback = None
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
                        serving_mode="calculator",
                        selected_model=selected_model,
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
        if not supported and prose_calc_fallback is not None:
            factor_fact = prose_grid_factor(q, items.values())
            if factor_fact:
                text, source = factor_fact
                supported = (f"{text} [S1]", [source])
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
                    serving_mode="extractive_only",
                    selected_model=selected_model,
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
                    serving_mode="extractive_only",
                    selected_model=selected_model,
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
        return (
            prose_calc_fallback
            if prose_calc_fallback is not None
            and not re.search(r"\b(?:19|20)\d{2}\b", q)
            and not any(gas.search(q.lower()) for gas in _GASES)
            else stop()
        )
    fallback_reason: str | None = None
    # A year mentioned in prose is not verified reporting-year metadata.
    # Keep matching excerpts available without sending undated sources to the model.
    if (
        resolved_target
        and resolved_target["kind"] != "retrieval_only"
        and settings.enable_inference
        and not re.search(r"\b(?:19|20)\d{2}\b", q)
    ):
        request.app.state.limits.check("preview", user.id, 10)
        target_release = None
        if resolved_target["kind"] == "tenant_adapter":
            target_release = resolved_target["release"]
        elif resolved_target["kind"] == "tenant_candidates":
            target_release = _select_candidate_release(
                db, user, resolved_target["releases"], matches
            )
            if target_release is None:
                fallback_reason = "no_matching_dataset"
        adapter_key = None
        served_version = SHARED_MODEL_VERSION
        served_mode: Literal["tenant_adapter", "shared_model"] = "shared_model"
        if target_release is not None:
            meta = target_release.get("release_meta") or {}
            adapter_key = AdapterKey(
                tenant_id=str(user.tenant_id),
                dataset_id=target_release["dataset_id"],
                run_id=target_release["run_id"],
                adapter_sha256=meta.get("adapter_sha256", ""),
            )
            served_version = target_release["label"]
            served_mode = "tenant_adapter"

        def _invoke(messages):
            if adapter_key is not None:
                manager = request.app.state.adapter_manager
                draft = manager.generate_tenant(adapter_key, messages, store_root=store_root)
            else:
                draft = request.app.state.generate(messages)
            request.state.generated_draft = True
            return draft

        result = None
        try:
            result, repaired = generate_checked(
                q,
                [Source("record", str(i), m.quote) for i, m in enumerate(matches, 1)],
                _invoke,
                allow_repair=settings.enable_citation_repair,
            )
        except AdapterUnavailableError as exc:
            fallback_reason = exc.code
        except ModelBusyError:
            fallback_reason = "model_busy"
        except (ValueError, RuntimeError, ImportError, OSError):
            fallback_reason = "inference_unavailable"
        except HTTPException as exc:
            if exc.status_code != 503:
                raise
            fallback_reason = "model_busy"
        if result is not None:
            if result.status in ("not_found", "needs_clarification"):
                return stop(result.status, result.answer)
            if result.status == "candidate":
                verified = verify_answer(q, result.answer, [m.quote for m in matches])
                if verified.accepted:
                    selected = [matches[i] for i in verified.citation_indices]
                    return checked(
                        db,
                        user,
                        Answer(
                            request_id=request_id,
                            mode="model",
                            serving_mode=served_mode,
                            selected_model=selected_model,
                            status="answered",
                            answer=verified.answer,
                            sources=selected,
                            model_version=served_version,
                            citation_repaired=repaired,
                        ),
                    )
                fallback_reason = verified.reason
            else:
                fallback_reason = result.reason or "draft_unverified"
    elif (
        resolved_target
        and resolved_target["kind"] == "tenant_adapter"
        and not settings.enable_inference
    ):
        fallback_reason = "inference_disabled"
    # Degraded/extractive mode stays strictly separate from model generation.
    # For multi-clause questions, surface exact verified clause sentences when
    # unambiguous (honestly partial if any clause lacks verified support).
    # Single-clause rejected drafts and generic policy excerpts stay 'partial'
    # so users never mistake a fallback quote for an approved model answer.
    quotes = [m.quote for m in matches]
    clauses = split_clauses(q)
    synth = synthesize_clauses(q, quotes)
    if synth.accepted:
        selected = [matches[i] for i in synth.citation_indices]
        return checked(
            db,
            user,
            Answer(
                request_id=request_id,
                status="answered",
                mode="extractive",
                serving_mode="fallback_extractive" if fallback_reason else "extractive_only",
                selected_model=selected_model,
                fallback_reason=fallback_reason,
                answer=synth.answer,
                sources=selected,
            ),
        )
    if synth.reason == "partial_clause_support" and synth.answer:
        selected = [matches[i] for i in synth.citation_indices]
        return checked(
            db,
            user,
            Answer(
                request_id=request_id,
                status="partial",
                mode="extractive",
                serving_mode="fallback_extractive" if fallback_reason else "extractive_only",
                selected_model=selected_model,
                fallback_reason=fallback_reason,
                answer=f"Partial verified evidence (remaining clause unsupported): {synth.answer}",
                sources=selected,
            ),
        )
    # Single-clause hits that fail explicit site/year/gas/currency/unit constraints
    # across every excerpt must return not_found rather than misleading partial quotes.
    if len(clauses) == 1 and all(_requested_fact_missing(q, m.quote) for m in matches):
        return stop()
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
            serving_mode="fallback_extractive" if fallback_reason else "extractive_only",
            selected_model=selected_model,
            fallback_reason=fallback_reason,
            answer=answer,
            sources=matches,
        ),
    )


def run_chat(body: Chat, request: Request, db: DB, user: User) -> Answer:
    """Internal chat execution without recording a standalone telemetry row."""
    store_root = getattr(request.app.state.settings, "adapter_store_dir", "") or None
    reply = attach_release(
        db, user, body.scope, grounded(body, request, db, user), store_root=store_root
    )
    reply.used_generator = getattr(request.state, "generated_draft", False)
    audit(db, request, user, f"chat.{reply.mode}.{reply.serving_mode}.{reply.status}")
    return reply


def record_usage(db: DB, user: User, reply: Answer, latency_ms: int) -> None:
    """Record scalar-only telemetry (zero prompt, answer, or source text)."""
    used_gen = bool(
        reply.used_generator
        or reply.model_version
        or (reply.serving_mode or "") in ("shared_model", "tenant_adapter", "lora_on_demand")
    )
    # Use the same statement snapshot as the RLS check. Revocation during
    # generation must not turn a safe empty response into a failed INSERT.
    db.execute(
        insert(ChatUsageEvent.__table__).from_select(
            ["tenant_id", "user_id", "status", "serving_mode", "used_generator", "latency_ms"],
            select(
                Account.tenant_id,
                Account.id,
                literal(reply.status),
                literal(reply.serving_mode or reply.mode),
                literal(used_gen),
                literal(max(0, latency_ms)),
            ).where(
                Account.tenant_id == user.tenant_id, Account.id == user.id, Account.active.is_(True)
            ),
        )
    )


@router.post("/chat")
def chat(body: Chat, request: Request, db: DB, user: User) -> Answer:
    started = perf_counter()
    reply = run_chat(body, request, db, user)
    record_usage(db, user, reply, round((perf_counter() - started) * 1000))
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
