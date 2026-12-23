"""Auditable retention and purge helper for retired/cancelled tenant adapter artifacts.

Runs in DRY-RUN mode by default. Never deletes any file unless --execute is explicitly
passed by an authorized operator. Never modifies database audit records.
"""

from __future__ import annotations

import argparse
import json
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.app.core.config import OwnerSettings
from backend.app.db.models import ActiveRelease, SourceFile, TrainingRun
from backend.app.services import adapter_store


def plan_cleanup(db: Session, *, store_root: str | None = None) -> dict:
    """Identify retired/cancelled runs with stored local adapter files eligible for purge."""
    protected_ids: set = set()
    for rel in db.scalars(select(ActiveRelease)).all():
        if rel.run_id:
            protected_ids.add(rel.run_id)
        if rel.previous_run_id:
            protected_ids.add(rel.previous_run_id)
    runs = db.scalars(
        select(TrainingRun).where(TrainingRun.status.in_(("retired", "cancelled")))
    ).all()
    deleted_sources = db.scalars(select(SourceFile.id).where(SourceFile.status == "deleted")).all()
    eligible = []
    skipped_protected = 0
    for run in runs:
        if run.id in protected_ids:
            skipped_protected += 1
            continue
        sha = run.report.get("adapter_sha256") if run.report else None
        if adapter_store.adapter_available(
            tenant_id=run.tenant_id,
            dataset_id=run.dataset_id,
            run_id=run.id,
            expected_sha256=sha,
            root=store_root,
        ):
            eligible.append(
                {
                    "tenant_id": str(run.tenant_id),
                    "dataset_id": str(run.dataset_id),
                    "run_id": str(run.id),
                    "version": run.version,
                    "status": run.status,
                    "adapter_sha256": sha,
                }
            )
    return {
        "timestamp": datetime.now(UTC).isoformat(),
        "deleted_sources_count": len(deleted_sources),
        "protected_active_refs": len(protected_ids),
        "skipped_protected_count": skipped_protected,
        "eligible_run_artifacts": eligible,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--execute",
        action="store_true",
        help="Actually remove eligible retired/cancelled adapter artifacts from local disk.",
    )
    parser.add_argument(
        "--store-dir",
        default="",
        help="Optional override for tenant adapter store directory.",
    )
    args = parser.parse_args()
    settings = OwnerSettings()
    store_root = args.store_dir or None
    with Session(settings.connect()) as db:
        plan = plan_cleanup(db, store_root=store_root)
    removed = []
    if args.execute:
        for item in plan["eligible_run_artifacts"]:
            ok = adapter_store.remove_run_artifacts(
                tenant_id=item["tenant_id"],
                dataset_id=item["dataset_id"],
                run_id=item["run_id"],
                root=store_root,
            )
            if ok:
                removed.append(item["run_id"])
    output = {**plan, "mode": "execute" if args.execute else "dry_run", "removed_run_ids": removed}
    print(json.dumps(output, indent=2))


if __name__ == "__main__":
    main()
