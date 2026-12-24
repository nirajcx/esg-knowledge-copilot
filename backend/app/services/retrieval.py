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
from backend.app.services.evidence import TAG, _normalize_span
from ml.data_preparation.passages import unsafe
from ml.data_preparation.sft import CPT, CPT_SHA
from ml.inference.assets import ROOT, verify
from ml.inference.embeddings import FILES as BGE_FILES
from ml.inference.embeddings import REVISION as BGE_REVISION
from ml.inference.embeddings import encode
from ml.inference.retrieval import Source, search_sources, terms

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


_FRAMEWORK_RE = re.compile(
    r"\b(?:GRI|BRSR|CSRD|ESRS|TCFD|ISSB|CDP|SBTi|IPCC|GHG\s+Protocol|ISO\s*\d{4,5})\b", re.I
)
_PREDICATE_RE = re.compile(
    r"\b(?:is|are|was|were|be|been|must|shall|should|may|can|could|will|would|"
    r"has|have|had|do|does|did|require[sd]?|appl(?:y|ies|ied)|use[sd]?|report(?:s|ed)?|"
    r"record(?:s|ed)?|dispatch(?:es|ed)?|classif(?:y|ies|ied)|retain(?:s|ed)?|"
    r"keep(?:s)?|kept|draft(?:s|ed)?|approv(?:e[sd]?)|authori[sz](?:e[sd]?)|"
    r"follow(?:s|ed)?|cover(?:s|ed)?|includ(?:e[sd]?)|exclud(?:e[sd]?)|"
    r"mean(?:s)?|equal(?:s|ed)?|logged|track(?:s|ed)?|exceed(?:s|ed)?|"
    r"trigger(?:s|ed)?|occur(?:s|red)?|carr(?:y|ies|ied)|pass(?:es|ed)?|"
    r"remain(?:s|ed)?|replac(?:e[sd]?)|weigh(?:s|ed)?|deliver(?:s|ed)?|"
    r"provid(?:e[sd]?)|set(?:s)?|defin(?:e[sd]?)|list(?:s|ed)?|contain(?:s|ed)?)\b",
    re.I,
)


def is_bare_heading(text: str) -> bool:
    """Detect standalone document title/header lines containing no factual statement."""
    cleaned = " ".join(text.split())
    if not cleaned or "\n" in text.strip() or ":" in cleaned or "%" in cleaned:
        return False
    if re.search(
        r"\b\d+(?:\.\d+)?\s*(?:kg|tonnes?|litres?|kwh|mwh|days?|years?|hours?)\b", cleaned, re.I
    ):
        return False
    words = cleaned.split()
    if len(words) < 2 or len(words) > 12:
        return False
    if _PREDICATE_RE.search(cleaned):
        return False
    alpha = [re.sub(r"^[^A-Za-z]+|[^A-Za-z]+$", "", w) for w in words]
    alpha = [w for w in alpha if len(w) > 2]
    if len(alpha) < 2:
        return False
    titled = sum(1 for w in alpha if w[0].isupper())
    return titled / len(alpha) >= 0.6


def split_clauses(question: str) -> list[str]:
    """Split explicit multi-question prompts into independent clauses without rewriting text."""
    parts = [p.strip() for p in re.split(r"(?<=\?)\s*|\n+|;\s*", question.strip()) if p.strip()]
    return parts or [question.strip()]


def _constraints(clause: str) -> tuple[set[str], set[str]]:
    return (
        set(re.findall(r"\b\d+\b", clause)),
        {re.sub(r"\s+", " ", m.lower()) for m in _FRAMEWORK_RE.findall(clause)},
    )


def _clause_matches(quote: str, clause_numbers: set[str], clause_frameworks: set[str]) -> bool:
    quote_numbers = set(re.findall(r"\b\d+\b", quote))
    if not (clause_numbers <= quote_numbers):
        return False
    if clause_frameworks:
        quote_frameworks = {re.sub(r"\s+", " ", m.lower()) for m in _FRAMEWORK_RE.findall(quote)}
        if not (clause_frameworks <= quote_frameworks):
            return False
    return True


