import pytest

from backend.app.services.evidence import Evidence, check_reply


def test_supplier_nonresponse_cannot_be_reported_as_zero():
    result = check_reply("Enter 0 for the supplier response rate. [S1]", [])
    assert result.status == "not_found"
    assert "0" not in result.answer
    assert not result.citations


def test_unknown_or_wrong_reporting_year_blocks_answer():
    result = check_reply(
        "Yes. [S1]", [Evidence("Factor", 2025), Evidence("Undated")], requested_year=2023
    )
    assert result.reason == "year_mismatch"
    assert "2023" in result.answer


def test_missing_quantity_requires_clarification():
    result = check_reply(
        "Use this factor. [S1]",
        [Evidence("kg CO2e per tonne")],
        missing_inputs=("annual quantity in tonnes",),
    )
    assert result.status == "needs_clarification"
    assert "annual quantity in tonnes" in result.answer


@pytest.mark.parametrize("answer", ["Yes", "[S1]", "Yes [S1] [S2", "Yes [S1] [S0]", "Yes [S2]"])
def test_invalid_citation_never_returns_generated_answer(answer):
    result = check_reply(answer, [Evidence("Sample")])
    assert result.status == "unsupported"
    assert result.answer != answer


def test_year_filter_does_not_renumber_or_accept_mixed_years():
    records = [Evidence("A", 2024), Evidence("B", 2025)]
    good = check_reply("B [S2]", records, requested_year=2025)
    assert good.status == "candidate" and good.citations == ("S2",)
    assert check_reply("A [S1] B [S2]", records, requested_year=2025).status == "unsupported"
