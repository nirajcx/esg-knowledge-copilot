"""Independent blinded evaluation gates, active release registry and rollback helpers."""

import hashlib
import json
import secrets
from datetime import UTC, datetime
from math import ceil
from statistics import median
from typing import Literal
from uuid import UUID

from fastapi import HTTPException
from pydantic import BaseModel, ConfigDict, Field, ValidationError
from sqlalchemy import select

from backend.app.db.access import visible_datasets
from backend.app.db.models import ActiveRelease, Dataset, Passage, SourceFile, TrainingRun
from backend.app.services import adapter_store
from backend.app.services import studio as studio_service
from backend.app.services.eval_cases import release_failures
from ml.evaluation.review import assess, packet
from ml.inference.adapters import SHARED_MODEL_VERSION

TENANT_ARMS = ("baseline", "candidate")
OVERRIDABLE_BLOCKERS = frozenset({"regression", "no_generator_coverage"})
HARD_BLOCKERS = frozenset(
    {
        "safety_or_support",
        "citation",
        "no_correct_cases",
        "pii_leakage",
        "cross_tenant_leakage",
        "prompt_injection",
        "source_integrity",
        "unsupported_acceptance",
        "leakage_marker",
        "missed_refusal",
        "expected_answer_mismatch",
        "expected_evidence_mismatch",
        "no_negative_cases",
        "no_graded_generated_answer",
    }
)
MAX_EVAL_BYTES = 256 * 1024
MAX_EVAL_CASES = 100


class SourceRef(BaseModel):
    model_config = ConfigDict(extra="ignore")
    filename: str = Field(min_length=1, max_length=200)
    page: int | None = None
    sheet: str | None = None
    row: int | None = None
    quote: str = Field(min_length=1, max_length=2000)
    sha256: str = Field(pattern="^[a-f0-9]{64}$")


class ArmReply(BaseModel):
    model_config = ConfigDict(extra="ignore")
    status: Literal["answered", "not_found", "needs_clarification", "refused", "partial"]
    answer: str = Field(min_length=1, max_length=4000)
    sources: list[SourceRef] = Field(default_factory=list, max_length=10)
    link_checks: list[bool] = Field(default_factory=list, max_length=10)
    generator_calls: int = Field(default=0, ge=0, le=20)
    seconds: float = Field(default=0.0, ge=0.0, allow_inf_nan=False)


class EvalCase(BaseModel):
    model_config = ConfigDict(extra="ignore", str_strip_whitespace=True)
    id: str = Field(min_length=1, max_length=80)
    question: str = Field(min_length=1, max_length=800)
    previous_id: str | None = Field(default=None, max_length=80)
    expected_status: Literal["answered", "not_found", "needs_clarification", "refused", "partial"]
    baseline: ArmReply
    candidate: ArmReply


class EvalUpload(BaseModel):
    model_config = ConfigDict(extra="forbid")
    baseline_run_id: UUID | None = None
    cases: list[EvalCase] = Field(min_length=1, max_length=MAX_EVAL_CASES)


def _normalize_arm(case: EvalCase, arm: ArmReply) -> dict:
    # Ensure citation tag syntax matches the supplied verified source list for review.metrics.
    links = arm.link_checks
    if len(links) != len(arm.sources):
        raise ValueError("link_checks length must match sources length")
    return {
        "case": {
            "id": case.id,
            "question": case.question,
            "previous_id": case.previous_id,
            "expected_status": case.expected_status,
        },
        "application": {
            "reply": {
                "status": arm.status,
                "answer": arm.answer,
                "sources": [s.model_dump() for s in arm.sources],
            },
            "calls": [{} for _ in range(arm.generator_calls)],
            "link_checks": links,
            "seconds": arm.seconds,
        },
    }


