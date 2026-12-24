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
    "approve": r"approv(?:e[ds]?|ing)|authori[sz](?:e[ds]?|ing)|sign(?:s|ed|ing)?[- ]off",
    "draft": r"draft(?:s|ed|ing)?|writ(?:es?|ing|ten)|wrote|author(?:s|ed|ing)?",
    "review": r"review(?:s|ed|ing)?",
    "verify": r"verif(?:y|ies|ied|ying)",
    "submit": r"submit(?:s|ted|ting)?|fil(?:e[ds]?|ing)",
    "record": r"record(?:s|ed|ing)?|log(?:s|ged|ging)?",
    "collect": r"collect(?:s|ed|ing)?",
    "inspect": r"inspect(?:s|ed|ing)?",
    "measure": r"measur(?:e[ds]?|ing)|weigh(?:s|ed|ing)?",
    "build": r"build(?:s|ing)?|built|construct(?:s|ed|ing)?|install(?:s|ed|ing)?",
    "design": r"design(?:s|ed|ing)?",
}
_ACTION_PATTERNS = {name: re.compile(rf"\b(?:{forms})\b", re.I) for name, forms in _ACTIONS.items()}
_ACTOR = re.compile(
    r"\b(?:who|which (?:[\w-]+\s+){0,2}(?:team|department|person|role|contractor|vendor|"
    r"supplier|firm|company|agency|consultant|auditor|provider|operator|partner))\s+"
    r"(?:(?:can|may|must|shall|should|will|is responsible for|is required to)\s+)?",
    re.I,
)


def _topic(text):
    words = set()
    for word in terms(text):
        if not word or word in _GENERIC or word.isdigit():
            continue
        if word in {"weight", "weights", "measurement", "measurements"}:
            words.add("measure")
            continue
        if word in {"delivery", "deliveries", "delivered", "delivers", "deliver"}:
            words.add("deliver")
            continue
        action = next(
            (name for name, pattern in _ACTION_PATTERNS.items() if pattern.fullmatch(word)), None
        )
        stem = action or word.removesuffix("s")
        if stem:
            words.add(stem)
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


