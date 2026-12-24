"""Conservative guards for model answers after retrieval and before release."""

import re

from ml.inference.retrieval import terms

from .evidence import (
    TAG,
    VerifiedDraft,
    _normalize_span,
    _split_claims,
    _split_source_sentences,
    repair_citations,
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
    "collect": r"collect(?:s|ed|ing)?",
    "inspect": r"inspect(?:s|ed|ing)?",
    "measure": r"measur(?:e[ds]?|ing)|weigh(?:s|ed|ing)?",
}
_ACTION_PATTERNS = {name: re.compile(rf"\b(?:{forms})\b", re.I) for name, forms in _ACTIONS.items()}
_ACTOR = re.compile(
    r"\b(?:who|which (?:team|department|person|role|contractor|vendor|supplier))\s+"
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


_MONEY = re.compile(
    r"(?:[$£€₹¥]|\b(?:usd|eur|gbp|inr|cad|aud|jpy|cny))\s*\d"
    r"|\d[\d,. ]*\s*(?:million |billion |thousand )?"
    r"(?:usd|eur|gbp|inr|cad|aud|jpy|cny|dollars?|pounds?|euros?|rupees?)\b"
    r"|\b(?:free of charge|no cost|zero cost|at no charge)\b"
)
_TIME = re.compile(
    r"\b(?:(?:19|20)\d{2}|jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|june?|"
    r"july?|aug(?:ust)?|sep(?:tember)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?|"
    r"(?:mon|tues|wednes|thurs|fri|satur|sun)day|yesterday|today|tomorrow|"
    r"before|after|during|upon|within|at noon|midnight|\d{1,2}:\d{2}|\d+\s*[ap]m)\b"
)
_GASES = tuple(
    re.compile(rf"\b(?:{name}|{formula})\b")
    for name, formula in (
        ("methane", "ch4"),
        ("carbon dioxide", "co2"),
        ("nitrous oxide", "n2o"),
        ("sulfur hexafluoride", "sf6"),
    )
)
_LOCATION = re.compile(
    r"\b(?:at|in|for)\s+(?:the\s+)?(?:site |plant |facility |station )?"
    r"([A-Z][a-z]+(?:-[A-Za-z0-9]+)?)\b"
)


def _normalized_question(question):
    q = question.lower()
    for rank, word in enumerate(("first", "second", "third"), 1):
        q = re.sub(rf"\b{word} (?:emissions? )?scope\b", f"scope {rank}", q)
    return q


def _requested_fact_missing(question, claim):
    """Check specific attributes in a single claim, never in the unused evidence."""
    q, body = _normalized_question(question), claim.lower()
    if re.search(
        r"\b(?:what (?:was|is|were|are) (?:the )?(?:\w+ ){0,3}(?:cost|price|fee)s?|"
        r"how much (?:did .* cost|was (?:paid|spent)))\b(?! (?:policy|method|rule|formula|definition))",
        q,
    ):
        if not _MONEY.search(body):
            return True
    if re.search(r"\bwhen did\b", q) and not _TIME.search(body):
        return True
    # Treat the ordinal as part of the subject. An earlier event is not evidence
    # for the same event on a later asset.
    for ordinal, noun in re.findall(
        r"(?<!-)\b(first|second|third|fourth|fifth|sixth|seventh|eighth|ninth|tenth)\s+([a-z]+)\b",
        q,
    ):
        if noun in {"of", "to", "is", "are", "was", "were"}:
            continue
        if not re.search(rf"\b{ordinal}\s+{noun}\b", body):
            return True
    if any(gas.search(q) and not gas.search(body) for gas in _GASES):
        return True
    for name in _LOCATION.findall(question):
        if name not in {"Scope", "Site", "Plant", "Facility", "Station"} and not re.search(
            rf"\b{re.escape(name)}\b", claim, re.I
        ):
            return True
    return False


def _missing_detail(question, claim):
    # Never count a citation, a scope identifier or a chemical formula as a measurement.
    q = _normalized_question(question)
    if not set(_SCOPE.findall(q)).issubset(_SCOPE.findall(claim)):
        return True
    body = _SCOPE.sub("", claim.lower())
    if re.search(r"\bwhen\b", q) and re.search(r"\bwhere\b", q):
        if not re.search(r"\b(?:in|on|at|into|under|inside|within)\b", body):
            return True
        if not (
            _TIME.search(body)
            or re.search(
                r"\b(?:each|every|daily|weekly|monthly|quarterly|annually|yearly|once|twice|per|if|following)\b",
                body,
            )
        ):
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
        if all(_requested_fact_missing(clause, claim) for claim in relevant):
            return VerifiedDraft(False, "missing_requested_detail", "")
        if not _actor_supported(clause, relevant):
            return VerifiedDraft(False, "missing_requested_role", "")
        covered.update(relevant)
    if set(claims) - covered:
        return VerifiedDraft(False, "unrelated_claim", "")
    return draft


def verify_with_repair(question: str, answer: str, sources: list[str]) -> VerifiedDraft:
    """Experimental two-record recovery. Keep raw acceptance and repaired output distinct."""
    raw = verify_answer(question, answer, sources)
    if raw.reason != "missing_citation" or len(sources) != 2:
        return raw
    clauses = [c.strip() for c in re.split(r"[?\n]+", question) if c.strip()]
    if len(clauses) != 2:
        return raw
    repaired = repair_citations(answer, sources)
    if not repaired.accepted or not repaired.repaired or len(repaired.citation_indices) != 2:
        return raw
    ordered = [sources[i] for i in repaired.citation_indices]
    # Re-check remapped tags against the same source order the user would see.
    checked = verify_answer(question, repaired.answer, ordered)
    if not checked.accepted:
        return raw
    parts = _split_claims(repaired.answer)
    if len(parts) != 2:
        return raw
    # Require a unique pairing. Shared context alone cannot resolve both questions.
    matches = []
    for clause, other in (clauses, clauses[::-1]):
        distinct = _topic(clause) - _topic(other)
        valid = [
            i
            for i, part in enumerate(parts)
            if distinct.intersection(_topic(TAG.sub("", part)))
            and verify_answer(clause, part, ordered).accepted
        ]
        if len(valid) != 1:
            return raw
        matches.extend(valid)
    return repaired if len(set(matches)) == 2 else raw


def generate_checked(question, sources, generate, *, allow_repair=False):
    """Apply the same optional citation recovery in chat and Studio before normal checks."""
    from ml.inference.local import respond

    repaired = False

    def invoke(messages):
        nonlocal repaired
        text = generate(messages)
        if not allow_repair or len(sources) != 2:
            return text
        trial = verify_with_repair(question, text, [s.quote for s in sources])
        if not trial.repaired:
            return text
        repaired = True
        # respond() validates numeric claims against the original prompt numbering.
        return TAG.sub(
            lambda m: f"[S{trial.citation_indices[int(m[1][1:]) - 1] + 1}]", trial.answer
        )

    reply = respond(question, sources, invoke)
    return reply, repaired and reply.status == "candidate"
