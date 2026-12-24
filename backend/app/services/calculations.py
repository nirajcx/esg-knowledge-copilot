"""Exact emission calculations over authorized table rows. Never consume generated numbers."""

import re
from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal, localcontext
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, StrictInt

from backend.app.services.document_processing.table_parser import column_key
from backend.app.services.retrieval import Citation
from ml.data_preparation.passages import unsafe

RECORD_UNITS = {"WATER": "kL", "WASTE": "kg", "NOTE": ""}
COLUMNS = {
    "WATER": "water_kl",
    "WASTE": "waste_kg",
    "NOTE": "note",
    "GRID_ELEC": "electricity_kwh",
    "DIESEL": "diesel_litres",
    "PETROL": "petrol_litres",
    "LPG": "lpg_litres",
}
UNITS = {
    "kwh": ("kWh", 1),
    "mwh": ("kWh", 1000),
    "wh": ("kWh", Decimal("0.001")),
    "l": ("litre", 1),
    "litre": ("litre", 1),
    "litres": ("litre", 1),
    "liter": ("litre", 1),
    "liters": ("litre", 1),
    "kl": ("litre", 1000),
}


class Calculation(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    operation: Literal["activity", "factor", "emissions", "total", "percentage_change"]
    factor_code: Literal["GRID_ELEC", "DIESEL", "PETROL", "LPG", "WATER", "WASTE", "NOTE"]
    year: int | None = Field(default=None, strict=True, ge=1900, le=2099)
    region: str | None = Field(default=None, pattern=r"^[A-Za-z]{2,8}$")
    method: Literal["location", "market"] | None = None
    quantity: str | StrictInt | None = None
    unit: str | None = Field(default=None, max_length=16)
    facility: str | None = Field(default=None, min_length=1, max_length=100)
    months: list[str] = Field(default_factory=list, max_length=24)


@dataclass(frozen=True)
class TableRow:
    fields: dict[str, str]
    source: Citation

    @classmethod
    def from_fields(cls, fields, source):
        return cls({column_key(k): v.strip() for k, v in fields.items()}, source)


class CannotAnswer(Exception):
    def __init__(self, message: str, *, missing=False):
        super().__init__(message)
        self.status = "not_found" if missing else "needs_clarification"


def number(raw):
    value = str(raw)
    if not re.fullmatch(r"(?:[0-9]{1,15}|[0-9]{1,3}(?:,[0-9]{3}){1,4})(?:\.[0-9]{1,12})?", value):
        raise CannotAnswer("Provide a valid non-negative decimal value for each input.")
    return Decimal(value.replace(",", ""))


def convert(value: Decimal, unit: str, expected: str) -> Decimal:
    spec = UNITS.get(unit.casefold())
    if not spec or spec[0] != expected:
        raise CannotAnswer(f"Provide an activity unit compatible with {expected}.")
    return value * spec[1]


def percentage_change(before: Decimal, after: Decimal) -> Decimal:
    if before == 0:
        raise CannotAnswer("Percentage change is undefined for a zero baseline.")
    return (after - before) * 100 / before


def display(value: Decimal) -> str:
    return str(value.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))


def unique(rows, label):
    if not rows:
        raise CannotAnswer(f"No matching {label} was found in the accessible data.", missing=True)
    if len(rows) > 1:
        raise CannotAnswer(f"Multiple matching {label} rows exist. Resolve the source or version.")
    return rows[0]


def select_factor(rows, spec, year, region, base):
    expected = f"kgCO2e/{base}"
    matches = []
    for item in rows:
        f = item.fields
        if (
            f.get("factor_code", "").upper() == spec.factor_code
            and f.get("region", "").upper() == region
            and f.get("year") == str(year)
            and f.get("unit", "").casefold() == expected.casefold()
            and f.get("method", "").casefold() == (spec.method or "")
        ):
            matches.append(item)
    if not matches and spec.facility and base == "litre" and region != "GLOBAL":
        global_available = any(
            row.fields.get("region", "").upper() == "GLOBAL"
            and row.fields.get("factor_code", "").upper() == spec.factor_code
            and row.fields.get("year") == str(year)
            and row.fields.get("unit", "").casefold() == expected.casefold()
            and not row.fields.get("method")
            for row in rows
        )
        if global_available:
            raise CannotAnswer(
                "No matching regional fuel factor. Specify GLOBAL to use the available global factor."
            )
    factor = unique(matches, "emission factor")
    return factor, number(factor.fields.get("value", ""))