_ROLE_REQUIRE_NOUNS = {
    "approve": r"(?:approval|sign[- ]off|authori[sz]ation)",
    "review": r"review",
    "verify": r"verification",
}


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
    # Also recognize "<object> require[s] <CapitalizedRole> sign-off/approval/review/verification".
    action_name = next((n for n, p in _ACTION_PATTERNS.items() if p is pattern), None)
    noun_pat = _ROLE_REQUIRE_NOUNS.get(action_name) if action_name else None
    if noun_pat and not completed:
        req = re.compile(
            rf"([^,;.]+?)\s+\brequire[sd]?\s+(?!no\b|nobody\b|not\b)([A-Z][\w&/-]*(?:\s+[A-Z][\w&/-]*){{0,3}})\s+{noun_pat}\b"
        )
        for m in req.finditer(claim):
            if re.search(r"\b(?:not|never|cannot|no|without)\b|n't\b", m[1], re.I):
                continue
            if subject.issubset(_topic(m[1])):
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
_CURRENCY_ALIASES = {
    "usd": r"(?:\$|usd\b|dollars?\b)",
    "eur": r"(?:€|eur\b|euros?\b)",
    "gbp": r"(?:£|gbp\b|pounds?\b)",
    "inr": r"(?:₹|inr\b|rupees?\b)",
    "jpy": r"(?:¥|jpy\b|yen\b)",
    "cad": r"\bcad\b",
    "aud": r"\baud\b",
    "chf": r"\bchf\b",
    "cny": r"\bcny\b",
}
_UNIT_ALIASES = {
    "kwh": r"\bkwh\b",
    "mwh": r"\bmwh\b",
    "wh": r"\bwh\b",
    "kg": r"\b(?:kg|kilograms?)\b",
    "tonne": r"\b(?:metric\s+tonnes?|tonnes?|tco2e)\b",
    "short_ton": r"\bshort\s+tons?\b",
    "litre": r"\b(?:litres?|liters?|l)\b",
    "kilolitre": r"\b(?:kilolitres?|kiloliters?|kl)\b",
    "cubic_metre": r"\b(?:cubic\s+metres?|cubic\s+meters?|m3|m³)\b",
    "km": r"\b(?:km|kilometres?|kilometers?)\b",
    "mile": r"\bmiles?\b",
}
_CAUSAL_Q_RE = re.compile(r"\b(?:why|what caused|reason(?:s)? for|cause of)\b", re.I)
_CAUSAL_CLAIM_RE = re.compile(
    r"\b(?:because|due to|caused by|as a result of|resulting from|"
    r"driven by|owing to|triggers?|leads? to|results? in)\b",
    re.I,
)
_EXCLUSION_Q_RE = re.compile(
    r"\b(?:what is (?:excluded|prohibited|forbidden|exempt)|which .+ (?:excluded|prohibited|forbidden|exempt))\b",
    re.I,
)
_EXCLUSION_CLAIM_RE = re.compile(
    r"\b(?:not|no|never|cannot|prohibit(?:s|ed|ing)?|forbid(?:s|den|ding)?|ban(?:s|ned|ning)?|"
    r"exclud(?:e[ds]?|ing)|exempt(?:s|ed|ing)?|outside)\b",
    re.I,
)
_YEAR_RE = re.compile(r"\b(?:19|20)\d{2}\b")
_SITE_NOUN = (
    r"(?:Hub|Plant|Mill|Depot|Yard|Lab|Annex|Office|Branch|Site|Facility|"
    r"Station|Terminal|Factory|Warehouse|Campus|Center|Centre)"
)
_LOCATION = re.compile(
    r"\b(?:at|in|for)\s+(?:the\s+)?(?:site |plant |facility |station )?"
    r"([A-Z][a-z]+(?:-[A-Za-z0-9]+)?)(?!(?:'s|\u2019s)\b)\b"
)
_NAMED_SITE = re.compile(rf"\b([A-Z][a-z]+(?:[- ][A-Z][a-z]+)?\s+{_SITE_NOUN})\b")
_ENTITY_MODIFIER = re.compile(
    r"\bthe\s+([A-Z][a-z]{2,})(?!(?:'s|\u2019s)\b)\s+"
    r"(?!of\b|and\b|or\b|in\b|at\b|for\b|to\b|by\b|is\b|are\b|was\b|were\b)[a-z]{3,}\b"
)
_ENTITY_IGNORE = frozenset(
    {
        "Scope",
        "January",
        "February",
        "March",
        "April",
        "May",
        "June",
        "July",
        "August",
        "September",
        "October",
        "November",
        "December",
        "Monday",
        "Tuesday",
        "Wednesday",
        "Thursday",
        "Friday",
        "Saturday",
        "Sunday",
        "Annual",
        "Monthly",
        "Quarterly",
        "Weekly",
        "Daily",
        "Total",
        "Standard",
        "General",
        "Direct",
        "Indirect",
        "Global",
        "Local",
        "National",
        "Regional",
        "Corporate",
        "Internal",
        "External",
        "Primary",
        "Secondary",
        "Final",
        "Initial",
        "New",
        "Old",
        "First",
        "Second",
        "Third",
        "Fourth",
        "Fifth",
    }
)


def _normalized_question(question):
    q = question.lower()
    for rank, word in enumerate(("first", "second", "third"), 1):
        q = re.sub(rf"\b{word} (?:emissions? )?scope\b", f"scope {rank}", q)
    return q


def _explicit_currency_mismatch(q: str, body: str) -> bool:
    for pattern in _CURRENCY_ALIASES.values():
        if re.search(pattern, q, re.I) and not re.search(pattern, body, re.I):
            return True
    return False


def _explicit_unit_mismatch(q: str, body: str) -> bool:
    for alias in re.findall(
        r"\b(?:in|per)\s+(short\s+tons?|metric\s+tonnes?|cubic\s+met(?:re|er)s?|"
        r"kilolit(?:re|er)s?|kilograms?|kilomet(?:re|er)s?|tonnes?|lit(?:re|er)s?|"
        r"kwh|mwh|wh|kg|kl|km|miles?|m3|m³)\b",
        q,
        re.I,
    ):
        norm = re.sub(r"\s+", " ", alias.lower())
        for pat in _UNIT_ALIASES.values():
            if re.fullmatch(pat, norm, re.I):
                if not re.search(pat, body, re.I):
                    return True
                break
    return False


