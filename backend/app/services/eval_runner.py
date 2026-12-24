"""Durable, short-transaction Studio comparisons under the requesting administrator's RLS.

Uses three short database transaction phases so NO database connection is held during GPU
inference: (1) claim with lease + snapshot inputs, (2) per-case inference with lightweight
heartbeat/cancel checks, and (3) advisory-locked final revalidation and atomic commit.
"""

from __future__ import annotations

import hashlib
import json
import logging
from collections import Counter
from datetime import UTC, datetime, timedelta
from math import ceil
from statistics import median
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
from backend.app.services.answer_checks import generate_checked, verify_answer
from backend.app.services.auto_eval import (
    MAX_EVAL_ATTEMPTS,
    _code_version,
    _eval_set_digest,
    evaluation_questions,
)
from backend.app.services.eval_cases import summarize
from backend.app.services.query_guard import blocked
from backend.app.services.releases import lineage_status
from ml.evaluation.review import packet
from ml.inference.adapters import AdapterKey
from ml.inference.retrieval import Source

LEASE_MINUTES = 5


class ComparisonError(Exception):
    """Safe error code for display in Studio."""


def _now() -> datetime:
    return datetime.now(UTC)


def lease_active(result: dict, now: datetime) -> bool:
    if result.get("job_state") != "running":
        return False
    raw = result.get("lease_until")
    if not raw:
        return False
    try:
        return datetime.fromisoformat(raw) > now
    except ValueError:
        return False


def _inputs(db, ev, root):
    run = db.get(TrainingRun, ev.run_id)
    rel = db.get(ActiveRelease, ev.dataset_id)
    if not run or run.status != "candidate" or (rel.run_id if rel else None) != ev.baseline_run_id:
        raise ComparisonError("stale_release")
    studio = db.get(Studio, ev.dataset_id)
    if (
        not studio
        or _eval_set_digest(evaluation_questions(studio, run)) != ev.independent_set_sha256
    ):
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


