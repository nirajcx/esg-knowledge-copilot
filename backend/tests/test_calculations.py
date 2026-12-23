"""Synthetic units, ambiguous data and rounding. No private cases."""

from decimal import Decimal
from uuid import uuid4

import pytest
from pydantic import ValidationError

from backend.app.services.calculations import (
    Calculation,
    CannotAnswer,
    TableRow,
    calculate,
    convert,
    number,
)
from backend.app.services.questions import parse_calculation
from backend.app.services.retrieval import Citation, fuse


def row(**fields):
    return TableRow.from_fields(
        fields,
        Citation(
            file_id=uuid4(),
            passage_id=uuid4(),
            filename="data.csv",
            sha256="0" * 64,
            page=None,
            sheet="CSV",
            row=2,
            quote=str(fields),
            open_url="/test",
        ),
    )


def grid(**values):
    return row(
        **(
            {
                "factor_code": "GRID_ELEC",
                "unit": "kgCO2e/kWh",
                "year": "2024",
                "region": "IN",
                "method": "location",
                "value": "0.555",
            }
            | values
        )
    )


def spec(**values):
    return Calculation(
        **(
            {
                "operation": "emissions",
                "factor_code": "GRID_ELEC",
                "method": "location",
                "region": "IN",
                "year": 2024,
                "quantity": "1,000",
                "unit": "kWh",
            }
            | values
        )
    )


@pytest.mark.parametrize("quantity,unit", [("1,000", "kWh"), ("1", "MWh"), ("1000000", "Wh")])
def test_exact_match_and_round_half_up(quantity, unit):
    correct = grid()
    result = calculate(
        spec(quantity=quantity, unit=unit),
        [
            grid(region="US"),
            grid(year="2023"),
            grid(method="market"),
            grid(unit="kgCO2e/litre"),
            correct,
        ],
    )
    assert result.sources == [correct.source]
    assert Decimal(result.steps[0].tonnes_co2e) == Decimal("0.555")
    assert result.value == "0.56" and result.steps[0].activity_source == "user"


@pytest.mark.parametrize("code", ["DIESEL", "PETROL", "LPG"])
def test_fuel_requires_explicit_region(code):
    factor = row(factor_code=code, region="GLOBAL", year="2024", unit="kgCO2e/litre", value="2.5")
    request = spec(factor_code=code, method=None, unit="kL", quantity=2)
    with pytest.raises(CannotAnswer) as e:
        calculate(request, [factor])
    assert e.value.status == "not_found"
    result = calculate(request.model_copy(update={"region": "GLOBAL"}), [factor])
    assert result.value == "5.00"


@pytest.mark.parametrize(
    "raw", ["", None, True, "NaN", "Infinity", "-1", "1e100", "2,00", "3.5.1", "1" * 16]
)
def test_bad_values(raw):
    with pytest.raises(CannotAnswer):
        number(raw)


def test_no_lossy_json_quantities():
    for invalid in (True, 1.23):
        with pytest.raises(ValidationError):
            spec(quantity=invalid)


def test_zero_is_valid_missing_and_ambiguous_are_not():
    assert calculate(spec(quantity=0), [grid()]).value == "0.00"
    for request, rows in [
        (spec(quantity=None), [grid()]),
        (spec(method=None), [grid()]),
        (spec(), [grid(), grid(value="3")]),
        (spec(), [grid(value="")]),
        (spec(year=None), [grid()]),
    ]:
        with pytest.raises(CannotAnswer) as exc:
            calculate(request, rows)
        assert exc.value.status == "needs_clarification"
    with pytest.raises(CannotAnswer):
        convert(Decimal("123"), "litre", "kWh")


def activity(month, amount):
    return row(facility_code="AA", month=month, electricity_kwh=amount)


def test_named_facility_uses_exact_rows_and_total_before_rounding():
    records = [
        grid(),
        row(facility_code="AA", name="Mill", region="IN"),
        activity("2024-01", "8"),
        activity("2024-02", "8"),
        row(facility_code="BB", month="2024-02", electricity_kwh="900"),
    ]
    request = spec(
        region=None,
        facility="Mill",
        months=["2024-01", "2024-02"],
        operation="total",
        unit=None,
        quantity=None,
    )
    result = calculate(request, records)
    assert (
        result.value == "0.01" and result.region_source == "facility" and len(result.sources) == 4
    )
    assert result.steps[0].factor_source == result.steps[1].factor_source
    for bad in (
        records[:-2],
        records + [activity("2024-01", "15")],
        records[:2] + [activity("2024-01", "")] + records[3:],
    ):
        with pytest.raises(CannotAnswer):
            calculate(request, bad)
    with pytest.raises(CannotAnswer):
        calculate(request.model_copy(update={"region": "UK"}), records)


def test_percentage_change_by_period_and_zero_baseline():
    request = spec(
        year=None,
        facility="AA",
        months=["2024-12", "2025-01"],
        operation="percentage_change",
        unit=None,
        quantity=None,
    )
    records = [grid(), grid(year="2025", value="1.11"), activity("2025-01", "5")]
    assert calculate(request, [*records, activity("2024-12", "20")]).value == "-50.00"
    with pytest.raises(CannotAnswer):
        calculate(request, [*records, activity("2024-12", "0")])
    with pytest.raises(CannotAnswer):
        calculate(request.model_copy(update={"year": 2024}), records)


def test_routing_fail_closed():
    for text in [
        "Calculate 1 kWh and 2 kWh in India",
        "Calculate -3 MWh in India",
        "Compare location and market electricity factors in India",
        "Calculate 1 MWh in India for 2023 or 2024",
        "Calculate diesel and petrol",
        "Calculate Scope 1 electricity for 80 kWh in India",
        "How many litres of diesel did a facility consume in June 2024?",
        "Calculate 1 MWh plus 5 gallons of fuel in India",
    ]:
        with pytest.raises(CannotAnswer):
            parse_calculation(text, [])
    parsed = parse_calculation("Calculate 1,000 kWh in India location-based for 2024", [])
    assert calculate(parsed, [grid()]).value == "0.56"


def test_rank_agreement_beats_one_high_hit():
    assert fuse(["a", "b"], ["c", "b"]) == ["b", "a", "c"]
