"""Administrator-only, SQL-aggregated tenant analytics with RLS and pagination."""

from __future__ import annotations

from datetime import UTC, date, datetime, time, timedelta
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, HTTPException, Query
from sqlalchemy import case, cast, func, or_, select
from sqlalchemy.types import Date

from backend.app.api.auth import DB, Admin
from backend.app.db.access import visible_datasets, visible_files
from backend.app.db.models import (
    ChatUsageEvent,
    Dataset,
    FeedbackReview,
    SourceFile,
    TrainingRun,
)
from backend.app.services import training_pipeline as pipeline_service

router = APIRouter(prefix="/api/analytics", tags=["analytics"])

STATUS_KEYS = ("answered", "partial", "needs_clarification", "refused", "not_found")
FEEDBACK_CATEGORIES = (
    "inaccurate_answer",
    "missing_information",
    "incorrect_citation",
    "incomplete_answer",
    "unsafe_response",
)
# Midpoint of illustrative $0.21–$0.61 per 1,000 requests from SCALING.md.
ILLUSTRATIVE_COST_PER_1K_USD = 0.41
ILLUSTRATIVE_TRAINING_RATE_LABEL = (
    "Free interactive Colab/Kaggle GPU tier ($0 planned; billing unmeasured)"
)


def _date_bounds(
    start_date: date | None, end_date: date | None
) -> tuple[date, date, datetime, datetime]:
    today = datetime.now(UTC).date()
    end = end_date or today
    if end == date.max or (start_date is None and end.toordinal() <= 29):
        raise HTTPException(422, "Date range outside supported calendar.")
    start = start_date or (end - timedelta(days=29))
    if start > end:
        raise HTTPException(422, "start_date must be on or before end_date.")
    if (end - start).days >= 366:
        raise HTTPException(422, "Date range cannot exceed 366 days.")
    start_dt = datetime.combine(start, time.min, tzinfo=UTC)
    end_dt = datetime.combine(end + timedelta(days=1), time.min, tzinfo=UTC)
    return start, end, start_dt, end_dt


