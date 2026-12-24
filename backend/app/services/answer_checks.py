"""Conservative guards for model answers after retrieval and before release."""

import re

from ml.inference.retrieval import terms

from .evidence import (
    TAG,
    VerifiedDraft,
    _normalize_span,
    _split_claims,
    _split_source_sentences,
    verify_grounded_draft,
)
from .policy import ACTIVITY_ANCHORS

_GENERIC = set(
    "please tell give explain describe show name does say states state required require must "
    "our their company organisation organization document policy according information record "
    "records guidance source data much many number percentage percent when where why which "
    "scope year date years days weeks months that these those them its".split()
)
_SCOPE = re.compile(r"\bscope\s*([123])\b", re.I)
_QUANTITY = re.compile(
    r"\b(?:\d+(?:[.,]\d+)*|zero|one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve)\b",
    re.I,
)


# Normalize only for question alignment. Source and answer text still have to
# match verbatim, including qualifiers, numbers and units.
_ACTIONS = {
    "approve": r"approv(?:e[ds]?|ing)|authori[sz](?:e[ds]?|ing)|sign(?:s|ed|ing)? off",
    "draft": r"draft(?:s|ed|ing)?|writ(?:es?|ing|ten)|wrote|author(?:s|ed|ing)?",
    "review": r"review(?:s|ed|ing)?",
    "verify": r"verif(?:y|ies|ied|ying)",
    "submit": r"submit(?:s|ted|ting)?|fil(?:e[ds]?|ing)",
    "record": r"record(?:s|ed|ing)?|log(?:s|ged|ging)?",
    "inspect": r"inspect(?:s|ed|ing)?",
    "measure": r"measur(?:e[ds]?|ing)|weigh(?:s|ed|ing)?",
}
_ACTION_PATTERNS = {name: re.compile(rf"\b(?:{forms})\b", re.I) for name, forms in _ACTIONS.items()}
_ACTOR = re.compile(
    r"\b(?:who|which (?:team|department|person|role))\s+"
    r"(?:(?:can|may|must|shall|should|will|is responsible for|is required to)\s+)?",
    re.I,
)


def _topic(text):
    words = set()
    for word in terms(text):
        if word in _GENERIC or word.isdigit():
            continue
        if word in {"weight", "weights", "measurement", "measurements"}:
            words.add("measure")
            continue
        action = next(
            (name for name, pattern in _ACTION_PATTERNS.items() if pattern.fullmatch(word)), None
        )
        words.add(action or word.removesuffix("s"))
    return words


def _actor_supported(question, claims):
    """An action in a different record or about another subject cannot establish a role."""
    for request in _ACTOR.finditer(question):
        for action, pattern in _ACTION_PATTERNS.items():
            verb = pattern.match(question, request.end())
            if not verb:
                continue
            subject = _topic(re.split(r"[,?;]|\band\b", question[verb.end() :], maxsplit=1)[0]) - {
                action
            }
            completed = verb[0].lower().endswith("ed") or verb[0].lower() == "wrote"
            if not any(_actor_claim(pattern, subject, claim, completed) for claim in claims):
                return False
            break
    return True


_DEADLINE = re.compile(
    r"(?:the\s+)?(?:\d|q[1-4]\b|(?:mon|tues|wednes|thurs|fri|satur|sun)day\b|"
    r"(?:jan(?:uary)?|feb(?:ruary)?|march|apr(?:il)?|may|june|july|aug(?:ust)?|"
    r"sept?(?:ember)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)\b|"
    r"(?:end|start|close|deadline|today|tomorrow|yesterday|noon|midnight|next|last|then)\b)",
    re.I,
)


