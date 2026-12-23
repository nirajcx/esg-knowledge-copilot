"""Apply explicit tenant rules only when their subject and conditions are supported."""

import calendar
import re
from datetime import date

from .facts import CAUTION, concepts, evidence_entries
from .questions import MONTHS
from .relations import sentences, unique_answer

REGIONS = {
    "indian": "india",
    "canadian": "canada",
    "german": "germany",
    "british": "uk",
    "australian": "australia",
    "french": "france",
}
EXCEPTION = re.compile(
    r"\b(?:except\w*|unless|override\w*|supersed\w*|draft|obsolete|however)\b", re.I
)


def full_month(q, sources):
    """User supplies a start date. A source must specify both the period and rollover."""
    start = re.search(
        r"\b(?:starts?|starting|opens?|opening) (?:on )?(\d{1,2}) ([a-z]+)(?: (\d{4}))?$", q
    )
    if not start or "baseline" not in q or start[2] not in MONTHS:
        return
    topic = q[: start.start()]
    if not re.fullmatch(
        r"(?:how|what|when) (?:is|does|should) (?:the )?baseline (?:set |start |be set )?for a new (?:facility|site|plant)(?: that)? ",
        topic,
    ):
        return
    month = MONTHS[start[2]]
    try:
        opened = date(int(start[3] or 2001), month, int(start[1]))
    except ValueError:
        return
    if opened.day == 1:
        return
    next_month = calendar.month_name[month % 12 + 1]
    if start[3]:
        next_month += f" {opened.year + int(month == 12)}"
    for src in sources:
        text = " ".join(src.quote.split())
        if CAUTION.search(text):
            continue
        rule = re.search(
            r"\b(?:The )?baseline for a new (facility|site|plant) is (?:its |the )?first (\d+) full calendar months?[^.]*\. If (?:a |the )?\1 starts (?:in the middle of a month|mid-month), the baseline starts (?:from |with )?the first full month\.",
            text,
            re.I,
        )
        if rule and rule[1].lower() in topic and int(rule[2]) > 0:
            answer = f"The first full month after {opened.day} {calendar.month_name[month]} is {next_month}. Use {rule[2]} full calendar months starting then. [S1]"
            yield rule[0], answer, [src]


def grid_method(q, sources):
    method = re.search(r"\b(location|market)[ -]based\b", q)
    scope = re.search(r"\bscope\s*([123])\b", q)
    if not method or not scope or not {"grid", "factor"} <= concepts(q):
        return
    if (
        re.findall(r"\d+", q) != [scope[1]]
        or len(re.findall(r"\b(?:location|market)[ -]based\b", q)) != 1
    ):
        return
    regions = {REGIONS.get(w, w) for w in q.split() if w in REGIONS or w in REGIONS.values()}
    if len(regions) != 1 or re.search(r"\b(?:and|or|not|except|why|compare|supplier)\b", q):
        return
    region = regions.pop()
    for src in sources:
        if EXCEPTION.search(src.quote):
            continue
        body = re.sub(r"^\d+\. [^\n]+\n", "", src.quote)
        for line in sentences(body):
            statement = re.fullmatch(
                rf"{method[1]}[- ]based method: (?:for (?:sites|facilities|plants) in {region}, )?(?:always )?use (.+?grid factor[^.]*)\.",
                line,
                re.I,
            )
            if not statement or not re.search(rf"\b{region}\b", line, re.I) or CAUTION.search(line):
                continue
            for other in sources:
                if other.file_id != src.file_id or other.sha256 != src.sha256 or other == src:
                    continue
                if re.search(
                    rf"\bscope\s*{scope[1]}\s*\(purchased electricity\)", other.quote, re.I
                ) and not CAUTION.search(other.quote):
                    yield (
                        line,
                        f"Scope {scope[1]} covers purchased electricity under this policy [S1]. For the {method[1]}-based method, use {statement[1]}. [S2]",
                        [other, src],
                    )


