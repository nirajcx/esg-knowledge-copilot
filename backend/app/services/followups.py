"""Resolve short follow-ups from the last permitted question, never from generated prose."""

import re

from .calculations import Calculation, CannotAnswer
from .policy import POLICY
from .questions import COUNTRIES, MONTHS

PREFIX = re.compile(
    r"^(?:(?:and |now )?(?:what about|how about|same(?: calculation)?|instead|"
    r"repeat(?: (?:that|it))?|do the same)|and)(?: for| in)?\s+",
    re.I,
)
ACTIVITIES = {
    "electricity": "GRID_ELEC",
    "grid electricity": "GRID_ELEC",
    "diesel": "DIESEL",
    "petrol": "PETROL",
    "lpg": "LPG",
}
MONTH = re.compile(r"(" + "|".join(MONTHS) + r")(?: ((?:19|20)\d{2}))?")
DIMENSION = r"(?:month|period|year|method|activity|fuel|scope|calculation)"
SAME_CONTEXT = re.compile(
    rf",? (?:for |in |with |using )?(?:the )?same {DIMENSION}(?: (?:and )?{DIMENSION})*$"
)
MISSING = "Please restate the full question with the relevant facility, period and activity."


def resolve(question, previous, context):
    """Return either a new question for retrieval or an explicit calculator request."""
    text = question.strip().rstrip("?.!").casefold()
    short = PREFIX.sub("", text)
    prefixed = text != short
    if prefixed and POLICY.search(short):
        return question, None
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
    # A label may be followed by an explicit month or a reference to the prior period.
    if prefixed and spec.facility:
        short = short.removesuffix(" instead")
        same = SAME_CONTEXT.search(short)
        if same and "fuel" in same[0] and spec.factor_code == "GRID_ELEC":
            raise CannotAnswer("Specify the fuel activity.")
        short = SAME_CONTEXT.sub("", short)
        pair = re.fullmatch(
            rf"([\w .-]{{1,100}}?)(?: (?:in|for) |, )({MONTH.pattern}|(?:19|20)\d{{2}}-\d\d)",
            short,
        )
        if pair:
            spec.facility, short = pair[1], pair[2]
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
    elif short in {"water", "waste"} and spec.operation == "activity":
        spec.factor_code = short.upper()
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