def _actor_claim(pattern, subject, claim, completed):
    for verb in pattern.finditer(claim):
        prefix = claim[: verb.start()].strip()
        suffix = claim[verb.end() :].strip()
        if not prefix or re.search(
            r"\b(?:not|never|cannot|no|without|nobody)\b|n't\b", prefix, re.I
        ):
            continue
        if completed and re.search(
            r"\b(?:could|may|can|must|shall|should|will|would|to)\b", prefix, re.I
        ):
            continue
        # Bind the object to this verb. In "A drafted X and approved Y", X
        # cannot supply the object of approval.
        if re.search(r"\b(?:is|are|was|were|been|be)(?:\s+\w+ly)?$", prefix, re.I):
            agent = re.search(r"\bby\s+(?!no\b|nobody\b)(\w.*)", suffix, re.I)
            if not agent or _DEADLINE.match(agent[1]):
                continue
            obj = prefix
        else:
            obj = re.split(r"[,;]|\b(?:but|while|whereas)\b", suffix, maxsplit=1, flags=re.I)[0]
        if subject.issubset(_topic(obj)):
            return True
    return False


def _missing_detail(question, claim):
    # Never count a citation, a scope identifier or a chemical formula as a measurement.
    q = question.lower()
    body = _SCOPE.sub("", claim.lower())
    if not set(_SCOPE.findall(q)).issubset(_SCOPE.findall(claim)):
        return True
    if re.search(r"\b(?:what|which) year\b", q) and not re.search(r"\b(?:19|20)\d\d\b", body):
        return True
    if re.search(r"\b(?:what|which) (?:percentage|percent)\b", q) and not re.search(
        r"\d\s*(?:%|percent\b|per cent\b)", body
    ):
        return True
    if re.search(r"\bhow (?:many|much)\b", q):
        # A report year alone cannot establish a count or a duration.
        body = re.sub(r"\b(?:19|20)\d{2}\b", "", body)
        if not _QUANTITY.search(body):
            return True
        duration = re.search(
            r"\bhow many ((?:working |business |calendar )?)(days?|weeks?|months?|years?)\b", q
        )
        if duration:
            unit = duration[2].rstrip("s")
            qualifier = duration[1] or r"(?:(?:working|business|calendar) )?"
            if not re.search(_QUANTITY.pattern + r"[ -]+" + qualifier + unit + r"s?\b", body):
                return True
    # Reuse retrieval’s activity anchors even for questions without the word policy.
    anchors = ACTIVITY_ANCHORS.intersection(terms(question))
    if not anchors.issubset(terms(body)):
        return True
    for literal in re.findall(r'["“]([^"”]+)["”]', q):
        if literal not in claim.lower():
            return True
    return False


def verify_answer(question: str, answer: str, sources: list[str]) -> VerifiedDraft:
    """Only promote complete cited sentences with evidence for explicit question constraints."""
    draft = verify_grounded_draft(answer, sources)
    if not draft.accepted:
        return draft
    claims = []
    for part in _split_claims(answer):
        tags = TAG.findall(part)
        if len(tags) != 1:
            return VerifiedDraft(False, "ambiguous_citation", "")
        text = _normalize_span(TAG.sub("", part))
        if not text:
            return VerifiedDraft(False, "empty_claim", "")
        source = sources[int(tags[0][1:]) - 1]
        sentences = {_normalize_span(s) for s in _split_source_sentences(source)}
        if text not in sentences:
            return VerifiedDraft(False, "incomplete_source_sentence", "")
        claims.append(text)

    # Only inspect the actual claims. An unused sentence in a source cannot fill a gap.
    covered = set()
    clauses = [part for part in re.split(r"[?\n]+", question) if part.strip()]
    for clause in clauses:
        topic = _topic(clause)
        # Require alignment across multiple parts, but allow a standalone paraphrase
        # without shared wording when no explicit constraint contradicts it.
        relevant = claims
        if len(clauses) > 1 or len(claims) > 1:
            relevant = [c for c in claims if not topic or topic.intersection(_topic(c))]
        if not relevant or _missing_detail(clause, " ".join(relevant)):
            return VerifiedDraft(False, "missing_requested_detail", "")
        if not _actor_supported(clause, relevant):
            return VerifiedDraft(False, "missing_requested_role", "")
        covered.update(relevant)
    if set(claims) - covered:
        return VerifiedDraft(False, "unrelated_claim", "")
    return draft
