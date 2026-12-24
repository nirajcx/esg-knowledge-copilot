"""Conservative routing for common English requests. Ambiguity stops the calculation."""

import calendar
import re

from .calculations import Calculation, CannotAnswer, TableRow
from .policy import POLICY

ACTIVITY = {
    "GRID_ELEC": r"\b(?:electricity|grid|scope\s*2|[mk]?wh)\b",
    "DIESEL": r"\bdiesel\b",
    "LPG": r"\blpg\b",
    "PETROL": r"\b(?:petrol|gasoline)\b",
}
AMOUNT = re.compile(
    r"(?<![\w.,+-])([0-9][0-9,]*(?:\.[0-9]+)?)\s*([mk]?wh|litres?|liters?|kl|l)\b", re.I
)
MONTHS = {
    name.lower(): i
    for names in (calendar.month_name, calendar.month_abbr)
    for i, name in enumerate(names)
    if i
}
MONTH_PATTERN = re.compile(r"\b(" + "|".join(MONTHS) + r")\s+((?:19|20)\d\d)\b", re.I)
COUNTRIES = {
    "india": "IN",
    "indian": "IN",
    "uk": "UK",
    "global": "GLOBAL",
    "united states": "US",
    "usa": "US",
    "united kingdom": "UK",
    "canada": "CA",
    "germany": "DE",
    "france": "FR",
    "australia": "AU",
    "china": "CN",
}


FIELDS = {
    "WATER": r"\bwater (?:withdrawal|reading|volume)\b",
    "WASTE": r"\bwaste (?:generated|weight|reading)\b",
    "NOTE": r"\b(?:noted|notes?|remarks?)\b",
}


def activity_request(q):
    return (
        (MONTH_PATTERN.search(q) or re.search(r"\b(?:19|20)\d\d-\d\d\b", q))
        and (
            any(re.search(pattern, q) for pattern in FIELDS.values())
            or (
                re.search(r"\b(?:use[ds]?|consum(?:e[ds]?|ption)|usage)\b", q)
                and any(re.search(pattern, q) for pattern in ACTIVITY.values())
            )
        )
        and not re.search(
            r"\b(?:emissions?|factors?|(?:kg|t)?co2e|scope|change|compare|cost|price|why|average)\b",
            q,
        )
    )


_MULTI_CLAUSE_SPLIT = re.compile(r"(?<=\?)\s*|\n+|;\s*")
_FACTOR_UNIT_RE = re.compile(
    r"\b(?:kg|g|t)\s*co2e?\s*(?:per|/)\s*(?:kwh|mwh|wh|l|litres?|liters?|kl)\b", re.I
)


def numeric_intent(question):
    clauses = [p.strip() for p in _MULTI_CLAUSE_SPLIT.split(question.strip()) if p.strip()]
    if len(clauses) >= 2:
        return False
    q = question.lower()
    if re.match(r"^(?:please )?(?:calculate|compute)\b", q):
        return True
    # A request to pick an unspecified factor needs dimensions before a lookup.
    if re.search(
        r"\b(?:stages?|processes|activities|boundary|definition|lifecycle)\b", q
    ) and not AMOUNT.search(q):
        return False
    if (
        re.search(r"\bfactors?\b", q)
        and re.search(r"\b(?:use|apply|choose|select)\b", q)
        and re.search(r"\b(?:what|which)\b", q)
        and not re.search(
            r"\b(?:how|why|evidence|documentation|sources?|steps?|selection|process)\b", q
        )
        and not any(re.search(pattern, q) for pattern in ACTIVITY.values())
        and not re.search(r"\b(?:policy|rules?|guidance|criteria)\b", q)
    ):
        return True
    if re.search(r"\b(?:approv\w*|authori[sz]\w*|recalculat\w*|do we use)\b", q):
        return False
    if POLICY.search(q):
        return False
    return bool(
        AMOUNT.search(q)
        or activity_request(q)
        or re.search(
            r"\b(?:calculate|compute|(?:t|kg)co2e|factors?|percentage change|total emissions)\b", q
        )
        or (
            re.search(r"\b(?:emissions?|co2e)\b", q)
            and re.search(r"\b(?:(?:19|20)\d\d|how much|how many)\b", q)
        )
    )


