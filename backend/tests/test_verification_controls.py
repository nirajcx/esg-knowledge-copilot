"""Paired positive and negative controls for grounded verification and numerical integrity."""

from __future__ import annotations

from decimal import Decimal
from uuid import uuid4

import pytest

from backend.app.services.answer_checks import (
    assess_claim_support,
    synthesize_clauses,
    verify_answer,
)
from backend.app.services.calculations import (
    Calculation,
    CannotAnswer,
    TableRow,
    calculate,
    display,
    percentage_change,
)
from backend.app.services.evidence import verify_grounded_draft
from backend.app.services.retrieval import Citation


def _row(fields: dict[str, str], filename: str = "data.csv") -> TableRow:
    fid = uuid4()
    cite = Citation(
        file_id=fid,
        passage_id=uuid4(),
        filename=filename,
        sha256="b" * 64,
        page=None,
        sheet="Sheet1",
        row=2,
        quote=" | ".join(fields.values()),
        open_url=f"/api/files/{fid}/view?sheet=Sheet1&row=2",
    )
    return TableRow.from_fields(fields, cite)


@pytest.mark.parametrize(
    ("question", "good", "bad"),
    [
        # Explicit year mismatch
        (
            "What was the 2024 grid emission factor?",
            "The 2024 grid emission factor was 0.65 kg CO2e per kWh.",
            "The 2026 grid emission factor was 0.74 kg CO2e per kWh.",
        ),
        # Explicit currency mismatch
        (
            "What carbon shadow price in EUR applies to capital projects?",
            "A carbon shadow price of 85 EUR per tonne applies to capital projects.",
            "A carbon shadow price of 92 USD per tonne applies to capital projects.",
        ),
        # Explicit unit mismatch
        (
            "What is the electricity factor in kg CO2e per MWh?",
            "The electricity factor is 640 kg CO2e per MWh.",
            "The electricity factor is 0.64 kg CO2e per kWh.",
        ),
        # Unsupported causal conclusion
        (
            "Why did boiler fuel use increase in March?",
            "Boiler fuel use increased in March because backup heaters ran during cold weather.",
            "Boiler fuel use increased in March by 18%.",
        ),
        # Exclusion/prohibition polarity
        (
            "What is prohibited for winter trailer fuel blends?",
            "Blending above 20% biodiesel is prohibited in winter trailer fuel tanks.",
            "Standard diesel is delivered to winter trailer fuel tanks.",
        ),
        # Cross-document / wrong named site
        (
            "What water volume did West Mill log in January?",
            "West Mill logged 1,400 kilolitres of water in January.",
            "East Hub logged 1,400 kilolitres of water in January.",
        ),
        # Cross-document / wrong proper-noun entity modifier ("the North packaging audit")
        (
            "When is the North packaging audit due?",
            "The North packaging audit is due in September.",
            "The South packaging audit is due in July.",
        ),
    ],
)
def test_paired_positive_and_negative_controls_under_permutation(
    question: str, good: str, bad: str
):
    for sources in ([good, bad], [bad, good]):
        gi = sources.index(good) + 1
        bi = sources.index(bad) + 1
        assert verify_answer(question, f"{good} [S{gi}]", sources).accepted is True
        assert verify_answer(question, f"{bad} [S{bi}]", sources).accepted is False


def test_wrong_document_attribution_and_keyword_overlap_rejected():
    sources = [
        "Backup diesel generators fall under Scope 1 direct emissions.",
        "Purchased district cooling falls under Scope 2 indirect emissions.",
    ]
    # Valid citation syntax [S2], wrong document for the claim
    res = assess_claim_support(
        "How are backup diesel generators classified?",
        f"{sources[0]} [S2]",
        sources,
    )
    assert res["citation_syntax_ok"] is True
    assert res["verbatim_verified"] is False
    assert res["question_aligned"] is False

    # Harmless paraphrase keeps syntax compliance separate from verbatim verification
    para = assess_claim_support(
        "How are backup diesel generators classified?",
        "Diesel backup generators belong to Scope 1 emissions. [S1]",
        sources,
    )
    assert para["citation_syntax_ok"] is True
    assert para["verbatim_verified"] is False
    assert para["question_aligned"] is False
    assert para["verbatim_reason"] == "unsupported_paraphrase"


