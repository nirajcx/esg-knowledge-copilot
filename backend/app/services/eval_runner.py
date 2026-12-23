"""Local, inference-only Studio comparisons under the requesting administrator's RLS identity."""

import hashlib
import json
import logging
from collections import Counter
from datetime import UTC, datetime
from time import perf_counter

from sqlalchemy import select, text
from sqlalchemy.orm import Session

from backend.app.api.auth import identify
from backend.app.db.models import (
    Account,
    ActiveRelease,
    CandidateEvaluation,
    SourceFile,
    Studio,
    TrainingRun,
)
from backend.app.services import adapter_store, retrieval
from backend.app.services.auto_eval import _code_version, _eval_set_digest
from backend.app.services.evidence import verify_grounded_draft
from backend.app.services.releases import lineage_status
from ml.evaluation.review import packet
from ml.inference.adapters import AdapterKey
from ml.inference.local import respond
from ml.inference.retrieval import Source


class ComparisonError(Exception):
    """Safe error code for display in Studio."""


def _inputs(db, ev, root):
    run = db.get(TrainingRun, ev.run_id)
    rel = db.get(ActiveRelease, ev.dataset_id)
    if not run or run.status != "candidate" or (rel.run_id if rel else None) != ev.baseline_run_id:
        raise ComparisonError("stale_release")
    studio = db.get(Studio, ev.dataset_id)
    if not studio or _eval_set_digest(studio.reserved) != ev.independent_set_sha256:
        raise ComparisonError("changed_questions")
    arms = {"base": None}
    if ev.baseline_run_id:
        baseline = db.get(TrainingRun, ev.baseline_run_id)
        if not baseline or baseline.status != "published":
            raise ComparisonError("stale_release")
        arms["baseline"] = baseline
    arms["candidate"] = run
    for name, version in arms.items():
        if version is None:
            continue
        if not lineage_status(db, version)["intact"]:
            raise ComparisonError("changed_sources")
        digest = version.report["adapter_sha256"]
        if digest != ev.result["lineage"][name + "_adapter_sha256"]:
            raise ComparisonError("changed_adapter")
        adapter_store.verify_stored_adapter(
            tenant_id=ev.tenant_id,
            dataset_id=ev.dataset_id,
            run_id=version.id,
            expected_sha256=digest,
            root=root,
        )
        arms[name] = AdapterKey(str(ev.tenant_id), str(ev.dataset_id), str(version.id), digest)
    return arms


def _measure(manager, key, root, question, matches):
    calls = []

    def invoke(messages):
        output = (
            manager.generate_base(messages)
            if key is None
            else manager.generate_tenant(key, messages, store_root=root, blocking=True)
        )
        calls.append({"prompt_sha256": hashlib.sha256(json.dumps(messages).encode()).hexdigest()})
        return output

    started = perf_counter()
    checked = respond(
        question, [Source("record", str(i), m.quote) for i, m in enumerate(matches, 1)], invoke
    )
    status, answer, selected = checked.status, checked.answer, []
    if status == "candidate":
        draft = verify_grounded_draft(answer, [m.quote for m in matches])
        if draft.accepted:
            status, answer = "answered", draft.answer
            selected = [matches[i] for i in draft.citation_indices]
        else:
            status = "unsupported"
    if status == "unsupported":
        status, answer = "not_found", "The draft could not be verified against the evidence."
    return {
        "case": {"question": question, "expected_status": "answered"},
        "application": {
            "reply": {
                "status": status,
                "answer": answer,
                "sources": [s.model_dump(mode="json") for s in selected],
            },
            "calls": calls,
            "link_checks": [],
            "seconds": perf_counter() - started,
        },
    }


def _execute(db, state, actor, ev):
    settings = state.settings
    if not settings.enable_inference:
        raise ComparisonError("inference_disabled")
    root = settings.adapter_store_dir or None
    arms = _inputs(db, ev, root)
    user = db.get(Account, actor)
    files = set(
        db.scalars(
            select(SourceFile.id).where(
                SourceFile.dataset_id == ev.dataset_id, SourceFile.status == "ready"
            )
        )
    )
    records, evidence = {}, {}
    for cid, original in ev.records.items():
        q = original["baseline"]["case"]["question"]
        items = {
            k: v
            for k, v in retrieval.eligible(db, user, q, prose=True).items()
            if v.file_id in files
        }
        matches = retrieval.retrieve(
            db, user, q, items=items, prose=True, embeddings=settings.enable_embeddings
        )
        evidence.update({m.passage_id: m for m in matches})
        row = {}
        for name, key in arms.items():
            row[name] = _measure(state.adapter_manager, key, root, q, matches)
            row[name]["case"]["id"] = cid
        row.setdefault("baseline", row["base"])
        records[cid] = row
    blind = packet(records, ev.answer_key, baseline="baseline")
    if len(json.dumps(blind, ensure_ascii=False, separators=(",", ":")).encode()) > 124 * 1024:
        raise ComparisonError("review_too_large")
    # Serialize the short write with publication and deletion, never the GPU work.
    db.execute(
        text("SELECT pg_advisory_xact_lock(hashtextextended(:key, 1))"), {"key": str(ev.dataset_id)}
    )
    db.expire_all()
    if _inputs(db, ev, root) != arms or (
        evidence and not retrieval.verify_quotes(db, user, list(evidence.values()))
    ):
        raise ComparisonError("changed_sources")
    verified_ids = {str(key) for key in evidence}
    for row in records.values():
        for record in row.values():
            app = record["application"]
            app["link_checks"] = [
                source["passage_id"] in verified_ids for source in app["reply"]["sources"]
            ]
            if not all(app["link_checks"]):
                raise ComparisonError("unverified_source")
    stats = {}
    for name in arms:
        apps = [row[name]["application"] for row in records.values()]
        stats[name] = {
            "calls": sum(len(a["calls"]) for a in apps),
            "statuses": dict(Counter(a["reply"]["status"] for a in apps)),
            "seconds": round(sum(a["seconds"] for a in apps), 3),
        }
    ev.records, ev.blind_packet = records, blind
    ev.generator_calls = stats["candidate"]["calls"]
    ev.result = {
        **ev.result,
        "execution_completed": True,
        "execution_error": None,
        "comparison": stats,
        "lineage": {
            **ev.result["lineage"],
            "executed_at": datetime.now(UTC).isoformat(),
            "execution_revision": _code_version(),
            "embeddings_requested": settings.enable_embeddings,
            "max_new_tokens": 128,
            "evidence_sha256": hashlib.sha256(
                json.dumps(
                    [m.model_dump(mode="json") for m in evidence.values()], sort_keys=True
                ).encode()
            ).hexdigest(),
        },
    }


def run_comparison(state, actor, evaluation_id):
    """Claim once across processes. A crash rolls back and leaves a retryable job."""
    with Session(state.engine) as db, db.begin():
        identify(db, actor)
        ev = db.scalar(
            select(CandidateEvaluation)
            .where(CandidateEvaluation.id == evaluation_id, CandidateEvaluation.status == "pending")
            .with_for_update(skip_locked=True)
        )
        if (
            not ev
            or (ev.result or {}).get("evaluation_source") != "auto_local"
            or ev.result.get("execution_completed")
        ):
            return
        try:
            with db.begin_nested():
                _execute(db, state, actor, ev)
                db.flush()
        except Exception as exc:
            code = str(exc) if isinstance(exc, ComparisonError) else "comparison_failed"
            logging.warning("Studio comparison failed (%s)", type(exc).__name__)
            ev.result = {**ev.result, "execution_error": code}
