"""Resolve short follow-ups from the last permitted question, never from generated prose."""

import re

from .calculations import Calculation, CannotAnswer
from .questions import COUNTRIES, MONTHS

PREFIX = re.compile(r"^(?:and|what about|how about|same|instead)(?: for| in)?\s+", re.I)
ACTIVITIES = {
    "electricity": "GRID_ELEC",
    "grid electricity": "GRID_ELEC",
    "diesel": "DIESEL",
    "petrol": "PETROL",
    "lpg": "LPG",
}
MONTH = re.compile(r"(" + "|".join(MONTHS) + r")(?: ((?:19|20)\d{2}))?")
MISSING = "Please restate the full question with the relevant facility, period and activity."


def resolve(question, previous, context):
    """Return either a new question for retrieval or an explicit calculator request."""
    text = question.strip().rstrip("?.!").casefold()
    short = PREFIX.sub("", text)
    prefixed = text != short
    if not previous:
        if prefixed:
            raise CannotAnswer(MISSING)
        return question, None
    if (
        re.fullmatch(r"scope [123]", short)
        and re.search(r"\bscope [123]\b", previous, re.I)
        and not context
    ):
        return re.sub(r"\bscope [123]\b", short, previous, flags=re.I), None
    if short in {"tell me more", "explain further", "more details", "please elaborate"}:
        if context:
            return question, Calculation.model_validate(context)
        return previous, None
    if not context:
        if prefixed:
            raise CannotAnswer(MISSING)
        return question, None

    spec = Calculation.model_validate(context)
    month = MONTH.fullmatch(short)
    if month or re.fullmatch(r"(?:19|20)\d{2}-\d\d", short):
        if not spec.facility or len(spec.months) != 1:
            raise CannotAnswer(MISSING)
        period = short
        if month:
            year = month[2] or spec.months[0][:4]
            period = f"{year}-{MONTHS[month[1]]:02d}"
        spec.months = [period]
        spec.year = int(period[:4])
    elif re.fullmatch(r"(?:19|20)\d{2}", short):
        if len(spec.months) > 1:
            raise CannotAnswer(MISSING)
        spec.year = int(short)
        spec.months = [short + m[4:] for m in spec.months]
    elif short.removeprefix("use ") in COUNTRIES:
        spec.region = COUNTRIES[short.removeprefix("use ")]
    elif short in ("location", "location-based", "market", "market-based"):
        spec.method = short.split("-")[0]
    elif short in ACTIVITIES or short.removesuffix(" global") in ACTIVITIES:
        activity = ACTIVITIES[short.removesuffix(" global")]
        if activity != spec.factor_code:
            if spec.quantity is not None:
                raise CannotAnswer("Supply the amount and unit for the new activity.")
            spec.factor_code = activity
            spec.method = None
            spec.unit = None
        if short.endswith(" global"):
            spec.region = "GLOBAL"
    elif prefixed and spec.facility and re.fullmatch(r"[\w .-]{1,100}", short):
        # Resolve the full label against authorized facility rows, never a fuzzy name match.
        spec.facility = short
    elif prefixed:
        raise CannotAnswer(MISSING)
    else:
        return question, None
    return question, spec
