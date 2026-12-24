"""Automatic local candidate evaluation job creation with immutable provenance.

Creates a blinded A/B evaluation record against the current active release (or explicit
first-publication baseline) when a candidate run completes registration. Never invents
human grades and never exposes answer keys or arm identities to grading endpoints.
"""

from __future__ import annotations

import hashlib
import json
import platform
import secrets
import subprocess
from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import select

from backend.app.db.models import ActiveRelease, CandidateEvaluation, TrainingRun
from backend.app.services import adapter_store
from backend.app.services import studio as studio_service
from backend.app.services.eval_cases import EVAL_CATEGORIES as EVAL_CATEGORIES
from ml.data_preparation.sft import MODEL, REVISION
from ml.evaluation.review import packet
from ml.inference.adapters import SHARED_MODEL_VERSION

MAX_EVAL_ATTEMPTS = 3


def _code_version() -> str:
    try:
        out = subprocess.check_output(
            ["git", "rev-parse", "--short", "HEAD"],
            stderr=subprocess.DEVNULL,
            timeout=2,
            text=True,
        ).strip()
        return out or "unknown"
    except (OSError, subprocess.SubprocessError):
        return "unknown"


def _eval_set_digest(questions: list[str | dict]) -> str:
    payload = json.dumps(
        sorted(questions, key=lambda q: q if isinstance(q, str) else q["question"]),
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
    ).encode()
    return hashlib.sha256(payload).hexdigest()


def evaluation_questions(studio, run):
    """Combine the locked manual set with only this candidate's frozen test split."""
    cases = list(studio.reserved or [])
    splits = (run.snapshot or {}).get("splits") or {}
    for row in splits.get("auto_test_examples", []):
        kind = row.get("example_type", "positive")
        status = {
            "positive": "answered",
            "negative": "refused",
            "missing_info": "not_found",
            "clarification": "needs_clarification",
        }[kind]
        labels = {
            "question": row["question"],
            "category": "split_" + kind,
            "expected_status": status,
        }
        if kind == "positive":
            # A reference may be a short excerpt inside a full supported sentence.
            labels.update(expected_evidence=row["answer"], expected_source_sha256=row["sha256"])
        cases.append(labels)
    return cases


def build_lineage(
    *,
    run: TrainingRun,
    baseline_run: TrainingRun | None,
    eval_set_sha256: str,
    evaluation_source: str,
) -> dict:
    """Capture immutable provenance metadata for an evaluation record."""
    return {
        "evaluation_source": evaluation_source,
        "self_reported": evaluation_source == "manual_import",
        "dataset_id": str(run.dataset_id),
        "candidate_run_id": str(run.id),
        "candidate_version": run.version,
        "candidate_snapshot_digest": run.digest,
        "candidate_adapter_sha256": run.report["adapter_sha256"] if run.report else None,
        "baseline_run_id": str(baseline_run.id) if baseline_run else None,
        "baseline_version": baseline_run.version if baseline_run else None,
        "baseline_adapter_sha256": (
            baseline_run.report["adapter_sha256"] if baseline_run and baseline_run.report else None
        ),
        "first_publication": baseline_run is None,
        "base_model": MODEL,
        "base_revision": REVISION,
        "shared_model_version": SHARED_MODEL_VERSION,
        "eval_set_sha256": eval_set_sha256,
        "code_version": _code_version(),
        "runtime_env": {
            "python": platform.python_version(),
            "system": platform.system(),
            "machine": platform.machine(),
        },
        "created_at": datetime.now(UTC).isoformat(),
    }


def _empty_arm_record(case_id: str, question: str | dict) -> dict:
    labels = (
        {"question": question, "expected_status": "answered"}
        if isinstance(question, str)
        else question
    )
    return {
        "case": {"id": case_id, "previous_id": None, **labels},
        "application": {
            "reply": {
                "status": "not_found",
                "answer": "Evaluation queued; run local offline comparison to populate measured output.",
                "sources": [],
            },
            "calls": [],
            "link_checks": [],
            "seconds": 0.0,
        },
    }


def maybe_create_auto_evaluation(
    db,
    studio,
    run: TrainingRun,
    user,
    *,
    store_root: str | None = None,
) -> CandidateEvaluation | None:
    """Create one pending blinded evaluation bound to the current active release.

    Idempotent for the same (run_id, baseline_run_id) pair. Skips cleanly if
    reserved evaluation questions or verified candidate artifacts are unavailable.
    """
    if run.status != "candidate" or not run.report:
        return None

    release = db.get(ActiveRelease, run.dataset_id)
    baseline_id: UUID | None = release.run_id if release else None
    if baseline_id == run.id:
        return None
    baseline_run = db.get(TrainingRun, baseline_id) if baseline_id else None

    # Prevent duplicate pending/graded auto-evaluation jobs for the same run + baseline pair.
    existing = db.scalar(
        select(CandidateEvaluation).where(
            CandidateEvaluation.dataset_id == run.dataset_id,
            CandidateEvaluation.run_id == run.id,
            CandidateEvaluation.baseline_run_id == baseline_id,
            CandidateEvaluation.result["evaluation_source"].astext == "auto_local",
            CandidateEvaluation.result["job_state"].astext.is_distinct_from("cancelled"),
        )
    )
    if existing is not None:
        return existing

    # Verify candidate adapter exists in the immutable store.
    if not adapter_store.adapter_available(
        tenant_id=run.tenant_id,
        dataset_id=run.dataset_id,
        run_id=run.id,
        expected_sha256=run.report.get("adapter_sha256"),
        root=store_root,
    ):
        run.events = [
            *run.events,
            studio_service.event(user, "auto-eval skipped · candidate artifact unavailable"),
        ]
        return None

    questions = evaluation_questions(studio, run) if studio else []
    if not questions:
        run.events = [
            *run.events,
            studio_service.event(user, "auto-eval skipped · no reserved evaluation questions"),
        ]
        return None

    digest = _eval_set_digest(questions)
    records = {}
    key = {}
    arms = ("baseline", "candidate")
    for idx, q in enumerate(questions, 1):
        cid = f"R{idx:02d}"
        records[cid] = {
            "baseline": _empty_arm_record(cid, q),
            "candidate": _empty_arm_record(cid, q),
        }
        key[cid] = list(arms if secrets.randbelow(2) else arms[::-1])

    blind = packet(records, key, baseline="baseline")
    lineage = build_lineage(
        run=run,
        baseline_run=baseline_run,
        eval_set_sha256=digest,
        evaluation_source="auto_local",
    )
    ev = CandidateEvaluation(
        tenant_id=user.tenant_id,
        dataset_id=run.dataset_id,
        owner_id=user.id,
        run_id=run.id,
        baseline_run_id=baseline_id,
        independent_set_sha256=digest,
        cases_count=len(questions),
        generator_calls=0,
        blind_packet=blind,
        answer_key=key,
        records=records,
        status="pending",
        result={
            "lineage": {**lineage, "evaluation_mode": "model_only_controlled"},
            "evaluation_source": "auto_local",
            "evaluation_mode": "model_only_controlled",
            "self_reported": False,
            "job_state": "queued",
            "attempts": 0,
            "max_attempts": MAX_EVAL_ATTEMPTS,
            "progress": {"done": 0, "total": len(questions)},
            "execution_completed": False,
            "execution_error": None,
        },
    )
    db.add(ev)
    db.flush()
    target_label = f"v{baseline_run.version}" if baseline_run else "first_publication"
    run.events = [
        *run.events,
        studio_service.event(
            user, f"auto-eval created · {len(questions)} cases · baseline {target_label}"
        ),
    ]
    return ev
