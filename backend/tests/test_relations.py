"""Synthetic evidence relations, including counterexamples and changed source values."""

from uuid import uuid4

import pytest

from backend.tests.test_calculations import row
from backend.tests.test_facts import ask


@pytest.mark.parametrize(
    ("question", "source", "value"),
    [
        (
            "Which scope covers purchased steam?",
            "Scope 2 emissions result from purchased heat and steam.",
            "Scope 2",
        ),
        (
            "How do we classify purchased heat?",
            "Scope 2 emissions include purchased heat.",
            "Scope 2",
        ),
        (
            "Which scope covers oil burned in owned furnaces?",
            "Scope 1 emissions include combustion in owned furnaces.",
            "Scope 1",
        ),
        ("Is oxygen the same gas as ozone?", "The gases include oxygen (O2) and ozone (O3).", "O3"),
        (
            "What is the purpose of a reference period?",
            "A reference period gives you a standard against which you can compare performance.",
            "compare performance",
        ),
        (
            "What quantity should we record for onsite discharge?",
            "Onsite discharge must be reported as the metered volume, not the permit limit.",
            "not the permit limit",
        ),
    ],
)
def test_supported_relations(monkeypatch, question, source, value):
    result = ask(monkeypatch, question, source)
    assert result.status == "answered" and value in result.answer and "[S1]" in result.answer


@pytest.mark.parametrize(
    ("question", "source"),
    [
        ("Which scope covers purchased steam?", "Scope 2 excludes purchased steam."),
        (
            "Which scope covers purchased steam?",
            "Scope 2 covers purchased heat. Steam is also available.",
        ),
        (
            "Which scope covers purchased steam?",
            "Scope 1 covers owned boilers. Scope 2 covers purchased heat.",
        ),
        (
            "Which scope covers purchased steam?",
            "Scope 2 covers purchased steam unless sold to third parties.",
        ),
        ("Is oxygen the same gas as ozone?", "Oxygen and ozone are mentioned together."),
        ("What is the purpose of a reference period?", "A reference period was changed in 2019."),
        ("Which scope covers purchased heat and diesel?", "Scope 2 covers purchased heat."),
    ],
)
def test_weak_evidence(monkeypatch, question, source):
    assert ask(monkeypatch, question, source).status != "answered"


def test_disagreement(monkeypatch):
    result = ask(
        monkeypatch,
        "Which scope covers purchased heat?",
        "Scope 2 includes purchased heat.",
        "Scope 3 includes purchased heat.",
    )
    assert result.status == "needs_clarification" and not result.sources


def tenant_source(text):
    return row().source.model_copy(update={"shared": False, "row": None, "page": 1, "quote": text})


def test_month_calendar():
    from backend.app.services.policy_answers import policy_answer

    src = tenant_source(
        "The baseline for a new site is its first 6 full calendar months of data. If a site starts in the middle of a month, the baseline starts from the first full month."
    )
    answer, sources = policy_answer(
        "How is the baseline set for a new site starting on 18 December?", [src]
    )
    assert "January" in answer and "6" in answer and sources == [src]
    assert not policy_answer(
        "How is the baseline set for a new site starting on 31 February?", [src]
    )
    assert not policy_answer(
        "How is the baseline set for a new site starting on 18 December?",
        [tenant_source("The baseline is reviewed each year.")],
    )


def test_versioned_method():
    from backend.app.services.policy_answers import policy_answer

    rule = tenant_source(
        "Location-based method: for sites in Canada, always use the provincial grid factor."
    )
    scope = rule.model_copy(
        update={
            "passage_id": uuid4(),
            "quote": "The policy applies to Scope 2 (purchased electricity) calculations for all sites.",
        }
    )
    q = "Which grid factor do we use for location-based Scope 2 at Canadian sites?"
    answer, sources = policy_answer(q, [rule, scope])
    assert "provincial" in answer and len(sources) == 2
    assert not policy_answer(q, [rule, scope.model_copy(update={"file_id": uuid4()})])
    assert not policy_answer(q.replace("Canadian", "German"), [rule, scope])


def test_normalization_needs_all_three_statements():
    from backend.app.services.relations import domain_answer

    q = "Why should we measure waste per unit of turnover?"
    formula = tenant_source("Waste is normalized by dividing total waste by an activity measure.")
    basis = formula.model_copy(
        update={"passage_id": uuid4(), "quote": "Normalizing factors include turnover."}
    )
    reason = formula.model_copy(
        update={
            "passage_id": uuid4(),
            "quote": "Normalized data is helpful in comparing different years.",
        }
    )
    assert not domain_answer(q, [formula, basis])
    assert not domain_answer(q, [formula, basis, reason.model_copy(update={"page": 3})])
    answer, sources = domain_answer(q, [formula, basis, reason])
    assert "comparing different years" in answer and len(sources) == 3


def test_past_changes_need_applicable_rule():
    from backend.app.services.policy_answers import historical_rule

    src = tenant_source(
        "New factors apply from 1 July. Past data is not recalculated unless a source unit was incorrect."
    )
    scope = src.model_copy(
        update={"passage_id": uuid4(), "quote": "This covers calculations for all facilities."}
    )
    rows = [row(facility_code="M1", name="Maple Works", city="Maple")]
    q = "We introduced new factors in March 2024. Should we revise prior Maple Works emissions?"
    assert not historical_rule(q, [src], rows)
    assert not historical_rule(q, [src, scope], [])
    answer, cited = historical_rule(q, [src, scope], rows)
    assert "1 July" in answer and "unless a source unit was incorrect" in answer and len(cited) == 3
    assert not historical_rule(q, [src, scope.model_copy(update={"sha256": "x"})], rows)


def test_compliance_is_not_inferred():
    from backend.app.services.policy_answers import compliance_summary

    a = tenant_source('All vendors with contracts are "key vendors".')
    b = a.model_copy(
        update={
            "passage_id": uuid4(),
            "quote": "Key vendors must sign a report. Compliance is confirmed only after Audit checks it.",
        }
    )
    q = "Are our suppliers compliant?"
    answer, _ = compliance_summary(q, [a, b])
    assert "cannot confirm" in answer and "Audit checks it" in answer
    assert not compliance_summary(q, [a, b.model_copy(update={"file_id": uuid4()})])


def test_role_constraints_come_from_source():
    from backend.app.services.policy_answers import policy_answer

    q = "May one person own the inventory and review it?"
    src = tenant_source(
        "Assign one Inventory Owner and one Independent Reviewer. They must be different individuals."
    )
    assert policy_answer(q, [src])[0].startswith("No.")
    assert not policy_answer(
        q, [tenant_source("Assign one Inventory Owner and one Independent Reviewer.")]
    )
    assert not policy_answer(q.replace("inventory", "payments"), [src])


def test_cooking_intent():
    from backend.app.api.chat import blocked

    assert blocked("Share a recipe for soup")
    assert not blocked("Which recipe generates the least food waste?")


def test_naming_exception_and_scope_exception(monkeypatch):
    q = "Which scope covers purchased district heat?"
    evidence = "Scope 2 covers purchased heat. Heat is delivered through a district network. "
    naming = "The term energy is used here to refer to heat except in the glossary."
    assert ask(monkeypatch, q, evidence + naming).status == "answered"
    assert ask(monkeypatch, q, evidence + "Exceptions apply to exported heat.").status != "answered"
    assert ask(monkeypatch, q, "Scope 2 covers purchased heat.").status != "answered"
