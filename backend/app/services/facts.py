"""Extract typed facts from authorized prose. Return the original citation for rechecking."""

import re

from ml.inference.retrieval import terms

# Match inflections and common equivalents without dropping subject names or dates.
GROUPS = (
    "approval approve approves approved authorize authorise authorized authorised",
    "change changes revisions revision",
    "correction corrections",
    "file files",
    "log logs",
    "retain retained retention keep kept",
    "enter entered",
    "submit submitted",
    "complete finish completed",
    "review reviews",
    "historical historic history",
    "existing existed",
    "require requires required need needs",
    "take takes",
    "facility facilities",
    "people person",
    "typical typically usually normally",
    "identify identifies",
    "working work",
    "vendor vendors",
    "month monthly",
    "variance variation",
    "entry entries",
    "replace replaced replacement",
)
ROOT = {word: group.split()[0] for group in GROUPS for word in group.split()}
FILLER = set("our your must have each please has require typical".split())
CAUTION = re.compile(
    r"\b(?:unless|except\w*|however|instead|overrid\w*|supersed\w*|obsolete|draft|proposed|"
    r"not|never|no longer|incorrect|invalid|example only|only if|subject to|previously|formerly)\b",
    re.I,
)
DURATION = (
    r"\d+(?:\.\d+)?(?: (?:calendar|working|business|full))* (?:days?|weeks?|months?|years?|hours?)"
)


def concepts(text):
    return {ROOT.get(w, w) for w in terms(text)} - FILLER


def expansion(question, sources):
    match = re.fullmatch(
        r"(?:what does (?:the (?:abbreviation|acronym) )?([a-z0-9]{2,8}) (?:mean|stand for|expand to)|"
        r"(?:define|expand|what is) ([a-z0-9]{2,8}))",
        question,
    )
    if not match:
        return
    token = match[1] or match[2]
    # Ordinary initials and chemical subscripts in parenthetical definitions.
    prefixes = {"2": "di", "3": "tri", "4": "tetra", "5": "penta", "6": "hexa"}
    parts = re.findall(r"[a-z][2-6]?", token)
    if "".join(parts) != token or len(parts) < 2:
        return
    words = [prefixes.get(part[1:], "") + part[0] + r"[a-z-]*" for part in parts]
    pattern = re.compile(r"\b(" + r"\s+".join(words) + r")\s*\(" + token + r"\)", re.I)
    for src in sources:
        for hit in pattern.finditer(src.quote):
            if CAUTION.search(src.quote[max(0, hit.start() - 50) : hit.end() + 30]):
                continue
            label = hit[0].split("(")[-1].rstrip(")")
            yield f"{label} stands for {' '.join(hit[1].split())}.", src


def request(question):
    """Each rule requires both a question intent and an explicit relation in one statement."""
    if re.search(r"\b(?:when|deadline|due date)\b", question):
        return (
            "Deadline",
            r"\b(?:must|shall|due|required|has to)\b.+?\bby (.+)",
            {"deadline", "due", "date"},
        )
    if re.search(r"\b(?:how long|retention)\b", question) and "retain" in concepts(question):
        return (
            "Retention period",
            rf"\b(?:kept|retained|stored) for ({DURATION})\b",
            {"long", "historical", "retain"},
        )
    if re.search(r"\b(?:how much|how many|minimum)\b", question) and "historical" in concepts(
        question
    ):
        return (
            "History requirement",
            rf"\b((?:at least|a minimum of) {DURATION}[^.]*)",
            {"many", "much", "minimum"},
        )
    if re.search(r"\b(?:how many|how long|duration)\b", question):
        return (
            "Duration",
            rf"\b(?:takes?|requires?|lasts?) ({DURATION})\b",
            {"many", "long", "duration", "take"},
        )
    if re.match(r"(?:who|which (?:body|authority|role))\b", question) and "approval" in concepts(
        question
    ):
        return (
            "Approver",
            r"\b(?:approval from|authori[sz]ed by|approved by) (.+?)(?:, and every\b|$)",
            {"authority", "body", "role"},
        )
    if re.search(r"\b(?:tag|identifier|code)\b", question):
        return (
            "Identifier",
            r"\b(?:tag|identifier|code)(?: is|:)? ([A-Z0-9]+-[A-Z0-9-]+)$",
            {"identify"},
        )
    if re.search(r"\b(?:price|budget|cap)\b", question) and re.match(
        r"(?:which|what|how much)\b", question
    ):
        return "Recorded amount", r": ([A-Z]{3} [\d,.]+(?: per [\w/]+)?)$", {"much", "used", "use"}
    if re.search(r"\b(?:threshold|variance|percentage|percent)\b", question):
        return (
            "Threshold",
            r"\b((?:more than|less than|at least|above|below|over) \d+(?:\.\d+)?%[^,]*)",
            {"size", "threshold", "percentage", "percent"},
        )
    return None