def policy_statements(q, sources):
    standard = re.fullmatch(
        r"(?:which|what) ([a-z]{2,8}) (?:assessment|standard|version|framework) does (?:our |the )?(?:internal )?policy use",
        q,
    )
    manual = re.fullmatch(
        r"(?:may|can|should) (?:we|a facility|a site) convert (?:its |our )?(?:billed )?([a-z ]+) units (?:manually|by hand)",
        q,
    )
    if manual:
        for record, src in evidence_entries(concepts(manual[1]), sources):
            if EXCEPTION.search(src.quote):
                continue
            instruction = re.search(
                r"\bdo not convert units (?:by hand|manually)[^.]*\.",
                " ".join(src.quote.split()),
                re.I,
            )
            if instruction:
                yield (
                    instruction[0],
                    f"No. The listed unit for {record[1]} is {record[2]}. {instruction[0]} [S1]",
                    [src],
                )
        return
    if re.search(r"\d", q):
        return
    if not standard and not re.search(r"\b(?:same|one person|different|second|another)\b", q):
        return
    for src in sources:
        text = " ".join(src.quote.split())
        if CAUTION.search(text):
            continue
        if standard:
            for rule in re.finditer(
                r"\b([A-Za-z]+(?: [A-Za-z]+){1,7}) (?:values? |figures? )?(?:follow|use|adhere to) ([A-Za-z0-9 .-]+?)\.",
                text,
            ):
                words = rule[1].lower().split()
                if words[-1] in {"values", "figures", "value", "figure"}:
                    words.pop()
                if "".join(w[0] for w in words) == standard[1] and any(
                    n.isdigit() for n in rule[2]
                ):
                    yield (
                        rule[2],
                        f"{standard[1].upper()} uses {rule[2]} under this policy. {rule[0]} [S1]",
                        [src],
                    )
        if re.fullmatch(
            r"(?:can|may) (?:the )?(?:same|one) person (?:both )?own (?:the )?(\w+) and review it",
            q,
        ):
            roles = re.search(
                r"\b(?:Name|Assign|Appoint) (?:one|a) ([\w ]+? Owner) and (?:one|a) ([\w ]+? Reviewer)\. They must be different (?:people|individuals)\.",
                text,
                re.I,
            )
            if roles and concepts(roles[1]).intersection(concepts(q)):
                yield (
                    roles[0],
                    f"No. Assign the {roles[1]} and {roles[2]} roles to different people. [S1]",
                    [src],
                )
        if (
            "same" in q
            and re.search(r"\b(?:code|coded|coding)\b", q)
            and re.search(r"\b(?:second|another)\b", q)
            and not re.search(r"\b(?:or|and|not|why|different)\b", q)
        ):
            rule = re.search(r"\bIf two (\w+) are in the same (\w+), (.+?)\.", text, re.I)
            if rule and {re.sub(r"ies$", "y", rule[1]).removesuffix("s"), rule[2]} <= concepts(q):
                action, _, example = rule[3].partition(": ")
                suffix = f" Example from the source: {example}." if example else ""
                yield (
                    rule[0],
                    f"For a second entry in the same {rule[2]}, {action}.{suffix} [S1]",
                    [src],
                )


def policy_answer(question, sources):
    q = " ".join(question.casefold().split()).rstrip("?.!")
    tenant = [s for s in sources if not s.shared]
    for resolve in (full_month, grid_method, policy_statements):
        answer = unique_answer(resolve(q, tenant))
        if answer:
            return answer
    return None


def compliance_summary(question, sources):
    """State the verification process without converting requirements into compliance evidence."""
    if not re.fullmatch(
        r"are (?:all )?(?:our |the )?(?:vendors|suppliers) compliant[?.]?", question, re.I
    ):
        return None
    candidates = []
    for source in sources:
        if source.shared or EXCEPTION.search(source.quote):
            continue
        body = " ".join(source.quote.split())
        proof = re.search(r"\bcompliance is confirmed only (?:after|when) ([^.]+)\.", body, re.I)
        obligation = re.search(r"\b(key (?:suppliers|vendors)) must ([^.]+)\.", body, re.I)
        if not proof or not obligation or CAUTION.search(obligation[0]):
            continue
        for other in sources:
            if other == source or other.file_id != source.file_id or other.sha256 != source.sha256:
                continue
            group = re.search(
                rf'\bAll (?:vendors|suppliers) with ([^.]+?) are "?{obligation[1]}"?\.',
                " ".join(other.quote.split()),
                re.I,
            )
            if group and not CAUTION.search(group[0]) and not CAUTION.search(proof[0]):
                answer = (
                    f"I cannot confirm every supplier's status from the guidelines alone. "
                    f"The rule covers {obligation[1].lower()} with {group[1]} [S1]. "
                    f"They must {obligation[2]}. Compliance is confirmed only after {proof[1]} [S2]."
                )
                candidates.append((answer, [other, source]))
    return candidates[0] if len(candidates) == 1 else None


def historical_rule(question, sources, rows):
    """Answer the effect of adoption alone. Never infer that an old factor was correct."""
    from .calculations import resolve_facility

    q = " ".join(question.lower().replace("’", "'").split()).rstrip("?.")
    if not re.search(r"\b(?:adopted|introduced|updated) (?:new )?(?:emission )?factors?\b", q):
        return None
    if re.search(r"\b(?:error|incorrect|wrong|supplier|exception|not|never)\b|%", q):
        return None
    past = re.search(
        r"\b(?:recalculate|restate|revise) (?:last year's|previous year's|prior) ([\w -]{1,100}) emissions$",
        q,
    )
    if not past:
        return None
    _, facility = resolve_facility(rows, past[1], allow_city=True)
    if not facility:
        return None
    candidates = []
    for src in sources:
        if src.shared:
            continue
        body = " ".join(src.quote.split())
        rule = re.search(
            r"\bNew factors apply from ([^.]+)\. Past data is not recalculated unless ([^.]+)\.",
            body,
            re.I,
        )
        if not rule or re.search(r"\b(?:draft|except|superseded|however|only for)\b", body, re.I):
            continue
        for scope in sources:
            if scope.file_id != src.file_id or scope.sha256 != src.sha256 or scope.shared:
                continue
            if CAUTION.search(scope.quote) or not re.search(
                r"\bcalculations for all facilities\b", " ".join(scope.quote.split()), re.I
            ):
                continue
            answer = (
                f"The requested facility [S1] falls under the all-facility rule [S2]. "
                f"Adoption alone does not trigger recalculation. {rule[0]} [S3] "
                "Whether the previous factor met that exception has not been established."
            )
            candidates.append((rule[0], answer, [facility.source, scope, src]))
    return unique_answer(candidates)
