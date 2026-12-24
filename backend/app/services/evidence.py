"""Deterministic checks for factual replies using already authorized retrieval results."""

import re
from dataclasses import dataclass
from typing import Literal


@dataclass(frozen=True)
class Evidence:
    text: str
    reporting_year: int | None = None


@dataclass(frozen=True)
class CheckedReply:
    status: Literal["candidate", "not_found", "needs_clarification", "unsupported"]
    answer: str
    reason: str
    citations: tuple[str, ...] = ()


TAG = re.compile(r"\[(S[1-9][0-9]*)\]")
_NUMBER_RE = re.compile(r"(?<!\w)[+-]?\d+(?:,\d{3})*(?:\.\d+)?%?")
_NEG_COND_RE = re.compile(
    r"\b(?:not|no|never|cannot|can't|must not|shall not|excluded|excludes|exclude|"
    r"except|unless|only|subject to|provided that|whereas|however|although|if|"
    r"until|before|after|because|due to|estimated|unverified|provisional|pending|approximate|approximately)\b",
    re.I,
)
_OBLIGATION_RE = re.compile(r"\b(?:must|shall|required|mandatory|may|should|optional)\b", re.I)


@dataclass(frozen=True)
class VerifiedDraft:
    accepted: bool
    reason: str
    answer: str
    citation_indices: tuple[int, ...] = ()
    repaired: bool = False


def repair_citations(answer: str, sources: list[str]) -> VerifiedDraft:
    """Safely restore missing inline [Si] tags ONLY for unambiguous exact verbatim spans.

    Never attaches citations using semantic similarity, never accepts paraphrases,
    and rejects claims that match more than one source ambiguously or drop any
    number, negation, exception, condition, or obligation. Callers MUST track
    repaired replies separately from raw accepted model answers.
    """
    if not answer or not answer.strip():
        return VerifiedDraft(False, "empty_claim", "")
    if not sources:
        return VerifiedDraft(False, "no_evidence", "")

    raw_claims = _split_claims(answer)
    if not raw_claims:
        return VerifiedDraft(False, "empty_claim", "")

    repaired_sentences: list[str] = []
    used_indices: list[int] = []
    restored_any = False

    for part in raw_claims:
        tags = TAG.findall(part)
        had_tag = bool(tags)
        claim_body = TAG.sub("", part).strip().strip('"').strip("\u201c\u201d").strip()
        if not claim_body:
            return VerifiedDraft(False, "invalid_citation", "")
        if re.search(r"\[\s*s", claim_body, re.I):
            return VerifiedDraft(False, "invalid_citation", "")
        claim_norm = _normalize_span(claim_body)
        if len(claim_norm) < 12:
            return VerifiedDraft(False, "unsupported_paraphrase", "")

        hits: list[int] = []
        cond_blocked = False
        num_blocked = False
        for idx, src in enumerate(sources):
            if not src.strip():
                continue
            if set(_NUMBER_RE.findall(claim_body)) - set(_NUMBER_RE.findall(src)):
                num_blocked = True
                continue
            for src_sent in _split_source_sentences(src):
                src_sent_norm = _normalize_span(src_sent)
                if claim_norm == src_sent_norm:
                    hits.append(idx)
                    break
                if claim_norm in src_sent_norm:
                    if not _conditions_preserved(claim_norm, src_sent_norm):
                        cond_blocked = True
        hits = list(dict.fromkeys(hits))
        if not hits:
            if cond_blocked:
                return VerifiedDraft(False, "negation_or_condition_change", "")
            if num_blocked:
                return VerifiedDraft(False, "numeric_inconsistency", "")
            return VerifiedDraft(False, "unsupported_paraphrase", "")
        if len(hits) > 1:
            return VerifiedDraft(False, "ambiguous_source", "")

        idx = hits[0]
        if tags and tags != [f"S{idx + 1}"]:
            return VerifiedDraft(False, "invalid_citation", "")
        if not had_tag:
            restored_any = True
        if idx not in used_indices:
            used_indices.append(idx)
        remapped = used_indices.index(idx) + 1
        ending = "." if not claim_body.endswith((".", "!", "?")) else ""
        repaired_sentences.append(f"{claim_body}{ending} [S{remapped}]")

    if not repaired_sentences:
        return VerifiedDraft(False, "empty_claim", "")
    return VerifiedDraft(
        True,
        "repaired_unambiguous_citation" if restored_any else "verified_verbatim_claims",
        " ".join(repaired_sentences),
        tuple(used_indices),
        repaired=restored_any,
    )


def _normalize_span(text: str) -> str:
    text = text.replace("\u201c", '"').replace("\u201d", '"')
    text = text.replace("\u2018", "'").replace("\u2019", "'")
    text = re.sub(r"\s+", " ", text).strip()
    return text.rstrip(".")


def _split_claims(answer: str) -> list[str]:
    parts = [
        p.strip()
        for p in re.split(
            r"\n+|(?<=[.!?])\s+(?=[A-Z\"'\u201c])|(?<=S[1-9]\])\s+(?=[A-Z\"'\u201c])|(?<=S[1-9][0-9]\])\s+(?=[A-Z\"'\u201c])",
            answer.strip(),
        )
    ]
    return [p for p in parts if p]