def parse_calculation(question: str, rows: list[TableRow]) -> Calculation:
    q = question.lower()
    activities = [k for k, pattern in ACTIVITY.items() if re.search(pattern, q)]
    amounts = AMOUNT.findall(q)
    lookup = activity_request(q)
    if lookup:
        activities.extend(k for k, pattern in FIELDS.items() if re.search(pattern, q))
    if (
        not amounts
        and not lookup
        and not re.search(r"\b(?:emissions?|factors?|(?:kg|t)?co2e|scope\s*[12])\b", q)
    ):
        raise CannotAnswer("Specify whether you want an emission factor or emissions in tCO2e.")
    if re.search(r"\b(?:scope\s*1|scope\s*3)\b", q) and "GRID_ELEC" in activities:
        raise CannotAnswer(
            "Confirm the scope and activity before calculating electricity emissions."
        )
    unit_check = _FACTOR_UNIT_RE.sub("", q)
    if re.search(r"\b(?:gallons?|miles?|pounds?|kilograms?|kg|m3)\b", unit_check):
        raise CannotAnswer("Provide only compatible electricity or fuel activity units.")
    if not activities and amounts and amounts[0][1].endswith("wh"):
        activities = ["GRID_ELEC"]
    if len(activities) != 1:
        raise CannotAnswer("Specify one activity (electricity, diesel, petrol or LPG).")
    code = activities[0]
    for phrase in _FACTOR_UNIT_RE.findall(q):
        expected = "kwh" if code == "GRID_ELEC" else r"(?:l|litres?|liters?)"
        if not re.fullmatch(rf"kg\s*co2e\s*(?:per|/)\s*{expected}", phrase):
            raise CannotAnswer("Request the factor in its recorded kgCO2e unit.")
    months = re.findall(r"\b(?:19|20)\d\d-\d\d\b", q)
    months.extend(f"{year}-{MONTHS[name]:02d}" for name, year in MONTH_PATTERN.findall(q))
    if re.search(r"\d\s+(?:and\s+)?\d[\d,.]*\s*(?:[mk]?wh|litres?|liters?|kl|l)\b", q):
        raise CannotAnswer("Specify one amount with no internal spaces.")
    if len(amounts) > 1 or re.search(
        r"[-+]\s*\d+(?:[.,]\d+)*\s*(?:[mk]?wh|litres?|liters?|kl|l)\b", q
    ):
        raise CannotAnswer("Supply a single non-negative amount and unit.")
    quantity, unit = amounts[0] if amounts else (None, None)
    without_amount = AMOUNT.sub("", q)
    years = set(re.findall(r"\b(?:19|20)\d\d\b", without_amount))
    if len(years) > 1 and years != {m[:4] for m in months}:
        raise CannotAnswer("Specify an unambiguous reporting year for every period.")
    methods = [m for m in ("location", "market") if re.search(rf"\b{m}\b", q)]
    regions = {v for name, v in COUNTRIES.items() if re.search(rf"\b{name}\b", q)}
    if re.search(r"\bregion\s*[:=]\s*in\b", q):
        regions.add("IN")
    if len(methods) > 1 or len(regions) > 1:
        raise CannotAnswer("Specify one region and one accounting method.")
    if lookup:
        operation = "activity"
    elif re.search(r"\b(?:percent(?:age)? change|change in percent)\b|% change", q):
        operation = "percentage_change"
    elif "total" in q and not quantity:
        operation = "total"
    elif re.search(r"\bfactors?\b", q) and not amounts and not months:
        operation = "factor"
    else:
        operation = "emissions"
    if operation == "total" and (
        len(months) < 2 or re.search(r"\b(through|to|until|between)\b", q)
    ):
        raise CannotAnswer("List every month to include in the total explicitly.")
    # Persist only the label supplied by the user. Resolve internal codes again on each turn.
    labels = {}
    for row in rows:
        if not row.fields.get("facility_code"):
            continue
        for field in ("city", "facility_code", "name") if lookup else ("facility_code", "name"):
            label = row.fields.get(field, "")
            if label and re.search(rf"(?<!\w){re.escape(label.casefold())}(?!\w)", q):
                labels[row.fields["facility_code"]] = label
    if len(months) > 24 or any(len(label) > 100 for label in labels.values()):
        raise CannotAnswer("Use a shorter facility code and up to 24 months.")
    if len(labels) > 1:
        raise CannotAnswer("Specify one facility.")
    if lookup:
        if not labels:
            raise CannotAnswer("Specify one accessible facility for the monthly activity.")
        # Do not silently ignore a second request, period, unknown label or conversion.
        rest = re.sub(rf"(?<!\w){re.escape(next(iter(labels.values())).casefold())}(?!\w)", "", q)
        rest = MONTH_PATTERN.sub("", re.sub(r"\b(?:19|20)\d\d-\d\d\b", "", rest))
        if code in FIELDS:
            rest = re.sub(FIELDS[code], "", rest)
            rest = re.sub(r"\b(?:which|event|report|reported)\b", "", rest)
        rest = re.sub(
            r"\b(?:what|was|is|the|how|much|many|did|show|me|monthly|facility|at|in|for|by|of|"
            r"electricity|grid|diesel|lpg|petrol|gasoline|use[ds]?|consum(?:e[ds]?|ption)|usage)\b",
            "",
            rest,
        )
        if rest.strip(" ?.!,"):
            raise CannotAnswer("Request one monthly activity in its recorded unit.")
    if operation != "activity" and not regions and code == "GRID_ELEC" and not labels:
        raise CannotAnswer("Specify the grid region and reporting year.")
    # Only infer a method for an explicit table lookup with exactly one matching row.
    # Never choose the method used to calculate emissions.
    if (
        operation == "factor"
        and code == "GRID_ELEC"
        and not methods
        and regions
        and years
        and re.search(r"\b(?:table|csv|spreadsheet)\b", q)
    ):
        candidates = [
            r.fields.get("method", "").lower()
            for r in rows
            if r.fields.get("factor_code", "").upper() == code
            and r.fields.get("year") in years
            and r.fields.get("region", "").upper() in regions
            and r.fields.get("unit", "").lower() == "kgco2e/kwh"
        ]
        if len(candidates) > 1:
            raise CannotAnswer("Specify one accounting method and source version.")
        if candidates in (["location"], ["market"]):
            methods = candidates
    return Calculation(
        operation=operation,
        factor_code=code,
        quantity=quantity,
        unit=unit,
        region=next(iter(regions), None),
        year=int(next(iter(years))) if len(years) == 1 else None,
        method=methods[0] if methods else None,
        facility=next(iter(labels.values()), None),
        months=months,
    )