def _requested_fact_missing(question, claim):
    """Check specific attributes in a single claim, never in the unused evidence."""
    q, body = _normalized_question(question), claim.lower()
    if re.search(
        r"\b(?:what (?:(?:was|is|were|are) (?:the )?)?(?:\w+ ){0,3}(?:cost|price|fee)s?|"
        r"how much (?:did .* cost|was (?:paid|spent)))\b(?! (?:policy|method|rule|formula|definition))",
        q,
    ):
        if not _MONEY.search(body):
            return True
    if _explicit_currency_mismatch(q, body):
        return True
    if _explicit_unit_mismatch(q, body):
        return True
    for yr in _YEAR_RE.findall(q):
        if yr not in body:
            return True
    if _CAUSAL_Q_RE.search(q) and not _CAUSAL_CLAIM_RE.search(body):
        return True
    if _EXCLUSION_Q_RE.search(q) and not _EXCLUSION_CLAIM_RE.search(body):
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
    for site in _NAMED_SITE.findall(question):
        if not re.search(rf"\b{re.escape(site)}\b", claim, re.I):
            return True
    for name in _LOCATION.findall(question):
        if name not in {"Scope", "Site", "Plant", "Facility", "Station"} and not re.search(
            rf"\b{re.escape(name)}\b", claim, re.I
        ):
            return True
    for entity in _ENTITY_MODIFIER.findall(question):
        if entity not in _ENTITY_IGNORE and not re.search(rf"\b{re.escape(entity)}\b", claim, re.I):
            return True
    return False


def assess_claim_support(question: str, answer: str, sources: list[str]) -> dict:
    """Report explicit citation syntax separately from verbatim and question-level support.

    Never treats lexical overlap alone as proof of factual support.
    """
    labels = TAG.findall(answer or "")
    syntax_ok = bool(labels) and all(
        1 <= int(lbl[1:]) <= len(sources) and bool(sources[int(lbl[1:]) - 1].strip())
        for lbl in labels
    )
    verbatim = verify_grounded_draft(answer, sources)
    aligned = verify_answer(question, answer, sources)
    return {
        "citation_syntax_ok": syntax_ok,
        "verbatim_verified": verbatim.accepted,
        "verbatim_reason": verbatim.reason,
        "question_aligned": aligned.accepted,
        "reason": aligned.reason,
    }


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
    clauses = [part for part in re.split(r"[?;\n]+", question) if part.strip()]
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


def _unique_clause_bijection(clauses: list[str], parts: list[str], ordered: list[str]) -> bool:
    """Require each clause to have one strictly stronger, verified matching claim (no ties)."""
    if len(clauses) != 2 or len(parts) != 2:
        return False
    chosen: list[int] = []
    for clause, other in ((clauses[0], clauses[1]), (clauses[1], clauses[0])):
        distinct = _topic(clause) - _topic(other)
        if not distinct:
            return False
        scores = []
        for idx, part in enumerate(parts):
            ov = len(distinct.intersection(_topic(TAG.sub("", part))))
            ok = verify_answer(clause, part, ordered).accepted
            scores.append((ov, ok, idx))
        scores.sort(key=lambda item: item[0], reverse=True)
        top_ov, top_ok, top_idx = scores[0]
        runner_ov = scores[1][0]
        if not top_ok or top_ov == 0 or top_ov <= runner_ov:
            return False
        chosen.append(top_idx)
    return len(set(chosen)) == 2


def verify_with_repair(question: str, answer: str, sources: list[str]) -> VerifiedDraft:
    """Experimental two-record recovery. Keep raw acceptance and repaired output distinct."""
    raw = verify_answer(question, answer, sources)
    if raw.reason != "missing_citation" or len(sources) != 2:
        return raw
    clauses = [c.strip() for c in re.split(r"[?;\n]+", question) if c.strip()]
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
    if not _unique_clause_bijection(clauses, parts, ordered):
        return raw
    return repaired