@router.get("/admin")
def admin_analytics(
    db: DB,
    user: Admin,
    start_date: date | None = None,
    end_date: date | None = None,
    training_limit: Annotated[int, Query(ge=1, le=50)] = 10,
    training_offset: Annotated[int, Query(ge=0)] = 0,
    failures_limit: Annotated[int, Query(ge=1, le=50)] = 10,
    failures_offset: Annotated[int, Query(ge=0)] = 0,
) -> dict:
    """Tenant-wide operational analytics aggregated in SQL (zero raw chat text exposed)."""
    start, end, start_dt, end_dt = _date_bounds(start_date, end_date)
    usage_filter = (
        ChatUsageEvent.tenant_id == user.tenant_id,
        ChatUsageEvent.created_at >= start_dt,
        ChatUsageEvent.created_at < end_dt,
    )

    # 1. Summary KPIs and latency percentiles via PostgreSQL aggregate functions.
    kpi_row = db.execute(
        select(
            func.count(ChatUsageEvent.id),
            func.count(func.distinct(ChatUsageEvent.user_id)),
            func.count(ChatUsageEvent.id).filter(ChatUsageEvent.status == "answered"),
            func.count(ChatUsageEvent.id).filter(ChatUsageEvent.status == "partial"),
            func.count(ChatUsageEvent.id).filter(ChatUsageEvent.status == "needs_clarification"),
            func.count(ChatUsageEvent.id).filter(ChatUsageEvent.status == "refused"),
            func.count(ChatUsageEvent.id).filter(ChatUsageEvent.status == "not_found"),
            func.count(ChatUsageEvent.id).filter(ChatUsageEvent.used_generator.is_(True)),
            func.percentile_cont(0.5).within_group(ChatUsageEvent.latency_ms),
            func.percentile_cont(0.95).within_group(ChatUsageEvent.latency_ms),
        ).where(*usage_filter)
    ).one()

    total_q = int(kpi_row[0] or 0)
    active_users = int(kpi_row[1] or 0)
    status_dist = {
        "answered": int(kpi_row[2] or 0),
        "partial": int(kpi_row[3] or 0),
        "needs_clarification": int(kpi_row[4] or 0),
        "refused": int(kpi_row[5] or 0),
        "not_found": int(kpi_row[6] or 0),
    }
    gen_calls = int(kpi_row[7] or 0)
    det_calls = total_q - gen_calls
    median_ms = round(float(kpi_row[8]), 1) if kpi_row[8] is not None else None
    p95_ms = round(float(kpi_row[9]), 1) if kpi_row[9] is not None else None

    # 2. Serving mode breakdown.
    mode_rows = db.execute(
        select(ChatUsageEvent.serving_mode, func.count(ChatUsageEvent.id))
        .where(*usage_filter)
        .group_by(ChatUsageEvent.serving_mode)
        .order_by(func.count(ChatUsageEvent.id).desc())
    ).all()
    serving_modes = {str(mode): int(cnt) for mode, cnt in mode_rows}

    # 3. Daily usage trends (UTC calendar days).
    day_expr = cast(func.timezone("UTC", ChatUsageEvent.created_at), Date)
    daily_rows = db.execute(
        select(
            day_expr.label("day"),
            func.count(ChatUsageEvent.id),
            func.count(func.distinct(ChatUsageEvent.user_id)),
            func.count(ChatUsageEvent.id).filter(ChatUsageEvent.status == "answered"),
            func.count(ChatUsageEvent.id).filter(ChatUsageEvent.status == "partial"),
            func.count(ChatUsageEvent.id).filter(ChatUsageEvent.status == "needs_clarification"),
            func.count(ChatUsageEvent.id).filter(ChatUsageEvent.status == "refused"),
            func.count(ChatUsageEvent.id).filter(ChatUsageEvent.status == "not_found"),
            func.count(ChatUsageEvent.id).filter(ChatUsageEvent.used_generator.is_(True)),
        )
        .where(*usage_filter)
        .group_by(day_expr)
        .order_by(day_expr.asc())
    ).all()
    daily_trends = [
        {
            "date": row[0].isoformat(),
            "questions": int(row[1]),
            "active_users": int(row[2]),
            "answered": int(row[3]),
            "partial": int(row[4]),
            "needs_clarification": int(row[5]),
            "refused": int(row[6]),
            "not_found": int(row[7]),
            "generator_calls": int(row[8]),
            "deterministic_calls": int(row[1]) - int(row[8]),
        }
        for row in daily_rows
    ]

    # 4. Feedback distribution & unresolved count (RLS-scoped to accessible datasets).
    feedback_visible = or_(
        FeedbackReview.dataset_id.is_(None),
        FeedbackReview.dataset_id.in_(visible_datasets(user).with_only_columns(Dataset.id)),
    )
    fb_filter = (
        feedback_visible,
        FeedbackReview.tenant_id == user.tenant_id,
        FeedbackReview.created_at >= start_dt,
        FeedbackReview.created_at < end_dt,
    )
    fb_rating_rows = db.execute(
        select(FeedbackReview.rating, func.count(FeedbackReview.id))
        .where(*fb_filter)
        .group_by(FeedbackReview.rating)
    ).all()
    fb_by_rating = {"up": 0, "down": 0}
    for rating, cnt in fb_rating_rows:
        fb_by_rating[str(rating)] = int(cnt)

    fb_filter = (*fb_filter, FeedbackReview.status != "rating_only")
    cat_expr = func.coalesce(FeedbackReview.category, "uncategorized")
    fb_cat_rows = db.execute(
        select(
            cat_expr,
            func.count(FeedbackReview.id),
        )
        .where(*fb_filter)
        .group_by(cat_expr)
    ).all()
    fb_by_category = {cat: 0 for cat in FEEDBACK_CATEGORIES}
    for cat, cnt in fb_cat_rows:
        fb_by_category[str(cat)] = int(cnt)

    fb_status_rows = db.execute(
        select(FeedbackReview.status, func.count(FeedbackReview.id))
        .where(*fb_filter)
        .group_by(FeedbackReview.status)
    ).all()
    fb_by_status = {"pending": 0, "converted": 0, "dismissed": 0, "rejected_unsafe": 0}
    for st, cnt in fb_status_rows:
        fb_by_status[str(st)] = int(cnt)

    # All-time unresolved pending count so admins never miss older queued items.
    unresolved_total = int(
        db.scalar(
            select(func.count(FeedbackReview.id)).where(
                FeedbackReview.tenant_id == user.tenant_id,
                feedback_visible,
                FeedbackReview.status == "pending",
            )
        )
        or 0
    )

    # 5. Document ingestion summary & paginated failures (strictly visible_files RLS/group scope).
    ds_rows = db.scalars(visible_datasets(user)).all()
    ds_map: dict[UUID, Dataset] = {d.id: d for d in ds_rows}
    doc_filter = (
        SourceFile.created_at >= start_dt,
        SourceFile.created_at < end_dt,
    )
    doc_status_rows = db.execute(
        select(SourceFile.status, func.count(SourceFile.id))
        .where(
            SourceFile.id.in_(visible_files(user).with_only_columns(SourceFile.id)),
            *doc_filter,
        )
        .group_by(SourceFile.status)
    ).all()
    doc_counts = {"ready": 0, "queued": 0, "processing": 0, "failed": 0, "deleted": 0}
    for st, cnt in doc_status_rows:
        doc_counts[str(st)] = int(cnt)

    failures_total = int(
        db.scalar(
            select(func.count(SourceFile.id)).where(
                SourceFile.id.in_(visible_files(user).with_only_columns(SourceFile.id)),
                SourceFile.status == "failed",
                *doc_filter,
            )
        )
        or 0
    )
    failure_rows = db.scalars(
        visible_files(user)
        .where(SourceFile.status == "failed", *doc_filter)
        .order_by(SourceFile.created_at.desc(), SourceFile.id)
        .offset(failures_offset)
        .limit(failures_limit)
    ).all()
    ingestion_failures = [
        {
            "id": str(f.id),
            "dataset_id": str(f.dataset_id),
            "dataset_name": ds_map[f.dataset_id].name if f.dataset_id in ds_map else None,
            "filename": f.filename,
            "version": f.version,
            "attempts": f.attempts,
            "error": f.error,
            "created_at": f.created_at.isoformat() if f.created_at else None,
        }
        for f in failure_rows
    ]

    # 6. Training job progress, failures and recovery history (scoped to visible datasets).
    visible_ds_ids = visible_datasets(user).with_only_columns(Dataset.id)
    run_filter = (
        TrainingRun.tenant_id == user.tenant_id,
        TrainingRun.dataset_id.in_(visible_ds_ids),
        TrainingRun.created_at >= start_dt,
        TrainingRun.created_at < end_dt,
    )
    run_status_rows = db.execute(
        select(TrainingRun.status, func.count(TrainingRun.id))
        .where(*run_filter)
        .group_by(TrainingRun.status)
    ).all()
    run_by_status = {
        "queued": 0,
        "exported": 0,
        "candidate": 0,
        "published": 0,
        "retired": 0,
        "cancelled": 0,
    }
    for st, cnt in run_status_rows:
        run_by_status[str(st)] = int(cnt)

    training_total = sum(run_by_status.values())
    all_runs_in_range = db.scalars(
        select(TrainingRun)
        .where(*run_filter)
        .order_by(TrainingRun.created_at.desc(), TrainingRun.id)
    ).all()
    total_reported_seconds = 0.0
    total_checkpoints = 0
    total_failures = 0
    recovered_runs = 0
    for r in all_runs_in_range:
        if r.report and isinstance(r.report.get("seconds"), (int, float)):
            total_reported_seconds += float(r.report["seconds"])
        events = r.events or []
        total_checkpoints += sum(
            1 for e in events if str(e.get("action", "")).startswith("checkpoint ·")
        )
        total_failures += sum(1 for e in events if str(e.get("action", "")).startswith("failure ·"))
        if r.report and (r.report.get("resumed_from_step") or 0) > 0:
            recovered_runs += 1

    page_runs = all_runs_in_range[training_offset : training_offset + training_limit]
    training_items = []
    for r in page_runs:
        h = pipeline_service.handoff_summary(r)
        training_items.append(
            {
                "id": str(r.id),
                "dataset_id": str(r.dataset_id),
                "dataset_name": ds_map[r.dataset_id].name if r.dataset_id in ds_map else None,
                "version": r.version,
                "status": r.status,
                "provider": (r.settings or {}).get("provider"),
                "preset": (r.settings or {}).get("preset"),
                "parent_adapter_id": h["parent_adapter"]["id"],
                "handoff_state": h["state"],
                "last_step": h["last_step"],
                "planned_steps": h["planned_steps"],
                "progress_pct": h["progress_pct"],
                "checkpoints_recorded": h["checkpoints_recorded"],
                "resumed_from_step": h["resumed_from_step"],
                "last_failure_reason": h["last_failure_reason"],
                "last_failure_time": h["last_failure_time"],
                "reported_seconds": round(float(r.report["seconds"]), 1)
                if r.report and isinstance(r.report.get("seconds"), (int, float))
                else None,
                "created_at": r.created_at.isoformat() if r.created_at else None,
            }
        )

    # Also compute dataset-count summary for transparency (no text leaked).
    estimated_serving_cost = round(total_q * ILLUSTRATIVE_COST_PER_1K_USD / 1000.0, 4)
    # Explicitly count accessible datasets via SQL case to avoid empty-dict confusion.
    active_ds_count = int(
        db.scalar(
            select(func.count(case((Dataset.id.is_not(None), 1)))).where(
                Dataset.id.in_(visible_ds_ids)
            )
        )
        or 0
    )

    return {
        "range": {"start_date": start.isoformat(), "end_date": end.isoformat()},
        "scope": {
            "tenant_id": str(user.tenant_id),
            "accessible_datasets": active_ds_count,
            "raw_chat_text_exposed": False,
        },
        "summary": {
            "total_questions": total_q,
            "active_users": active_users,
            "generator_calls": gen_calls,
            "deterministic_calls": det_calls,
            "generator_share_pct": round(100.0 * gen_calls / total_q, 1) if total_q else 0.0,
            "median_latency_ms": median_ms,
            "p95_latency_ms": p95_ms,
            "unresolved_feedback": unresolved_total,
            "ingestion_failures": failures_total,
            "training_runs": training_total,
        },
        "status_distribution": status_dist,
        "serving_mode_distribution": serving_modes,
        "daily_trends": daily_trends,
        "feedback": {
            "by_rating": fb_by_rating,
            "by_category": fb_by_category,
            "by_status": fb_by_status,
            "unresolved_total": unresolved_total,
        },
        "ingestion": {
            "counts": doc_counts,
            "failures_total": failures_total,
            "failures_limit": failures_limit,
            "failures_offset": failures_offset,
            "failures": ingestion_failures,
        },
        "training": {
            "counts": run_by_status,
            "total": training_total,
            "total_reported_seconds": round(total_reported_seconds, 1),
            "total_checkpoints": total_checkpoints,
            "total_failures": total_failures,
            "recovered_runs": recovered_runs,
            "limit": training_limit,
            "offset": training_offset,
            "items": training_items,
        },
        "resources": {
            "estimated_serving_cost_usd": estimated_serving_cost,
            "cost_per_1k_requests_midpoint_usd": ILLUSTRATIVE_COST_PER_1K_USD,
            "training_gpu_seconds_reported": round(total_reported_seconds, 1),
            "training_cost_label": ILLUSTRATIVE_TRAINING_RATE_LABEL,
            "assumptions": [
                "Serving cost uses the SCALING.md illustrative midpoint ($0.41 / 1,000 requests; "
                "range $0.21-$0.61), NOT billed cloud spend.",
                "Chat telemetry counts scalar metadata only (status, mode, latency, timestamp) "
                "with zero question, answer or source text exposed.",
                "Training GPU seconds sum only verified operator-reported Colab/Kaggle runs; "
                "free-tier billing is unmeasured.",
                "Ingestion failures and training runs are strictly scoped to datasets visible "
                "to the signed-in administrator.",
            ],
        },
    }
