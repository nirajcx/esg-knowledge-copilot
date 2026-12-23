"""Conservative routing for common English requests. Ambiguity stops the calculation."""

import calendar
import re

from .calculations import Calculation, CannotAnswer, TableRow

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


def numeric_intent(question):
    q = question.lower()
    if re.search(
        r"\b(policy|policies|rules?|guidance|how (?:to|do|should)|which sources?|choose|select|selection|define)\b",
        q,
    ) and not AMOUNT.search(q):
        return False
    return bool(
        AMOUNT.search(q)
        or re.search(
            r"\b(?:calculate|compute|tco2e|kgco2e|factors?|percentage change|total emissions|how much|how many)\b",
            q,
        )
        or ("emission" in q and re.search(r"\b(?:19|20)\d\d\b", q))
    )


def parse_calculation(question: str, rows: list[TableRow]) -> Calculation:
    q = question.lower()
    activities = [k for k, pattern in ACTIVITY.items() if re.search(pattern, q)]
    amounts = AMOUNT.findall(q)
    if not amounts and not re.search(r"\b(?:emissions?|factors?|(?:kg|t)?co2e|scope\s*[12])\b", q):
        raise CannotAnswer("Specify whether you want an emission factor or emissions in tCO2e.")
    if re.search(r"\b(?:scope\s*1|scope\s*3)\b", q) and "GRID_ELEC" in activities:
        raise CannotAnswer(
            "Confirm the scope and activity before calculating electricity emissions."
        )
    if re.search(r"\b(?:gallons?|miles?|pounds?|kilograms?|kg|m3)\b", q):
        raise CannotAnswer("Provide only compatible electricity or fuel activity units.")
    if not activities and amounts and amounts[0][1].endswith("wh"):
        activities = ["GRID_ELEC"]
    if len(activities) != 1:
        raise CannotAnswer("Specify one activity (electricity, diesel, petrol or LPG).")
    code = activities[0]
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
    if re.search(r"\b(?:percent(?:age)? change|change in percent)\b|% change", q):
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
        for field in ("facility_code", "name"):
            label = row.fields.get(field, "")
            if label and re.search(rf"(?<!\w){re.escape(label.casefold())}(?!\w)", q):
                labels[row.fields["facility_code"]] = label
    if len(months) > 24 or any(len(label) > 100 for label in labels.values()):
        raise CannotAnswer("Use a shorter facility code and up to 24 months.")
    if len(labels) > 1:
        raise CannotAnswer("Specify one facility.")
    if not regions and code == "GRID_ELEC" and not labels:
        raise CannotAnswer("Specify the grid region and reporting year.")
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