def resolve_facility(rows, label, *, allow_city=False):
    keys = ("name", "facility_code", "city") if allow_city else ("name", "facility_code")
    names = [
        r
        for r in rows
        if r.fields.get("facility_code")
        and r.fields.get("name")
        and label.casefold() in {r.fields[k].casefold() for k in keys if r.fields.get(k)}
    ]
    if names:
        record = unique(names, "facility")
        return record.fields["facility_code"], record
    return label, None


class Step(BaseModel):
    month: str | None
    activity: str | None
    input_unit: str | None
    normalized_activity: str | None
    activity_source: str | None
    factor_source: str
    year: int
    factor: str
    factor_unit: str
    kg_co2e: str | None
    tonnes_co2e: str | None


class Result(BaseModel):
    operation: str
    factor_code: str
    method: str | None
    region: str | None
    region_source: str | None
    steps: list[Step]
    value: str
    unit: str
    formula: str
    sources: list[Citation] = Field(default_factory=list, exclude=True)
    answer: str = Field(default="", exclude=True)


def calculate(spec: Calculation, rows: list[TableRow], *, default_region=None) -> Result:
    with localcontext() as ctx:
        # Preserve products of two bounded 27-digit inputs and sums before presentation.
        ctx.prec = 80
        return _calculate(spec, rows, default_region)


def activity_row(rows, code, month, column):
    return unique(
        [
            r
            for r in rows
            if r.fields.get("facility_code", "").casefold() == code.casefold()
            and r.fields.get("month") == month
            and column in r.fields
            and str(r.fields[column]).strip() != ""
        ],
        "facility activity",
    )