def _dedupe_citations(items: list[Citation]) -> list[Citation]:
    """Drop redundant passages with identical normalized text while keeping first ranked copy."""
    seen: set[str] = set()
    unique: list[Citation] = []
    for item in items:
        norm = _normalize_span(item.quote).casefold()
        if norm in seen:
            continue
        seen.add(norm)
        unique.append(item)
    return unique


def eligible(db, user, question, *, shared=False, tenant=True, prose=False):
    items = {}
    if tenant:
        items = {p.id: citation(p, name, digest) for p, name, digest in records(db, user)}
    if shared:
        items.update(shared_library())
    if prose:
        # Apply eligibility before the two-passage prompt limit, including dense hits.
        # For multi-clause questions, a passage may satisfy ANY single clause's
        # numbers/frameworks so Clause A's numbers never drop Clause B's document.
        clauses = split_clauses(question)
        constraints = [_constraints(c) for c in clauses]
        items = {
            key: c
            for key, c in items.items()
            if c.row is None
            and c.quote.strip()
            and not is_bare_heading(c.quote)
            and not unsafe(c.quote)
            and "<|" not in c.quote
            and not TAG.search(c.quote)
            and (
                not constraints
                or any(_clause_matches(c.quote, nums, fws) for nums, fws in constraints)
            )
        }
    return items


@lru_cache(maxsize=1)
def shared_vectors():
    """Load the checksum-verified offline BGE matrix for shared training passages only."""
    import torch

    directory = ROOT / "data/training" / CPT
    manifest_path = directory / "shared_bge_small_v15.json"
    if not manifest_path.exists():
        return None
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    if (
        manifest.get("cpt_sha256") != CPT_SHA
        or manifest.get("bge_revision") != BGE_REVISION
        or manifest.get("bge_model_sha256") != BGE_FILES["model.safetensors"]
        or manifest.get("vectors_file") != "shared_bge_small_v15.f32"
    ):
        raise ValueError("Shared vector index does not match pinned CPT or BGE archive")
    vector_path = directory / manifest["vectors_file"]
    verify(vector_path, manifest["vectors_sha256"])
    count, dim = int(manifest["count"]), int(manifest["dim"])
    ids = [UUID(key) for key in manifest["ids"]]
    if len(ids) != count or vector_path.stat().st_size != count * dim * 4:
        raise ValueError("Shared vector index shape mismatch")
    matrix = torch.frombuffer(bytearray(vector_path.read_bytes()), dtype=torch.float32).reshape(
        count, dim
    )
    return ids, matrix


def semantic_shared(question, items, *, max_distance=0.35, limit=8):
    """Exact cosine scan over the immutable shared training index (no ANN post-filtering)."""
    import torch

    loaded = shared_vectors()
    if loaded is None:
        return []
    ids, matrix = loaded
    query = torch.tensor(encode([question], query=True)[0], dtype=torch.float32)
    # Both query and index vectors are L2-normalized, so cosine distance = 1 - dot.
    distances = 1.0 - torch.mv(matrix, query)
    order = torch.argsort(distances)
    hits = []
    for idx in order.tolist():
        if float(distances[idx]) > max_distance:
            break
        key = ids[idx]
        if key in items:
            hits.append(key)
            if len(hits) == limit:
                break
    return hits


def _rank_items(db, user, query_text, items, *, embeddings, shared, tenant, prose):
    if prose:
        # The eligible pool is a union. A match for one clause must not qualify another.
        numbers, frameworks = _constraints(query_text)
        if numbers or frameworks:
            items = {
                k: c for k, c in items.items() if _clause_matches(c.quote, numbers, frameworks)
            }
    query, anchors = policy_terms(query_text)
    scoped = (
        {key: c for key, c in items.items() if anchors.intersection(terms(c.quote))}
        if anchors
        else items
    )
    if not scoped:
        return []
    sources = [Source(c.filename, str(c.passage_id), c.quote) for c in scoped.values()]
    lexical = [UUID(hit.location) for hit in search_sources(sources, query, limit=8)]
    rankings = [lexical]
    if embeddings and tenant and scoped:
        try:
            rankings.append(semantic(db, user, query_text, prose=prose))
        except (ImportError, RuntimeError, OSError, ValueError):
            pass
    if embeddings and shared and scoped:
        try:
            rankings.append(semantic_shared(query_text, scoped))
        except (ImportError, RuntimeError, OSError, ValueError):
            pass
    return _dedupe_citations([scoped[key] for key in fuse(*rankings) if key in scoped])