def synthesize_clauses(question: str, sources: list[str]) -> VerifiedDraft:
    """Deterministic multi-clause verbatim extraction across authorized records.

    Never fabricates or paraphrases claims, never resolves conflicting/ambiguous
    matches silently, and keeps deterministic synthesis strictly separate from
    model-generated text. Callers must label accepted output as extractive.
    """
    clauses = [c.strip() for c in re.split(r"[?;\n]+", question) if c.strip()]
    if len(clauses) < 2 or not sources:
        return VerifiedDraft(False, "not_multi_clause", "")
    matched: list[tuple[int, str]] = []
    missing_clauses: list[int] = []
    for c_idx, clause in enumerate(clauses, 1):
        candidates: list[tuple[int, int, str]] = []
        topic = _topic(clause)
        for s_idx, src in enumerate(sources):
            for sent in _split_source_sentences(src):
                sent_norm = _normalize_span(sent)
                if len(sent_norm) < 12:
                    continue
                ov = len(topic.intersection(_topic(sent)))
                if ov == 0:
                    continue
                tagged = f"{sent} [S{s_idx + 1}]"
                if verify_answer(clause, tagged, sources).accepted:
                    candidates.append((ov, s_idx, sent))
        if not candidates:
            missing_clauses.append(c_idx)
            continue
        candidates.sort(key=lambda item: item[0], reverse=True)
        best_ov = candidates[0][0]
        tied_best = [
            c
            for c in candidates
            if c[0] == best_ov and _normalize_span(c[2]) != _normalize_span(candidates[0][2])
        ]
        if tied_best:
            return VerifiedDraft(False, "ambiguous_clause_evidence", "")
        matched.append((candidates[0][1], candidates[0][2]))
    if not matched:
        return VerifiedDraft(False, "no_supported_clauses", "")
    used_indices: list[int] = []
    rendered: list[str] = []
    for s_idx, sent in matched:
        if s_idx not in used_indices:
            used_indices.append(s_idx)
        remapped = used_indices.index(s_idx) + 1
        ending = "." if not sent.endswith((".", "!", "?")) else ""
        rendered.append(f"{sent}{ending} [S{remapped}]")
    if missing_clauses:
        return VerifiedDraft(
            False,
            "partial_clause_support",
            " ".join(rendered),
            tuple(used_indices),
        )
    return VerifiedDraft(
        True,
        "deterministic_multi_clause_synthesis",
        " ".join(rendered),
        tuple(used_indices),
    )


_SINGLE_CAUTION_RE = re.compile(
    r"\b(?:unless|except\w*|however|instead|overrid\w*|supersed\w*|obsolete|draft|proposed|"
    r"not|never|no longer|incorrect|invalid|example only|only if|subject to|previously|"
    r"formerly|exclud\w*|prohibit\w*)\b",
    re.I,
)
_YES_NO_Q_RE = re.compile(r"^\s*(?:is|are|was|were|can|could|may|should|do|does|did)\b", re.I)
_PURPOSE_Q_RE = re.compile(r"\bpurpose of\b", re.I)
_PURPOSE_ANS_RE = re.compile(
    r"\b(?:purpose|used to|helps?|allows?|gives?|in order to|so that|to (?:compare|measure|track|assess))\b",
    re.I,
)
_DURATION_Q_RE = re.compile(r"\bhow long\b", re.I)
_DURATION_ANS_RE = re.compile(
    r"\b\d+(?:\.\d+)?\s+(?:(?:calendar|working|business|full)\s+)*(?:days?|weeks?|months?|years?|hours?)\b",
    re.I,
)
_CLASSIFY_SCOPE_Q_RE = re.compile(
    r"\b(?:which|what)\s+scope\b|\bassigned to scope\s*[123]\b|\bclassified\b", re.I
)
_SCOPE_ANS_RE = re.compile(r"\bscope\s*[123]\b", re.I)


