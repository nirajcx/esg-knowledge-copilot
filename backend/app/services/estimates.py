"""Join a marked monthly measurement to an explicit estimate replacement rule."""

import re

from ml.inference.retrieval import terms

from .calculations import Calculation, CannotAnswer, calculate, resolve_facility, unique
from .facts import CAUTION, DURATION, concepts, evidence_entries

METRICS = {
    "water": "WATER",
    "waste": "WASTE",
    "electricity": "GRID_ELEC",
    "diesel": "DIESEL",
    "petrol": "PETROL",
    "lpg": "LPG",
}
REPLACEMENT = re.compile(
    rf"\bEstimates? (?:must|shall) [^.]*?\breplaced\b[^.]*?\bwithin ({DURATION})\b[^.]*\.", re.I
)


def estimate_request(question):
    parts = re.split(r"\s+and\s+", question.strip().rstrip("?.").casefold())
    if len(parts) != 2 or not re.fullmatch(
        r"(?:when|by when|how soon) (?:must|should|shall) (?:the |this )?(?:estimate|it) be replaced",
        parts[1],
    ):
        return None
    return re.fullmatch(
        r"(?:which|what) (?:of the )?([\w .-]{1,100}?) (\w+) (?:reading|measurement|value) (?:was|is) estimated",
        parts[0],
    )


def join_estimate(match, rows, sources):
    label, metric = match.groups()
    if metric not in METRICS:
        return None
    deadlines = {}
    for source in sources:
        if source.shared or re.search(
            r"\b(?:unless|except\w*|however|draft|superseded)\b", source.quote, re.I
        ):
            continue
        # Require a complete rule. A substring can drop a condition or a negation.
        for sentence in re.split(r"(?<=[.!?])\s+", " ".join(source.quote.split())):
            rule = REPLACEMENT.fullmatch(sentence)
            if rule and not CAUTION.search(sentence):
                deadlines[rule[0].casefold()] = (rule, source)
    if len(deadlines) != 1:
        return None
    rule, source = next(iter(deadlines.values()))
    code, _ = resolve_facility(rows, label, allow_city=True)
    marked = [
        r
        for r in rows
        if r.fields.get("facility_code", "").casefold() == code.casefold()
        and not CAUTION.search(r.fields.get("note", ""))
        and re.fullmatch(
            rf"{metric}(?: reading)? (?:was )?estimated(?: \([^()]+\))?[.]?",
            r.fields.get("note", ""),
            re.I,
        )
    ]
    if not marked:
        return None
    period = unique(marked, "estimated reading").fields.get("month")
    if not period:
        return None
    spec = Calculation(
        operation="activity", factor_code=METRICS[metric], facility=label, months=[period]
    )
    result = calculate(spec, rows)
    if marked[0].source not in result.sources:
        raise CannotAnswer("The estimate marker and reading must refer to the same row.")
    answer = f"{result.answer}\nReplacement deadline: within {rule[1]}. {rule[0]} [S{len(result.sources) + 1}]"
    return answer, result, source


def missing_evidence(question, sources):
    """Join a metric's evidence row to the same file's explicit fallback procedure."""
    query = re.fullmatch(
        r"(?:what (?:do|should|can) (?:we|i) do|what happens) (?:when|if) "
        r"(?:an? |the )?([\w -]{1,60}) (bill|invoice|slip|receipt|log|manifest) "
        r"is (?:unavailable|missing|not available) by the deadline[?.]?",
        question,
        re.I,
    )
    if not query:
        return None
    metric, document = query.groups()
    records = [s for s in sources if not s.shared]
    rows = [
        (row, src)
        for row, src in evidence_entries(concepts(metric), records)
        if document.lower() in terms(row[3])
    ]
    if len(rows) != 1:
        return None
    row, table = rows[0]
    policies = []
    for source in records:
        if source.file_id != table.file_id or source.sha256 != table.sha256 or source == table:
            continue
        body = re.sub(r"^\d+\. [^\n]+\n", "", source.quote)
        condition, sep, rule = " ".join(body.split()).partition(". ")
        trigger = re.fullmatch(
            r"If (.+?) is (?:unavailable|missing|not available) by the deadline, (.+ (?:may|must|can) .+ estimate)",
            condition,
            re.I,
        )
        if not sep or not trigger or document.lower() not in terms(trigger[1]):
            continue
        if CAUTION.search(trigger[2]) or CAUTION.search(rule) or not REPLACEMENT.fullmatch(rule):
            continue
        policies.append((source, trigger[2], rule))
    if len(policies) != 1:
        return None
    policy, action, rule = policies[0]
    return (
        f"{row[1]} evidence: {row[3]}. [S1]\n"
        f"If the {document.lower()} is unavailable by the deadline, {action}. {rule} [S2]",
        [table, policy],
    )