def _split_source_sentences(text: str) -> list[str]:
    parts = [p.strip() for p in re.split(r"\n+|(?<=[.!?])\s+", text.strip())]
    return [p for p in parts if p]


def _conditions_preserved(claim_norm: str, source_sentence_norm: str) -> bool:
    """Reject a shortened excerpt that strips a negation, exception or obligation word."""
    claim_neg = {m.lower() for m in _NEG_COND_RE.findall(claim_norm)}
    src_neg = {m.lower() for m in _NEG_COND_RE.findall(source_sentence_norm)}
    if not src_neg.issubset(claim_neg):
        return False
    claim_obl = {m.lower() for m in _OBLIGATION_RE.findall(claim_norm)}
    src_obl = {m.lower() for m in _OBLIGATION_RE.findall(source_sentence_norm)}
    if not src_obl.issubset(claim_obl):
        return False
    return True


def verify_grounded_draft(answer: str, sources: list[str]) -> VerifiedDraft:
    """Verify multi-sentence and multi-source model drafts against authorized source text.

    Accepts a draft only when every factual sentence cites valid authorized source(s),
    preserves numbers, negations, conditions and obligations, and matches verbatim
    normalized text within its cited source(s). Never accepts paraphrases solely on
    lexical or embedding similarity.
    """
    if not answer or not answer.strip():
        return VerifiedDraft(False, "empty_claim", "")
    if not sources:
        return VerifiedDraft(False, "no_evidence", "")

    raw_claims = _split_claims(answer)
    if not raw_claims:
        return VerifiedDraft(False, "empty_claim", "")

    verified_sentences: list[str] = []
    used_indices: list[int] = []

    for part in raw_claims:
        labels = list(dict.fromkeys(TAG.findall(part)))
        claim_body = TAG.sub("", part).strip().strip('"').strip("\u201c\u201d").strip()
        if not claim_body:
            continue
        if re.search(r"\[\s*s", claim_body, re.I):
            return VerifiedDraft(False, "invalid_citation", "")
        if not labels:
            return VerifiedDraft(False, "missing_citation", "")
        indices: list[int] = []
        for label in labels:
            idx = int(label[1:]) - 1
            if idx < 0 or idx >= len(sources) or not sources[idx].strip():
                return VerifiedDraft(False, "invalid_citation", "")
            indices.append(idx)

        support_text = " ".join(sources[i] for i in indices)
        if set(_NUMBER_RE.findall(claim_body)) - set(_NUMBER_RE.findall(support_text)):
            return VerifiedDraft(False, "numeric_inconsistency", "")

        claim_norm = _normalize_span(claim_body)
        if len(claim_norm) < 12:
            return VerifiedDraft(False, "unsupported_paraphrase", "")

        matched_index: int | None = None
        for idx in indices:
            src_sentences = _split_source_sentences(sources[idx])
            src_norm_full = _normalize_span(sources[idx])
            for src_sent in src_sentences:
                src_sent_norm = _normalize_span(src_sent)
                if claim_norm == src_sent_norm:
                    matched_index = idx
                    break
                if claim_norm in src_sent_norm:
                    if not _conditions_preserved(claim_norm, src_sent_norm):
                        return VerifiedDraft(False, "negation_or_condition_change", "")
                    matched_index = idx
                    break
            if matched_index is not None:
                break
            if claim_norm == src_norm_full:
                matched_index = idx
                break

        if matched_index is None:
            return VerifiedDraft(False, "unsupported_paraphrase", "")

        if matched_index not in used_indices:
            used_indices.append(matched_index)
        remapped = used_indices.index(matched_index) + 1
        ending = "." if not claim_body.endswith((".", "!", "?")) else ""
        verified_sentences.append(f"{claim_body}{ending} [S{remapped}]")

    if not verified_sentences:
        return VerifiedDraft(False, "empty_claim", "")
    return VerifiedDraft(
        True,
        "verified_verbatim_claims",
        " ".join(verified_sentences),
        tuple(used_indices),
    )


def check_reply(
    answer: str,
    records: list[Evidence],
    *,
    requested_year: int | None = None,
    missing_inputs: tuple[str, ...] = (),
) -> CheckedReply:
    """Keep prompt numbering stable. Pass structured year and missing inputs from the caller.

    A candidate still requires verification of claims, units and calculator output.
    Never infer access, applicability or missing values from model text.
    """
    available = {f"S{i}": r for i, r in enumerate(records, 1) if r.text.strip()}
    if not available:
        return CheckedReply("not_found", "No supporting record was found.", "no_evidence")
    if requested_year is not None:
        available = {name: r for name, r in available.items() if r.reporting_year == requested_year}
        if not available:
            return CheckedReply(
                "not_found",
                f"No supporting record was found for {requested_year}.",
                "year_mismatch",
            )
    if missing_inputs:
        return CheckedReply(
            "needs_clarification",
            "Please supply " + ", ".join(missing_inputs) + ".",
            "missing_inputs",
        )
    labels = tuple(dict.fromkeys(TAG.findall(answer)))
    body = TAG.sub("", answer)
    if (
        not labels
        or not body.strip()
        or re.search(r"\[\s*s", body, re.I)
        or any(label not in available for label in labels)
    ):
        return CheckedReply(
            "unsupported", "I could not verify the source references.", "invalid_citation"
        )
    return CheckedReply("candidate", answer, "references_present", labels)
