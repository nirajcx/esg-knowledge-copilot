"""Offline owner maintenance for previously ingested passages with no embedding."""

from itertools import groupby

from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.app.core.config import OwnerSettings
from backend.app.db.models import Passage
from ml.inference.embeddings import encode


def backfill(engine):
    count = 0
    while True:
        with Session(engine) as db, db.begin():
            rows = db.scalars(
                select(Passage)
                .where(Passage.bge_small_v15.is_(None))
                .order_by(Passage.tenant_id, Passage.id)
                .limit(32)
                .with_for_update(skip_locked=True)
            ).all()
            if not rows:
                return count

            for _, group in groupby(rows, key=lambda p: p.tenant_id):
                items = list(group)
                for p, vector in zip(items, encode([p.text for p in items]), strict=True):
                    p.bge_small_v15 = vector
                    count += 1


if __name__ == "__main__":
    print(f"Embedded {backfill(OwnerSettings().connect())} passages")