@pytest.mark.parametrize(
    ("source", "truncated"),
    [
        (
            "Estimated emissions were 120 tCO2e for Q1.",
            "emissions were 120 tCO2e for Q1.",
        ),
        (
            "Unverified solar totals reached 400 kWh in May.",
            "solar totals reached 400 kWh in May.",
        ),
        (
            "Logs are retained until third-party assurance finishes.",
            "Logs are retained.",
        ),
        (
            "Output increased because production doubled during April.",
            "Output increased.",
        ),
    ],
)
def test_truncating_qualifier_or_causal_word_is_rejected(source: str, truncated: str):
    res = verify_grounded_draft(f"{truncated} [S1]", [source])
    assert not res.accepted
    assert res.reason == "negation_or_condition_change"


def test_cross_document_entity_confusion_rejected():
    sources = [
        "Plant coordinators draft monthly activity workbooks.",
        "The Controller approves annual emissions disclosures.",
    ]
    # Confused claim combining subject from S1 with object from S2
    confused = "Plant coordinators approve annual emissions disclosures. [S1] [S2]"
    assert not verify_answer(
        "Who approves annual emissions disclosures?", confused, sources
    ).accepted
    assert verify_answer(
        "Who approves annual emissions disclosures?",
        f"{sources[1]} [S2]",
        sources,
    ).accepted


def test_missing_csv_cell_is_not_found_never_zero_and_rounding_is_exact():
    rows = [
        _row({"facility_code": "PL-1", "month": "2026-01", "electricity_kwh": ""}),
        _row({"facility_code": "PL-1", "month": "2026-02", "electricity_kwh": "1250"}),
        _row(
            {
                "factor_code": "GRID_ELEC",
                "region": "IN",
                "year": "2026",
                "value": "0.555",
                "unit": "kgCO2e/kWh",
                "method": "location",
            },
            filename="factors.csv",
        ),
    ]
    # Empty cell MUST raise missing (not_found), never coerce to 0 or bad input
    with pytest.raises(CannotAnswer) as exc_info:
        calculate(
            Calculation(
                operation="activity",
                factor_code="GRID_ELEC",
                facility="PL-1",
                months=["2026-01"],
            ),
            rows,
        )
    assert exc_info.value.status == "not_found"

    # Zero baseline percentage change raises clarification, never divides by zero
    with pytest.raises(CannotAnswer) as z_exc:
        percentage_change(Decimal("0"), Decimal("10"))
    assert z_exc.value.status == "needs_clarification"

    # Exact unit conversion + ROUND_HALF_UP (1.25 MWh * 0.555 kg/kWh / 1000 = 0.69375 -> 0.69)
    res = calculate(
        Calculation(
            operation="emissions",
            factor_code="GRID_ELEC",
            region="IN",
            year=2026,
            method="location",
            quantity="1.25",
            unit="MWh",
        ),
        rows,
    )
    assert res.value == "0.69"
    assert display(Decimal("1.005")) == "1.01"


def test_incomplete_and_contradictory_multi_clause_controls():
    conflict = [
        "Audit records must be retained for 5 years.",
        "Audit records must be retained for 10 years.",
    ]
    assert (
        synthesize_clauses(
            "How long must audit records be retained? Which gas is listed?", conflict
        ).reason
        == "ambiguous_clause_evidence"
    )
    irrelevant = ["Drivers carry spill kits.", "Forklifts use lithium batteries."]
    assert (
        synthesize_clauses(
            "What is the 2025 diesel factor? Who signs off restatements?", irrelevant
        ).reason
        == "no_supported_clauses"
    )