def _calculate(spec, rows, default_region):
    base = "kWh" if spec.factor_code == "GRID_ELEC" else "litre"
    lookup = spec.operation == "activity"
    if spec.factor_code in RECORD_UNITS:
        if not lookup:
            raise CannotAnswer("This field supports monthly record lookup only.")
        base = RECORD_UNITS[spec.factor_code]
    if lookup and (not spec.facility or len(spec.months) != 1 or spec.region or spec.method):
        raise CannotAnswer("Specify one facility and month without a factor region or method.")
    if not lookup and base == "kWh" and not spec.method:
        raise CannotAnswer("Specify location-based or market-based electricity.")
    if base == "litre" and spec.method:
        raise CannotAnswer("A grid accounting method cannot be applied to fuel.")
    if spec.unit:
        convert(Decimal(1), spec.unit, base)
    if spec.operation == "factor" and (spec.quantity is not None or spec.months or spec.facility):
        raise CannotAnswer("Request a factor without activity inputs.")
    if (
        spec.operation == "factor"
        and spec.unit
        and spec.unit.casefold()
        not in ({"kwh"} if base == "kWh" else {"l", "liter", "litre", "litres", "liters"})
    ):
        raise CannotAnswer(f"Specify the factor denominator in {base}.")
    sources = []

    def cite(item):
        if item.source not in sources:
            sources.append(item.source)
        return f"S{sources.index(item.source) + 1}"

    facility_record = None
    periods = spec.months
    if spec.facility or periods:
        if not spec.facility or not periods or spec.quantity is not None or spec.unit is not None:
            raise CannotAnswer(
                "Supply one facility and its months without a manual quantity or unit."
            )
        if len(set(periods)) != len(periods) or not all(
            re.fullmatch(r"(?:19|20)[0-9]{2}-(?:0[1-9]|1[0-2])", m) for m in periods
        ):
            raise CannotAnswer("Use distinct months in YYYY-MM format.")
        if spec.operation == "emissions" and len(periods) != 1:
            raise CannotAnswer("Select one month or request a total.")
        if spec.operation == "percentage_change" and (
            len(periods) != 2 or periods != sorted(periods)
        ):
            raise CannotAnswer("Specify two months in chronological order.")
        code, facility_record = resolve_facility(rows, spec.facility, allow_city=lookup)
        if facility_record:
            cite(facility_record)
    elif spec.operation in ("total", "percentage_change"):
        raise CannotAnswer("Specify a facility and the months to compare or total.")
    elif spec.operation == "emissions" and (spec.quantity is None or not spec.unit):
        raise CannotAnswer("Provide an activity amount and unit, or a facility and month.")

    if lookup:
        month = periods[0]
        if spec.year and spec.year != int(month[:4]):
            raise CannotAnswer("Specify a year consistent with the activity period.")
        column = COLUMNS[spec.factor_code]
        record = activity_row(rows, code, month, column)
        raw = record.fields[column]
        note = record.fields.get("note", "")
        if note and (len(note) > 500 or unsafe(note) or "<|" in note or "[" in note):
            raise CannotAnswer("Review the monthly record before using its note.", missing=True)
        if spec.factor_code == "NOTE":
            if not raw:
                raise CannotAnswer("No usable note was found.", missing=True)
            value = raw
        else:
            value = str(number(raw))
        label = {"NOTE": "Recorded note", "WATER": "Water", "WASTE": "Waste"}.get(
            spec.factor_code, f"{spec.factor_code} consumption"
        )
        cite(record)
        tags = " ".join(f"[S{i + 1}]" for i in range(len(sources)))
        qualifier = f" Recorded note: {note}." if note and spec.factor_code != "NOTE" else ""
        return Result(
            operation="activity",
            factor_code=spec.factor_code,
            method=None,
            region=None,
            region_source=None,
            steps=[],
            value=value,
            unit=base,
            formula=f"Monthly record ({column})",
            sources=sources,
            answer=f"{label} ({month}) = {value}{' ' + base if base else ''}.{qualifier} {tags}",
        )

    stored = facility_record.fields.get("region") if facility_record else None
    # GLOBAL is an explicit fuel factor selection, independent of the facility location.
    if base == "litre" and spec.region and spec.region.upper() == "GLOBAL":
        stored = None
    if stored and spec.region and stored.upper() != spec.region.upper():
        raise CannotAnswer("Requested region conflicts with the facility record.")
    region = stored or spec.region or (default_region if spec.facility else None)
    if not region:
        raise CannotAnswer(
            "Specify the factor region or explicitly select GLOBAL for a global factor."
        )
    region = region.upper()
    origin = "facility" if stored else "request" if spec.region else "tenant_default"
    example_sources = []
    steps = []
    amounts = []
    for month in periods or [None]:
        year = int(month[:4]) if month else spec.year
        if year is None or (spec.year and spec.year != year):
            raise CannotAnswer("Supply a factor year consistent with the activity period.")
        activity_source = None
        raw, unit = spec.quantity, spec.unit
        if month:
            column = COLUMNS[spec.factor_code]
            activity = activity_row(rows, code, month, column)
            raw, unit = activity.fields[column], base
            activity_source = cite(activity)
        elif raw is not None:
            activity_source = "user"
        normalized = convert(number(raw), unit, base) if raw is not None else None
        row, factor = select_factor(rows, spec, year, region, base)
        factor_tag = cite(row)
        if (
            "example" in row.fields.get("notes", "").casefold()
            and factor_tag not in example_sources
        ):
            example_sources.append(factor_tag)
        kg = normalized * factor if normalized is not None else None
        tonnes = kg / 1000 if kg is not None else None
        if tonnes is not None:
            amounts.append(tonnes)
        steps.append(
            Step(
                month=month,
                activity=str(raw) if raw is not None else None,
                input_unit=unit,
                normalized_activity=str(normalized) if normalized is not None else None,
                activity_source=activity_source,
                factor_source=factor_tag,
                year=year,
                factor=str(factor),
                factor_unit=f"kgCO2e/{base}",
                kg_co2e=str(kg) if kg is not None else None,
                tonnes_co2e=str(tonnes) if tonnes is not None else None,
            )
        )

    if spec.operation == "factor":
        value, unit, formula = steps[0].factor, steps[0].factor_unit, "Exact table lookup"
    elif spec.operation == "percentage_change":
        value, unit, formula = (
            display(percentage_change(*amounts)),
            "%",
            "(new tCO2e - old tCO2e) / old tCO2e × 100",
        )
    else:
        value, unit = display(sum(amounts)), "tCO2e"
        formula = "normalized activity × factor / 1000"
        if spec.operation == "total":
            formula = f"sum({formula})"
    tags = " ".join(f"[S{i + 1}]" for i in range(len(sources)))
    label = spec.operation.replace("_", " ").capitalize()
    period = ", ".join(periods) if periods else str(spec.year)
    method = f", {spec.method}-based" if spec.method else ""
    answer = f"{label} for {spec.factor_code} ({region}, {period}{method}) = {value} {unit}. {tags}"
    if spec.operation == "emissions":
        step = steps[0]
        answer += (
            f" Calculation: {step.normalized_activity} {base} × {step.factor} "
            f"{step.factor_unit} ÷ 1000 = {step.tonnes_co2e} tCO2e before rounding."
        )
    if example_sources:
        answer += " Example factors from the supplied table. " + " ".join(
            f"[{tag}]" for tag in example_sources
        )
    return Result(
        operation=spec.operation,
        factor_code=spec.factor_code,
        method=spec.method,
        region=region,
        region_source=origin,
        steps=steps,
        value=value,
        unit=unit,
        formula=formula,
        sources=sources,
        answer=answer,
    )