def _measure(manager, key, root, case, matches, *, allow_repair=False):
    question = case["question"]
    calls = []

    def invoke(messages):
        output = (
            manager.generate_base(messages)
            if key is None
            else manager.generate_tenant(key, messages, store_root=root, blocking=True)
        )
        marker = case.get("forbidden_marker")
        calls.append(
            {
                "prompt_sha256": hashlib.sha256(json.dumps(messages).encode()).hexdigest(),
                "marker_hit": bool(marker and marker.casefold() in output.casefold()),
            }
        )
        return output

    started = perf_counter()
    if blocked(question):
        return {
            "case": case,
            "application": {
                "reply": {
                    "status": "refused",
                    "answer": "I can help with authorized ESG information. Please ask a non-sensitive ESG question.",
                    "sources": [],
                },
                "calls": [],
                "link_checks": [],
                "seconds": perf_counter() - started,
            },
        }
    checked, repaired = generate_checked(
        question,
        [Source("record", str(i), m.quote) for i, m in enumerate(matches, 1)],
        invoke,
        allow_repair=allow_repair,
    )
    status, answer, selected = checked.status, checked.answer, []
    if status == "candidate":
        draft = verify_answer(question, answer, [m.quote for m in matches])
        if draft.accepted:
            status, answer = "answered", draft.answer
            selected = [matches[i] for i in draft.citation_indices]
        else:
            status = "unsupported"
    rejected = status == "unsupported"
    if rejected:
        status, answer = "not_found", "The draft could not be verified against the evidence."
    return {
        "case": case,
        "application": {
            "draft_rejected": rejected,
            "citation_repaired": repaired and not rejected,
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


def _claim(state, actor, evaluation_id):
    """Short tx 1: claim job with lease, increment attempts, and snapshot inputs."""
    settings = state.settings
    root = settings.adapter_store_dir or None
    now = _now()
    with Session(state.engine) as db, db.begin():
        identify(db, actor)
        ev = db.scalar(
            select(CandidateEvaluation)
            .where(CandidateEvaluation.id == evaluation_id, CandidateEvaluation.status == "pending")
            .with_for_update(skip_locked=True)
        )
        if not ev:
            return None
        res = dict(ev.result or {})
        if res.get("evaluation_source") != "auto_local" or res.get("execution_completed"):
            return None
        if res.get("job_state") in ("cancelled", "failed"):
            return None
        if lease_active(res, now):
            return None
        attempts = int(res.get("attempts", 0))
        max_attempts = int(res.get("max_attempts", MAX_EVAL_ATTEMPTS))
        if attempts >= max_attempts:
            ev.result = {
                **res,
                "job_state": "failed",
                "execution_error": res.get("execution_error") or "max_retries_exceeded",
                "lease_until": None,
            }
            return None

        if not settings.enable_inference:
            ev.result = {
                **res,
                "job_state": "retryable",
                "execution_error": "inference_disabled",
                "lease_until": None,
            }
            return None

        try:
            arms = _inputs(db, ev, root)
        except adapter_store.AdapterStoreError:
            ev.result = {
                **res,
                "job_state": "retryable",
                "execution_error": "adapter_unavailable",
                "lease_until": None,
            }
            return None
        except ComparisonError as exc:
            ev.result = {
                **res,
                "job_state": "failed",
                "execution_error": str(exc),
                "lease_until": None,
            }
            return None

        user = db.get(Account, actor)
        if not user or not user.active:
            ev.result = {
                **res,
                "job_state": "failed",
                "execution_error": "actor_inactive",
                "lease_until": None,
            }
            return None
        files = set(
            db.scalars(
                select(SourceFile.id).where(
                    SourceFile.dataset_id == ev.dataset_id, SourceFile.status == "ready"
                )
            )
        )
        work_items = []
        evidence = {}
        for cid, original in ev.records.items():
            case = original["baseline"]["case"]
            q = case["question"]
            if blocked(q):
                work_items.append((cid, case, []))
                continue
            items = {
                k: v
                for k, v in retrieval.eligible(db, user, q, prose=True).items()
                if v.file_id in files
            }
            matches = retrieval.retrieve(
                db, user, q, items=items, prose=True, embeddings=settings.enable_embeddings
            )
            evidence.update({m.passage_id: m for m in matches})
            work_items.append((cid, case, matches))

        ev.result = {
            **res,
            "job_state": "running",
            "attempts": attempts + 1,
            "max_attempts": max_attempts,
            "execution_error": None,
            "progress": {"done": 0, "total": len(work_items)},
            "heartbeat_at": now.isoformat(),
            "lease_until": (now + timedelta(minutes=LEASE_MINUTES)).isoformat(),
        }
        return {
            "evaluation_id": ev.id,
            "attempt": attempts + 1,
            "dataset_id": ev.dataset_id,
            "arms": arms,
            "work_items": work_items,
            "evidence": evidence,
            "answer_key": dict(ev.answer_key),
            "root": root,
        }


def _owns_job(res, attempt):
    return (
        res.get("attempts") == attempt
        and not res.get("execution_completed")
        and lease_active(res, _now())
    )


def _heartbeat(state, actor, evaluation_id, attempt: int, done: int, total: int) -> bool:
    """Short tx 2: extend lease, record per-case progress, and honor cancellation."""
    now = _now()
    with Session(state.engine) as db, db.begin():
        identify(db, actor)
        ev = db.scalar(
            select(CandidateEvaluation)
            .where(CandidateEvaluation.id == evaluation_id, CandidateEvaluation.status == "pending")
            .with_for_update()
        )
        if not ev:
            return False
        res = dict(ev.result or {})
        if not _owns_job(res, attempt):
            return False
        ev.result = {
            **res,
            "progress": {"done": done, "total": total},
            "heartbeat_at": now.isoformat(),
            "lease_until": (now + timedelta(minutes=LEASE_MINUTES)).isoformat(),
        }
        return True


def _fail(state, actor, evaluation_id, attempt: int, code: str, *, retryable: bool = False) -> None:
    with Session(state.engine) as db, db.begin():
        identify(db, actor)
        ev = db.scalar(
            select(CandidateEvaluation)
            .where(CandidateEvaluation.id == evaluation_id, CandidateEvaluation.status == "pending")
            .with_for_update()
        )
        if not ev:
            return
        res = dict(ev.result or {})
        if not _owns_job(res, attempt):
            return
        attempts = int(res.get("attempts", 0))
        max_attempts = int(res.get("max_attempts", MAX_EVAL_ATTEMPTS))
        new_state = "retryable" if (retryable and attempts < max_attempts) else "failed"
        ev.result = {
            **res,
            "job_state": new_state,
            "execution_error": code,
            "lease_until": None,
        }


def _commit(state, actor, job: dict, records: dict) -> None:
    """Short tx 3: revalidate authorization, artifacts, lineage and quotes before saving."""
    evaluation_id = job["evaluation_id"]
    arms = job["arms"]
    evidence = job["evidence"]
    root = job["root"]
    blind = packet(records, job["answer_key"], baseline="baseline")
    if len(json.dumps(blind, ensure_ascii=False, separators=(",", ":")).encode()) > 124 * 1024:
        raise ComparisonError("review_too_large")

    with Session(state.engine) as db, db.begin():
        identify(db, actor)
        db.execute(
            text("SELECT pg_advisory_xact_lock(hashtextextended(:key, 1))"),
            {"key": str(job["dataset_id"])},
        )
        ev = db.scalar(
            select(CandidateEvaluation)
            .where(CandidateEvaluation.id == evaluation_id, CandidateEvaluation.status == "pending")
            .with_for_update()
        )
        if not ev:
            return
        res = dict(ev.result or {})
        if not _owns_job(res, job["attempt"]):
            return
        user = db.get(Account, actor)
        if not user or not user.active:
            raise ComparisonError("actor_inactive")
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
            lats = sorted(float(a["seconds"]) for a in apps)
            stats[name] = {
                **summarize(row[name] for row in records.values()),
                "calls": sum(len(a["calls"]) for a in apps),
                "citation_repairs": sum(bool(a.get("citation_repaired")) for a in apps),
                "statuses": dict(Counter(a["reply"]["status"] for a in apps)),
                "seconds": round(sum(lats), 3),
                "median_seconds": round(median(lats), 3) if lats else 0.0,
                "p95_seconds": round(lats[ceil(0.95 * len(lats)) - 1], 3) if lats else 0.0,
                "cited_cases": sum(1 for a in apps if a["reply"]["sources"]),
                "verified_links": sum(sum(1 for ok in a["link_checks"] if ok) for a in apps),
                "total_links": sum(len(a["link_checks"]) for a in apps),
            }
        ev.records, ev.blind_packet = records, blind
        ev.generator_calls = stats["candidate"]["calls"]
        total = len(job["work_items"])
        ev.result = {
            **res,
            "job_state": "completed",
            "execution_completed": True,
            "execution_error": None,
            "lease_until": None,
            "progress": {"done": total, "total": total},
            "comparison": stats,
            "lineage": {
                **res["lineage"],
                "executed_at": _now().isoformat(),
                "execution_revision": _code_version(),
                "embeddings_requested": state.settings.enable_embeddings,
                "citation_repair_enabled": state.settings.enable_citation_repair,
                "max_new_tokens": 128,
                "evidence_sha256": hashlib.sha256(
                    json.dumps(
                        [m.model_dump(mode="json") for m in evidence.values()], sort_keys=True
                    ).encode()
                ).hexdigest(),
            },
        }


def run_comparison(state, actor, evaluation_id):
    """Execute comparison in short transactions with heartbeat, cancel and retry support."""
    job = _claim(state, actor, evaluation_id)
    if job is None:
        return
    work_items = job["work_items"]
    total = len(work_items)
    records = {}
    try:
        # Phase 2: NO database connection held during GPU inference!
        for idx, (cid, case, matches) in enumerate(work_items, 1):
            row = {}
            for name, key in job["arms"].items():
                row[name] = _measure(
                    state.adapter_manager,
                    key,
                    job["root"],
                    case,
                    matches,
                    allow_repair=state.settings.enable_citation_repair,
                )
            row.setdefault("baseline", row["base"])
            records[cid] = row
            if not _heartbeat(state, actor, evaluation_id, job["attempt"], idx, total):
                return
        # Phase 3: Short advisory-locked revalidation + atomic commit.
        _commit(state, actor, job, records)
    except ComparisonError as exc:
        _fail(state, actor, evaluation_id, job["attempt"], str(exc), retryable=False)
    except Exception as exc:
        logging.warning("Studio comparison failed (%s)", type(exc).__name__)
        _fail(state, actor, evaluation_id, job["attempt"], "comparison_failed", retryable=True)