def statements(question, sources):
    rule = request(question)
    if not rule:
        return
    title, pattern, ignore = rule
    wanted = concepts(question) - ignore
    if not wanted:
        return
    matcher = re.compile(pattern, re.I)
    for src in sources:
        if CAUTION.search(src.quote):
            continue
        body = re.sub(r"^(?:Step \d+:|\d+\.) [^\n]+\n", "", src.quote)
        for line in re.split(r"(?<=[.!?])\s+", body):
            if not line.strip():
                continue
            if title == "Duration":
                # Ignore preceding checklist items without terminal punctuation.
                line = line.splitlines()[-1]
            line = " ".join(line.split()).rstrip(".")
            match = matcher.search(line)
            if not match or len(line) > 460 or ";" in line or "?" in line:
                continue
            if (
                title in {"Duration", "Retention period"}
                and len(re.findall(DURATION, line, re.I)) != 1
            ):
                continue
            if title == "Deadline" and len(re.findall(r"\bby\b", line, re.I)) != 1:
                continue
            if title == "Threshold" and line.count("%") != 1:
                continue
            support = concepts(line)
            if title == "Deadline" and "monthly" in question and "monthly" not in line.lower():
                if "monthly" not in src.quote.splitlines()[0].lower():
                    continue
                support.add("month")
            if title == "Threshold" and re.search(r"\bchanges? by\b", line, re.I):
                support.add("variance")
            if not wanted <= support:
                continue
            if title == "Deadline" and not re.search(
                r"\b(?:day|month|week|year|\d+\w*)\b", match[1], re.I
            ):
                continue
            if title == "Approver" and not re.search(
                r"\b(?:needs?|requires?|must|only|approval)\b", line, re.I
            ):
                continue
            if title in {"Retention period", "Duration", "Deadline"}:
                subject = wanted - {
                    "working",
                    "business",
                    "calendar",
                    "days",
                    "weeks",
                    "months",
                    "years",
                    "hours",
                    "month",
                }
                if not subject or not subject <= concepts(line[: match.start(1)]):
                    continue
            # Preserve qualifiers and distinguish a usual duration from a binding limit.
            if title == "Duration" and "typical" in {ROOT.get(w, w) for w in terms(line)}:
                label = "Typical duration"
            else:
                label = title
            # Pair the extracted value with its governing clause when context matters.
            if (
                title in {"Deadline", "Duration", "Retention period", "Identifier"}
                and line.endswith(match[1])
                and not re.search(r"\b(?:if|when|before|after|for those|during)\b", line, re.I)
            ):
                yield f"{label}: {match[1]}.", src
            else:
                yield f"{label}: {match[1]}. {line}.", src


def evidence_row(question, sources):
    if "evidence" not in question:
        return
    metric = concepts(question) - {"evidence", "needed", "supporting"}
    for row, src in evidence_entries(metric, sources):
        yield f"Required evidence for {row[1]} ({row[2]}): {row[3]}.", src


def evidence_entries(metric, sources):
    if not metric:
        return
    for src in sources:
        lines = src.quote.splitlines()
        for i, line in enumerate(lines):
            if not re.fullmatch(r"metric\s+unit\s+required evidence", line, re.I):
                continue
            for j, entry in enumerate(lines[i + 1 :], i + 1):
                row = re.fullmatch(
                    r"(.+?)\s+((?:kwh|mwh|kg|kl|litres?|liters?|tonnes?|people)(?: \([^)]*\))?)\s+(.+)",
                    entry,
                    re.I,
                )
                if not row:
                    break
                if j + 1 < len(lines) and re.match(r"^(?:[a-z]|[,(])", lines[j + 1]):
                    continue
                if concepts(row[1]) == metric and not CAUTION.search(entry):
                    yield row, src