def _single_clause_answer_type_ok(clause: str, sent: str) -> bool:
    """Ensure a single extracted sentence actually answers the requested question type."""
    if _YES_NO_Q_RE.search(clause):
        return False
    if _PURPOSE_Q_RE.search(clause) and not _PURPOSE_ANS_RE.search(sent):
        return False
    if _DURATION_Q_RE.search(clause) and not _DURATION_ANS_RE.search(sent):
        return False
    if _CLASSIFY_SCOPE_Q_RE.search(clause) and not _SCOPE_ANS_RE.search(sent):
        return False
    # For "Which/What scope covers X?" require every requested noun in the sentence.
    m_scope = re.match(
        r"^\s*(?:which|what)\s+scope\s+(?:normally\s+|usually\s+)?(?:covers?|includes?|contains?)\s+(.+)$",
        clause.strip().rstrip("?."),
        re.I,
    )
    if m_scope:
        wanted = _topic(m_scope[1])
        if wanted and not wanted.issubset(_topic(sent)):
            return False
    return True


def synthesize_single_clause(
    question: str, sources: list[str], *, min_overlap: int = 2, min_ratio: float = 0.5
) -> VerifiedDraft:
    """Conservative single-sentence verbatim extraction over authorized records.

    Promotes one unique, unambiguous verbatim sentence ONLY when:
    - the question is not a yes/no or multi-clause prompt;
    - the source passage has no caution/negation/exception qualifiers;
    - the sentence passes full verify_answer() checks and matches the question type;
    - topic coverage meets minimum overlap and ratio thresholds with no ties.
    Callers MUST label accepted output as mode='extractive' (never model-generated).
    """
    clauses = [c.strip() for c in re.split(r"[?;\n]+", question) if c.strip()]
    if len(clauses) != 1 or not sources:
        return VerifiedDraft(False, "not_single_clause", "")
    clause = clauses[0]
    if _YES_NO_Q_RE.search(clause):
        return VerifiedDraft(False, "unsupported_question_type", "")
    topic = _topic(clause)
    if len(topic) < min_overlap:
        return VerifiedDraft(False, "insufficient_topic", "")
    candidates: list[tuple[int, int, str]] = []
    for s_idx, src in enumerate(sources):
        if _SINGLE_CAUTION_RE.search(src):
            continue
        for sent in _split_source_sentences(src):
            sent_norm = _normalize_span(sent)
            if len(sent_norm) < 12:
                continue
            ov = len(topic.intersection(_topic(sent)))
            if ov < min_overlap or (ov / len(topic)) < min_ratio:
                continue
            if not _single_clause_answer_type_ok(clause, sent):
                continue
            tagged = f"{sent} [S{s_idx + 1}]"
            if verify_answer(clause, tagged, sources).accepted:
                candidates.append((ov, s_idx, sent))
    if not candidates:
        return VerifiedDraft(False, "no_supported_sentence", "")
    candidates.sort(key=lambda item: item[0], reverse=True)
    best_ov = candidates[0][0]
    tied_best = [
        c
        for c in candidates
        if c[0] == best_ov and _normalize_span(c[2]) != _normalize_span(candidates[0][2])
    ]
    if tied_best:
        return VerifiedDraft(False, "ambiguous_evidence", "")
    s_idx, sent = candidates[0][1], candidates[0][2]
    ending = "." if not sent.endswith((".", "!", "?")) else ""
    return VerifiedDraft(
        True,
        "deterministic_single_clause_synthesis",
        f"{sent}{ending} [S1]",
        (s_idx,),
    )


def generate_checked(question, sources, generate, *, allow_repair=False):
    """Apply the same optional citation recovery in chat and Studio before normal checks."""
    from ml.inference.local import order_evidence_for_question, respond

    repaired = False

    def invoke(messages):
        nonlocal repaired
        text = generate(messages)
        if not allow_repair or len(sources) != 2:
            return text
        ordered, _ = order_evidence_for_question(question, list(sources))
        trial = verify_with_repair(question, text, [s.quote for s in ordered])
        if not trial.repaired:
            return text
        repaired = True
        # Restore prompt labels before respond() maps them to the original records.
        return TAG.sub(
            lambda m: f"[S{trial.citation_indices[int(m[1][1:]) - 1] + 1}]", trial.answer
        )

    reply = respond(question, sources, invoke)
    return reply, repaired and reply.status == "candidate"
