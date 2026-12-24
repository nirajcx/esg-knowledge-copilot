"""Run with python -m backend.app.workers.ingest. Optional frozen BGE inference only."""

import json
import logging
import time
from dataclasses import asdict
from datetime import UTC, datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from backend.app.core.config import WorkerSettings
from backend.app.db.models import AuditEvent, Dataset, Passage, SourceFile
from backend.app.services.document_processing.ingestion import process_file
from backend.app.services.document_processing.text_parser import FINANCE
from backend.app.services.uploads import temporary_source
from ml.inference.embeddings import encode

MAX_ATTEMPTS = 3
_WORKER_LOG = logging.getLogger("esg.worker")


def run_one(engine, *, embeddings=False) -> bool:
    started = time.perf_counter()
    # Bound the lease so a crashed worker cannot strand an upload.
    with Session(engine, expire_on_commit=False) as db, db.begin():
        source = db.scalar(
            select(SourceFile)
            .where(
                SourceFile.status.in_(("queued", "processing")),
                SourceFile.available_at <= func.now(),
            )
            .order_by(SourceFile.available_at)
            .limit(1)
            .with_for_update(skip_locked=True)
        )
        if source is None:
            return False
        group = db.scalar(
            select(Dataset.access_group).where(
                Dataset.id == source.dataset_id, Dataset.tenant_id == source.tenant_id
            )
        )
        content = source.content
        source.status = "processing"
        source.attempts += 1
        source.available_at = datetime.now(UTC) + timedelta(minutes=5)

    error = None
    doc = None
    try:
        if source.attempts > MAX_ATTEMPTS:
            error = "max_attempts_exceeded"
        else:
            with temporary_source(source.filename, content) as path:
                doc = process_file(path, tenant_id=str(source.tenant_id), access_group=group)
            if group == "staff" and any(
                FINANCE.search(p.text) or FINANCE.search(p.sheet or "") for p in doc.passages
            ):
                raise ValueError("Restricted table")
            if any("\x00" in p.text for p in doc.passages):
                raise ValueError("Invalid text")
            if doc.kind != "source" or doc.access_group != group or doc.sha256 != source.sha256:
                raise ValueError("Unexpected document class, group or checksum")
    except ValueError:
        error = "source_rejected"
    except Exception:
        # Never put parser exceptions or file contents into logs or API responses.
        error = "processing_error"

    vectors = None
    if error is None and doc is not None and embeddings and doc.passages:
        try:
            vectors = encode([p.text for p in doc.passages])
        except (ImportError, RuntimeError, OSError, ValueError):
            doc.warnings.append("Embeddings unavailable. Lexical search only.")

    with Session(engine) as db, db.begin():
        job = db.scalar(
            select(SourceFile)
            .where(
                SourceFile.id == source.id,
                SourceFile.tenant_id == source.tenant_id,
                SourceFile.attempts == source.attempts,
                SourceFile.status == "processing",
            )
            .with_for_update()
        )
        if job is None:
            return True  # A later lease owns this file.
        if error is None and doc is not None:
            db.add_all(
                Passage(
                    tenant_id=job.tenant_id,
                    file_id=job.id,
                    bge_small_v15=vectors[i] if vectors else None,
                    **asdict(p),
                )
                for i, p in enumerate(doc.passages)
            )
            job.pages = doc.page_count
            job.warnings = doc.warnings
            job.passage_count = len(doc.passages)
            job.status = "ready"
        elif error == "processing_error" and job.attempts < MAX_ATTEMPTS:
            job.status = "queued"
            job.available_at = datetime.now(UTC) + timedelta(seconds=2**job.attempts)
        else:
            job.status = "failed"
            job.error = error
        db.add(
            AuditEvent(
                tenant_id=job.tenant_id,
                actor_id=job.uploaded_by,
                request_id=job.request_id,
                action=f"worker.{job.status}",
                target_id=job.id,
            )
        )
        _WORKER_LOG.info(
            json.dumps(
                {
                    "event": "ingest_job",
                    "file_id": str(job.id),
                    "status": job.status,
                    "attempts": job.attempts,
                    "passages": job.passage_count or 0,
                    "error": job.error,
                    "duration_ms": round((time.perf_counter() - started) * 1000, 2),
                },
                separators=(",", ":"),
            )
        )
    return True


def main():
    settings = WorkerSettings()
    engine = settings.connect()
    try:
        while True:
            try:
                if not run_one(engine, embeddings=settings.enable_embeddings):
                    time.sleep(1)
            except SQLAlchemyError:
                logging.error("Database operation failed. Unfinished leases are reclaimable.")
                time.sleep(5)
    finally:
        engine.dispose()


if __name__ == "__main__":
    main()