def missing_document(question, sources):
    """Match explicit consequences of missing documents, keeping the action and actor."""
    if not re.match(r"what (?:happens|occurs) (?:when|if) ", question):
        return
    if not re.search(r"\b(?:no|missing|without)\b", question):
        return
    wanted = concepts(question) - {
        "happens",
        "occurs",
        "if",
        "no",
        "missing",
        "without",
        "attached",
    }
    if len(wanted) < 2:
        return
    for src in sources:
        for sentence in re.split(r"(?<=[.!?])\s+", src.quote):
            line = " ".join(sentence.split())
            hit = re.fullmatch(
                r"(.+? (?:without|missing) .+?) (?:will|must|shall) (be .+?)\.", line, re.I
            )
            if (
                hit
                and wanted <= concepts(hit[1])
                and not CAUTION.search(line)
                and not re.search(r"\b(?:unless|except|however)\b", src.quote, re.I)
            ):
                yield f"Consequence: {line}", src


class ConflictingFacts(Exception):
    """Two distinct statements support the same relation."""


def prose_grid_factor(question, sources):
    """Extract a single unambiguous prose grid emission factor matching explicit year, method, site, and unit."""
    q = " ".join(question.split()).rstrip("?.!")
    if re.search(r"\b(?:and|or|why|compare|not|except)\b|[;?]", q, re.I):
        return None
    years = re.findall(r"\b(?:19|20)\d{2}\b", q)
    methods = re.findall(r"\b(location|market)[- ]based\b", q, re.I)
    if len(years) != 1 or len(methods) != 1 or not re.search(r"\bfactors?\b", q, re.I):
        return None
    if re.search(r"\b(?:methane|ch4|nitrous oxide|n2o|sulfur hexafluoride|sf6)\b", q, re.I):
        return None
    site_re = re.compile(
        r"\b([A-Z][a-z]+(?:[- ][A-Z][a-z]+)?\s+(?:Hub|Plant|Mill|Depot|Yard|Lab|Annex|Office|"
        r"Branch|Site|Facility|Station|Terminal|Factory|Warehouse|Campus|Center|Centre))\b"
    )
    sites = site_re.findall(q)
    if len(sites) != 1:
        return None
    year, method, site = years[0], methods[0].lower(), sites[0]
    owners = re.findall(r"\b([A-Z][\w-]*)['’]s\b", q)
    intensity = re.compile(
        r"\b(kg|g|t|tonnes?|grams?|kilograms?)\s*(co2e?)\s*(?:per|/)\s*(\w+)", re.I
    )
    requested = intensity.findall(q)
    val_re = re.compile(
        r"\b(\d+(?:\.\d+)?)\s*(kg\s*co2e?\s*(?:per|/)\s*(?:kwh|mwh))\b",
        re.I,
    )
    matches = {}
    for src in sources:
        if CAUTION.search(src.quote):
            continue
        for sent in re.split(r"(?<=[.!?])\s+", " ".join(src.quote.split())):
            line = sent.strip().rstrip(".")
            if any(not re.search(rf"\b{re.escape(name)}\b", line, re.I) for name in owners):
                continue
            if set(re.findall(r"\b(?:19|20)\d{2}\b", line)) != {year}:
                continue
            if (
                len(site_re.findall(line)) != 1
                or len(re.findall(r"\b(?:market|location)[- ]based\b", line, re.I)) != 1
            ):
                continue
            if re.search(r"\bresidual\b", q, re.I) and not re.search(r"\bresidual\b", line, re.I):
                continue
            if not re.search(rf"\b{method}[- ]based\b", line, re.I):
                continue
            if not re.search(rf"\b{re.escape(site)}\b", line, re.I):
                continue
            if not re.search(r"\bgrid\b", line, re.I) or not re.search(r"\bfactors?\b", line, re.I):
                continue
            hit = val_re.search(line)
            if not hit or len(val_re.findall(line)) != 1:
                continue
            if requested and intensity.findall(line.lower()) != intensity.findall(q.lower()):
                continue
            # Ensure requested unit (per kWh vs per MWh) matches when specified.
            q_unit = re.search(r"\b(?:per|/)\s*(kwh|mwh)\b", question, re.I)
            if q_unit and q_unit[1].lower() not in hit[2].lower():
                continue
            key = f"{hit[1]} {hit[2].lower()}"
            matches[key] = (f"{line}.", src)
            if len(matches) > 1:
                raise ConflictingFacts
    return next(iter(matches.values()), None)


def direct_fact(question, sources):
    q = " ".join(question.casefold().split()).rstrip("?.!")
    if re.search(r"\b(?:and|or|why|compare|not|except)\b|[;?]", q):
        return None
    candidates = {}
    for extractor in (expansion, statements, evidence_row, missing_document):
        for answer, source in extractor(q, sources):
            candidates[answer.casefold()] = (answer, source)
            if len(candidates) > 1:
                raise ConflictingFacts
    return next(iter(candidates.values()), None)
