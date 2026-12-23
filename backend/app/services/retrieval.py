"""Resolve source identities before ranking. Never cache user questions or tenant text."""

import json
import re
from functools import lru_cache
from urllib.parse import urlencode
from uuid import NAMESPACE_URL, UUID, uuid5
from zipfile import ZipFile

from pydantic import BaseModel
from sqlalchemy import select

from backend.app.db.access import visible_files
from backend.app.db.models import Passage, SourceFile
from backend.app.services.evidence import TAG
from ml.data_preparation.passages import unsafe
from ml.data_preparation.sft import CPT, CPT_SHA
from ml.inference.assets import ROOT, verify
from ml.inference.embeddings import encode
from ml.inference.retrieval import Index, Source, terms

from .policy import policy_terms


class Citation(BaseModel):
    file_id: UUID
    passage_id: UUID
    filename: str
    sha256: str
    page: int | None
    sheet: str | None
    row: int | None
    section: str | None = None
    quote: str
    open_url: str
    shared: bool = False


def authorized(user):
    ready = visible_files(user).where(SourceFile.status == "ready").with_only_columns(SourceFile.id)
    return (Passage.tenant_id == user.tenant_id) & Passage.file_id.in_(ready)


def records(db, user, *, tables=False):
    query = (
        select(Passage, SourceFile.filename, SourceFile.sha256)
        .join(SourceFile, SourceFile.id == Passage.file_id)
        .where(authorized(user))
    )
    if tables:
        query = query.where(Passage.row.is_not(None))
    return db.execute(query.order_by(Passage.id))


def citation(passage, name, digest):
    locator = (
        {"page": passage.page} if passage.page else {"sheet": passage.sheet, "row": passage.row}
    )
    return Citation(
        file_id=passage.file_id,
        passage_id=passage.id,
        filename=name,
        sha256=digest,
        page=passage.page,
        sheet=passage.sheet,
        row=passage.row,
        section=passage.section,
        quote=passage.text,
        open_url=f"/api/files/{passage.file_id}/view?{urlencode(locator)}",
    )


@lru_cache(maxsize=1)
def shared_library() -> dict[UUID, Citation]:
    """Opt-in, internal, immutable corpus. Exclude validation and all uploaded records."""
    path = ROOT / "data/training" / CPT / "esg_cpt.zip"
    verify(path, CPT_SHA)
    with ZipFile(path) as archive:
        manifest = json.loads(archive.read("manifest.json"))["sources"]
        rows = archive.read("domain_train.jsonl").splitlines()
    result = {}
    for line in rows:
        row = json.loads(line)
        name = row["source_file"]
        checksum = manifest[name]["sha256"]
        key = uuid5(NAMESPACE_URL, f"{CPT_SHA}/{row['id']}")
        result[key] = Citation(
            file_id=uuid5(NAMESPACE_URL, checksum),
            passage_id=key,
            filename=name,
            sha256=checksum,
            page=row["page"],
            sheet=None,
            row=None,
            section=row.get("section"),
            quote=row["text"],
            open_url=f"/api/shared/{key}",
            shared=True,
        )
    return result


def semantic(db, user, question, *, prose):
    vector = encode([question], query=True)[0]
    distance = Passage.bge_small_v15.cosine_distance(vector)
    # Exact scan of the permitted rows. Avoid ANN post-filtering on the demo corpus.
    query = (
        select(Passage.id)
        .where(authorized(user), distance <= 0.35)
        .order_by(distance, Passage.id)
        .limit(8)
    )
    if prose:
        query = query.where(Passage.row.is_(None))
    return db.scalars(query).all()


def fuse(*rankings):
    """Reciprocal rank fusion avoids comparing cosine and BM25 score magnitudes."""
    scores = {}
    for ranking in rankings:
        for rank, key in enumerate(ranking, 1):
            scores[key] = scores.get(key, 0) + 1 / (60 + rank)
    return sorted(scores, key=scores.get, reverse=True)


def eligible(db, user, question, *, shared=False, tenant=True, prose=False):
    items = {}
    if tenant:
        items = {p.id: citation(p, name, digest) for p, name, digest in records(db, user)}
    if shared:
        items.update(shared_library())
    if prose:
        # Apply eligibility before the two-passage prompt limit, including dense hits.
        numbers = set(re.findall(r"\b\d+\b", question))
        items = {
            key: c
            for key, c in items.items()
            if c.row is None
            and c.quote.strip()
            and not unsafe(c.quote)
            and "<|" not in c.quote
            and not TAG.search(c.quote)
            and numbers <= set(re.findall(r"\b\d+\b", c.quote))
        }
    return items


def retrieve(
    db, user, question, *, embeddings=False, shared=False, tenant=True, prose=False, items=None
):
    if items is None:
        items = eligible(db, user, question, shared=shared, tenant=tenant, prose=prose)
    query, anchors = policy_terms(question)
    if anchors:
        items = {key: c for key, c in items.items() if anchors.intersection(terms(c.quote))}
    sources = [Source(c.filename, str(c.passage_id), c.quote) for c in items.values()]
    lexical = [UUID(hit.location) for hit in Index(sources).search(query, limit=8)]
    dense = []
    if embeddings and tenant and items:
        try:
            dense = semantic(db, user, question, prose=prose)
        except (ImportError, RuntimeError, OSError, ValueError):
            pass
    return [items[key] for key in fuse(lexical, dense) if key in items][:2]


def verify_quotes(db, user, sources):
    """Recheck access and all source coordinates after generation, before returning a claim."""
    tenant_ids = [c.passage_id for c in sources if not c.shared]
    current = {}
    if tenant_ids:
        query = (
            select(Passage, SourceFile.filename, SourceFile.sha256)
            .join(SourceFile, SourceFile.id == Passage.file_id)
            .where(authorized(user), Passage.id.in_(tenant_ids))
        )
        current = {
            p.id: citation(p, name, digest)
            for p, name, digest in db.execute(query.execution_options(populate_existing=True))
        }
    return bool(sources) and all(
        (shared_library() if c.shared else current).get(c.passage_id) == c for c in sources
    )