def _select_multi_clause(ranked_per_clause: list[list[Citation]], limit: int = 2) -> list[Citation]:
    """Pick the best distinct evidence for each clause, preferring distinct files."""
    selected: list[Citation] = []
    seen_ids: set[UUID] = set()
    seen_norms: set[str] = set()
    used_files: set[UUID] = set()

    # Pass 1: one best hit per clause, preferring a distinct file_id.
    for ranked in ranked_per_clause:
        if len(selected) >= limit:
            break
        pick = next(
            (
                c
                for c in ranked
                if c.passage_id not in seen_ids
                and _normalize_span(c.quote).casefold() not in seen_norms
                and c.file_id not in used_files
            ),
            None,
        ) or next(
            (
                c
                for c in ranked
                if c.passage_id not in seen_ids
                and _normalize_span(c.quote).casefold() not in seen_norms
            ),
            None,
        )
        if pick is not None:
            selected.append(pick)
            seen_ids.add(pick.passage_id)
            seen_norms.add(_normalize_span(pick.quote).casefold())
            used_files.add(pick.file_id)

    # Pass 2: if a clause yielded no unique hit, fill remaining budget from top overall hits.
    if len(selected) < limit:
        for ranked in ranked_per_clause:
            for c in ranked:
                norm = _normalize_span(c.quote).casefold()
                if c.passage_id in seen_ids or norm in seen_norms:
                    continue
                selected.append(c)
                seen_ids.add(c.passage_id)
                seen_norms.add(norm)
                if len(selected) >= limit:
                    return selected
    return selected


def _tenant_search(db, user, question, embeddings):
    """Rank authorized text first. Materialize full citations only for the final hits."""
    query, anchors = policy_terms(question)
    rows = db.execute(select(Passage.id, Passage.text).where(authorized(user)).order_by(Passage.id))
    sources = {
        key: Source("", str(key), quote)
        for key, quote in rows
        if not anchors or anchors.intersection(terms(quote))
    }
    lexical = [UUID(hit.location) for hit in search_sources(sources.values(), query, limit=8)]
    rankings = [lexical]
    if embeddings and sources:
        try:
            rankings.append(semantic(db, user, question, prose=False))
        except (ImportError, RuntimeError, OSError, ValueError):
            pass
    ordered_ids = [key for key in fuse(*rankings) if key in sources]
    seen_norms: set[str] = set()
    ids: list[UUID] = []
    for key in ordered_ids:
        norm = _normalize_span(sources[key].quote).casefold()
        if norm in seen_norms:
            continue
        seen_norms.add(norm)
        ids.append(key)
        if len(ids) == 2:
            break
    if not ids:
        return []
    # An access change or deletion between ranking and hydration must fail closed.
    selected = db.execute(
        select(Passage, SourceFile.filename, SourceFile.sha256)
        .join(SourceFile, SourceFile.id == Passage.file_id)
        .where(authorized(user), Passage.id.in_(ids))
        .execution_options(populate_existing=True)
    )
    hits = {
        p.id: citation(p, name, digest)
        for p, name, digest in selected
        if p.text == sources[p.id].quote
    }
    return [hits[key] for key in ids if key in hits]


def retrieve(
    db, user, question, *, embeddings=False, shared=False, tenant=True, prose=False, items=None
):
    clauses = split_clauses(question)
    if items is None and tenant and not shared and not prose and len(clauses) == 1:
        return _tenant_search(db, user, question, embeddings)
    if items is None:
        items = eligible(db, user, question, shared=shared, tenant=tenant, prose=prose)
    if len(clauses) >= 2:
        ranked_per_clause = [
            _rank_items(
                db,
                user,
                clause,
                items,
                embeddings=embeddings,
                shared=shared,
                tenant=tenant,
                prose=prose,
            )
            for clause in clauses[:2]
        ]
        return _select_multi_clause(ranked_per_clause, limit=2)
    return _rank_items(
        db, user, question, items, embeddings=embeddings, shared=shared, tenant=tenant, prose=prose
    )[:2]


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