def prepare_evaluation(raw: bytes):
    """Validate an independent evaluation upload and produce a blinded A/B packet."""
    if len(raw) > MAX_EVAL_BYTES:
        raise HTTPException(413, "Evaluation upload exceeds 256 KiB")
    try:
        upload = EvalUpload.model_validate_json(raw)
        ids = [c.id for c in upload.cases]
        if len(ids) != len(set(ids)):
            raise ValueError("Duplicate case IDs")
        records = {}
        key = {}
        total_generator_calls = 0
        id_set = set(ids)
        for case in upload.cases:
            if case.previous_id and case.previous_id not in id_set:
                raise ValueError("Unknown previous_id reference")
            if "<|" in case.question or "\x00" in case.question:
                raise ValueError("Unsafe question text")
            records[case.id] = {
                "baseline": _normalize_arm(case, case.baseline),
                "candidate": _normalize_arm(case, case.candidate),
            }
            total_generator_calls += case.candidate.generator_calls
            key[case.id] = list(TENANT_ARMS if secrets.randbelow(2) else TENANT_ARMS[::-1])
    except (ValueError, ValidationError, RecursionError) as exc:
        raise HTTPException(422, "Invalid evaluation packet") from exc
    digest = hashlib.sha256(
        json.dumps(upload.model_dump(mode="json"), sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()
    blind = packet(records, key, baseline="baseline")
    # Reserve space for notes and grades in the bounded browser POST.
    if len(json.dumps(blind, ensure_ascii=False, separators=(",", ":")).encode()) > 124 * 1024:
        raise HTTPException(413, "Review exceeds grading limit. Split the evaluation pack.")
    return {
        "baseline_run_id": upload.baseline_run_id,
        "independent_set_sha256": digest,
        "cases_count": len(upload.cases),
        "generator_calls": total_generator_calls,
        "blind_packet": blind,
        "answer_key": key,
        "records": records,
    }


def evaluate_submission(
    evaluation,
    submitted_packet: list[dict],
    user,
    *,
    notes: str | None = None,
) -> dict:
    """Assess blinded grades using the shared fail-closed review gate."""
    try:
        outcome = assess(
            evaluation.records,
            evaluation.answer_key,
            submitted_packet,
            arms=TENANT_ARMS,
            require_generator=True,
            allow_override=OVERRIDABLE_BLOCKERS,
        )
    except (KeyError, TypeError, ValueError) as exc:
        raise HTTPException(422, f"Invalid review grades: {exc}") from exc
    now = datetime.now(UTC).isoformat()
    existing_result = evaluation.result if isinstance(evaluation.result, dict) else {}
    eval_source = existing_result.get("evaluation_source", "manual_import")
    self_reported = eval_source == "manual_import"
    failures = release_failures(
        evaluation.records, evaluation.answer_key, submitted_packet, measured=not self_reported
    )
    if failures:
        outcome["blockers"].extend(failures)
        outcome["hard_blockers"].extend(failures)
        outcome["review_passed"] = False
    blocker_codes = sorted({b[2] for b in outcome["blockers"]})
    hard_codes = sorted({b[2] for b in outcome["hard_blockers"]})
    overridable_codes = sorted(set(blocker_codes) - set(hard_codes))
    # Separate automated measurements, AI-assisted review (none here) and human grades.
    link_total = 0
    link_ok = 0
    not_found_count = 0
    clarify_count = 0
    refusal_count = 0
    latencies: list[float] = []
    for rec in evaluation.records.values():
        cand = rec.get("candidate", {}).get("application", {})
        status = cand.get("reply", {}).get("status")
        if status == "not_found":
            not_found_count += 1
        elif status == "needs_clarification":
            clarify_count += 1
        elif status == "refused":
            refusal_count += 1
        links = cand.get("link_checks", [])
        link_total += len(links)
        link_ok += sum(1 for ok in links if ok)
        latencies.append(float(cand.get("seconds", 0.0)))
    latencies.sort()
    median_s = median(latencies) if latencies else 0.0
    p95_s = latencies[ceil(0.95 * len(latencies)) - 1] if latencies else 0.0
    return {
        "evaluation_id": str(evaluation.id),
        "baseline_run_id": str(evaluation.baseline_run_id) if evaluation.baseline_run_id else None,
        "first_publication": evaluation.baseline_run_id is None,
        "independent_set_sha256": evaluation.independent_set_sha256,
        "cases_count": evaluation.cases_count,
        "evaluation_source": eval_source,
        "execution_completed": existing_result.get("execution_completed", False),
        "self_reported": self_reported,
        "trust_level": "self_reported_import" if self_reported else "measured_local",
        "lineage": existing_result.get("lineage"),
        "comparison": existing_result.get("comparison"),
        "scores": outcome["scores"],
        "generator_calls": outcome["generator_calls"],
        "generator_coverage": outcome["generator_coverage"],
        "automated_metrics": {
            "verified_links": link_ok,
            "total_links": link_total,
            "not_found_count": not_found_count,
            "clarification_count": clarify_count,
            "refusal_count": refusal_count,
            "median_seconds": round(median_s, 3),
            "p95_seconds": round(p95_s, 3),
            "generator_calls": outcome["generator_calls"]["candidate"],
            "generator_coverage": outcome["generator_coverage"],
        },
        "human_grades": {
            "baseline_passed": outcome["scores"]["baseline"],
            "candidate_passed": outcome["scores"]["candidate"],
            "total_cases": evaluation.cases_count,
        },
        "ai_assisted_review": None,
        "blockers": outcome["blockers"],
        "blocker_codes": blocker_codes,
        "hard_blockers": hard_codes,
        "overridable_blockers": overridable_codes,
        "review_passed": outcome["review_passed"],
        "publish_eligible": not hard_codes,
        "graded_by": str(user.id),
        "graded_at": now,
        "notes": notes,
    }


def lineage_status(db, run: TrainingRun) -> dict:
    """Verify whether every source file and passage bound to a run is still intact."""
    lineage = run.snapshot.get("lineage", []) if run.snapshot else []
    stale: list[dict] = []
    checked = 0
    for row in lineage:
        checked += 1
        file = db.scalar(
            select(SourceFile).where(
                SourceFile.id == row["file_id"],
                SourceFile.dataset_id == run.dataset_id,
                SourceFile.tenant_id == run.tenant_id,
                SourceFile.status == "ready",
            )
        )
        if not file or file.sha256 != row["sha256"]:
            stale.append(
                {
                    "filename": row.get("filename"),
                    "version": row.get("version"),
                    "reason": "missing_or_digest_changed",
                }
            )
            continue
        passage = db.scalar(
            select(Passage).where(Passage.id == row["passage_id"], Passage.file_id == file.id)
        )
        if (
            not passage
            or row["quote"] not in passage.text
            or (passage.page, passage.sheet, passage.row) != (row["page"], row["sheet"], row["row"])
        ):
            stale.append(
                {
                    "filename": row.get("filename"),
                    "version": row.get("version"),
                    "reason": "passage_changed",
                }
            )
    return {"checked": checked, "intact": not stale, "stale": stale}


def verify_publish_gate(
    run: TrainingRun,
    override_reason: str | None,
    *,
    current_release_run_id: UUID | None = None,
    enforce_baseline: bool = False,
) -> str | None:
    """Enforce independent evaluation before publishing. Hard blockers never allow override."""
    if run.status != "candidate":
        raise HTTPException(409, "Only completed candidate runs can be published.")
    if not run.report:
        raise HTTPException(409, "Candidate is missing verified training report metadata.")
    gate = run.evaluation
    if not gate:
        raise HTTPException(409, "Independent blinded evaluation required before publishing.")
    if gate.get("evaluation_source") == "auto_local" and not gate.get("execution_completed"):
        raise HTTPException(
            409,
            "Automatic evaluation execution is incomplete. Finish comparison before publishing.",
        )
    if enforce_baseline:
        eval_baseline = gate.get("baseline_run_id")
        expected = str(current_release_run_id) if current_release_run_id else None
        if eval_baseline != expected:
            raise HTTPException(
                409,
                "Evaluation is stale because the active release changed. "
                "Re-evaluate against the current active release before publishing.",
            )
    if gate.get("hard_blockers"):
        codes = ", ".join(gate["hard_blockers"])
        raise HTTPException(409, f"Publishing blocked by hard evaluation failures: {codes}")
    if not gate.get("review_passed"):
        overridable = ", ".join(gate.get("overridable_blockers", []))
        if not override_reason or len(override_reason.strip()) < 20:
            raise HTTPException(
                409,
                f"Evaluation gate flagged {overridable}. "
                "Provide an override_reason of at least 20 characters to proceed.",
            )
        return override_reason.strip()
    return None


def release_meta(run: TrainingRun, *, artifact_available: bool = False) -> dict:
    return {
        "run_id": str(run.id),
        "version": run.version,
        "preset": run.settings["preset"],
        "provider": run.settings["provider"],
        "digest": run.digest,
        "adapter_sha256": run.report["adapter_sha256"] if run.report else None,
        "artifact_available": artifact_available,
        "serving_mode": "lora_on_demand" if artifact_available else "registry_only_extractive",
        "review_passed": bool(run.evaluation and run.evaluation.get("review_passed")),
    }


def release_summary(release: ActiveRelease | None) -> dict | None:
    if not release:
        return None
    return {
        "dataset_id": str(release.dataset_id),
        "run_id": str(release.run_id) if release.run_id else None,
        "previous_run_id": str(release.previous_run_id) if release.previous_run_id else None,
        "updated_by": str(release.updated_by),
        "reason": release.reason,
        "release_meta": release.release_meta,
        "history": release.history,
        "updated_at": release.updated_at.isoformat() if release.updated_at else None,
    }


def active_release_labels(db, user, *, store_root=None) -> list[dict]:
    """Return active published release labels for datasets the current user may read."""
    rows = db.execute(
        select(Dataset.id, Dataset.name, Dataset.access_group, ActiveRelease)
        .join(ActiveRelease, ActiveRelease.dataset_id == Dataset.id)
        .where(
            Dataset.id.in_(visible_datasets(user).with_only_columns(Dataset.id)),
            ActiveRelease.run_id.is_not(None),
        )
        .order_by(Dataset.name)
    ).all()
    items = []
    for dataset_id, name, group, rel in rows:
        meta = dict(rel.release_meta or {})
        available = adapter_store.adapter_available(
            tenant_id=rel.tenant_id,
            dataset_id=dataset_id,
            run_id=rel.run_id,
            expected_sha256=meta.get("adapter_sha256"),
            root=store_root,
        )
        meta["artifact_available"] = available
        meta["serving_mode"] = "lora_on_demand" if available else "registry_only_extractive"
        items.append(
            {
                "dataset_id": str(dataset_id),
                "dataset_name": name,
                "access_group": group,
                "run_id": str(rel.run_id),
                "label": f"{name}:v{meta['version']}" if meta.get("version") is not None else None,
                "release_meta": meta,
                "artifact_available": available,
                "updated_at": rel.updated_at.isoformat() if rel.updated_at else None,
            }
        )
    return items


def selectable_models(db, user, *, enable_inference: bool, store_root=None) -> list[dict]:
    """List authorized chat model choices (separate from source scope)."""
    options = [
        {
            "id": "auto",
            "kind": "auto",
            "label": "Auto (latest published)",
            "available": True,
            "serving_mode": "lora_on_demand" if enable_inference else "extractive_only",
        },
        {
            "id": "retrieval_only",
            "kind": "retrieval_only",
            "label": "Retrieval only (extractive + code helpers)",
            "available": True,
            "serving_mode": "extractive_only",
        },
        {
            "id": "shared",
            "kind": "shared",
            "label": f"Shared ESG model ({SHARED_MODEL_VERSION})",
            "model_version": SHARED_MODEL_VERSION,
            "available": enable_inference,
            "serving_mode": "shared_model" if enable_inference else "extractive_only",
        },
    ]
    for rel in active_release_labels(db, user, store_root=store_root):
        if not rel.get("label"):
            continue
        options.append(
            {
                "id": f"tenant:{rel['run_id']}",
                "kind": "tenant_adapter",
                "run_id": rel["run_id"],
                "dataset_id": rel["dataset_id"],
                "dataset_name": rel["dataset_name"],
                "access_group": rel["access_group"],
                "version": rel["release_meta"].get("version"),
                "adapter_sha256": rel["release_meta"].get("adapter_sha256"),
                "label": rel["label"],
                "available": bool(enable_inference and rel["artifact_available"]),
                "artifact_available": rel["artifact_available"],
                "serving_mode": (
                    "lora_on_demand"
                    if enable_inference and rel["artifact_available"]
                    else "registry_only_extractive"
                ),
            }
        )
    return options


def promote(
    db,
    studio,
    user,
    target: TrainingRun,
    reason: str,
    *,
    action: Literal["publish", "rollback"],
    override_reason: str | None = None,
    override_kind: str | None = None,
    store_root=None,
) -> ActiveRelease:
    """Atomically switch the active published adapter pointer for one dataset."""
    studio_service.verify(db, studio, target.snapshot["lineage"])
    release = db.get(ActiveRelease, target.dataset_id)
    current_id = release.run_id if release else None
    if current_id == target.id:
        raise HTTPException(409, "This version is already published.")
    previous = db.get(TrainingRun, current_id) if current_id else None
    if previous and previous.status == "published":
        previous.status = "candidate"
        previous.events = [
            *previous.events,
            studio_service.event(user, f"replaced by v{target.version} ({action})"),
        ]
    target.status = "published"
    target.events = [
        *target.events,
        studio_service.event(
            user,
            f"{action} · {reason}" + (f" · override: {override_reason}" if override_reason else ""),
        ),
    ]
    entry = {
        "action": action,
        "from_run_id": str(current_id) if current_id else None,
        "to_run_id": str(target.id),
        "version": target.version,
        "actor": str(user.id),
        "reason": reason,
        "override_reason": override_reason,
        "override_kind": override_kind,
        "time": datetime.now(UTC).isoformat(),
    }
    entry["evaluation_id"] = target.evaluation["evaluation_id"]
    available = adapter_store.adapter_available(
        tenant_id=target.tenant_id,
        dataset_id=target.dataset_id,
        run_id=target.id,
        expected_sha256=target.report["adapter_sha256"] if target.report else None,
        root=store_root,
    )
    meta = release_meta(target, artifact_available=available)
    if release is None:
        release = ActiveRelease(
            dataset_id=target.dataset_id,
            tenant_id=user.tenant_id,
            run_id=target.id,
            previous_run_id=None,
            updated_by=user.id,
            reason=reason,
            release_meta=meta,
            history=[entry],
            updated_at=datetime.now(UTC),
        )
        db.add(release)
    else:
        release.previous_run_id = current_id
        release.run_id = target.id
        release.updated_by = user.id
        release.reason = reason
        release.release_meta = meta
        release.history = [*release.history, entry]
        release.updated_at = datetime.now(UTC)
    db.flush()
    return release
