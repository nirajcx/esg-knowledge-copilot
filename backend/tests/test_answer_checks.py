"""Serving and evaluation must not pass a topical excerpt off as an answer."""

import pytest

from backend.app.services.answer_checks import verify_answer


@pytest.mark.parametrize(
    ("question", "text"),
    [
        ("How many days are logs retained?", "Logs are retained at two facilities."),
        ("Which year was the audit completed?", "The audit covers Scope 2 emissions."),
        ("What percentage of electricity was purchased?", "Electricity use reached 25 kWh."),
        ("What is the Scope 3 boundary?", "The Scope 1 boundary includes company vehicles."),
        ("Who oversees water use?", "Finance signs the annual travel declaration."),
        ("How many sites report?", "Sites report Scope 2 emissions."),
        ("Who approves logs? Who inspects turbines?", "Finance approves logs."),
    ],
)
def test_requested_detail_missing(question, text):
    result = verify_answer(question, text + " [S1]", [text])
    assert not result.accepted and result.reason == "missing_requested_detail"


def test_no_borrowing_details_from_uncited_sentence():
    text = "Finance checks invoices."
    assert not verify_answer(
        "Which year did Finance check invoices?",
        text + " [S1]",
        [text + " In 2020 the office moved."],
    ).accepted


def test_reject_partial_sentence_and_surplus_labels():
    text = "The deadline is Friday for domestic suppliers."
    q = "What is the deadline?"
    for draft in ("The deadline is Friday [S1]", text + " [S1] [S2]", text + " [S1]\n[S999]"):
        assert not verify_answer(q, draft, [text, "Other records are private."]).accepted


def test_no_padding_with_unrelated_claims():
    docs = ["Finance approves mileage logs.", "Training starts in September."]
    result = verify_answer(
        "Who approves mileage logs?", docs[0] + " [S1]\n" + docs[1] + " [S2]", docs
    )
    assert not result.accepted and result.reason == "unrelated_claim"


def test_accept_requested_details_and_preserve_remapping():
    docs = ["Finance approves mileage logs.", "Waste reports are kept for 30 days."]
    result = verify_answer(
        "How many days are waste reports kept? Who approves mileage logs?",
        docs[1] + " [S2]\n" + docs[0] + " [S1]",
        docs,
    )
    assert result.accepted and result.citation_indices == (1, 0)
    assert result.answer == docs[1] + " [S1] " + docs[0] + " [S2]"


@pytest.mark.parametrize(
    ("q", "text"),
    [
        ("How many working days are logs retained?", "Logs are retained for 7 calendar days."),
        ("How many days are logs retained?", "Two offices retain logs on business days."),
        ("How many inspections took place?", "Inspections began in 2021."),
        (
            "Which diesel selection policy applies?",
            "The petrol selection policy applies to imports.",
        ),
        ('Who approves "Unit B" invoices?', "Finance approves Unit A invoices."),
    ],
)
def test_reject_wrong_qualifiers(q, text):
    assert not verify_answer(q, text + " [S1]", [text]).accepted


def test_related_wording_is_not_a_mismatch():
    text = "Receipts must be retained for seven working days."
    assert verify_answer("How many days should they be kept?", text + " [S1]", [text]).accepted


@pytest.mark.parametrize(
    "text",
    [
        "Operations drafted the travel budget.",
        "Operations reviewed the travel budget.",
        "Operations did not approve the travel budget.",
        "Operations may approve the travel budget.",
        "The travel budget was approved.",
        "The travel budget was approved by 2023.",
        "The travel budget was approved by Friday.",
        "The travel budget was approved by the end of March.",
        "Finance approved the marketing budget.",
        "Operations drafted the travel budget and approved the roster.",
        "The travel budget is awaiting approval.",
    ],
)
def test_approval_requires_evidence_of_actor_and_action(text):
    result = verify_answer("Who approved the travel budget?", text + " [S1]", [text])
    assert not result.accepted and result.reason == "missing_requested_role"


@pytest.mark.parametrize(
    ("question", "text"),
    [
        ("Who approved the travel budget?", "The travel budget was approved by Finance."),
        ("Who approved the travel budget?", "Finance authorized the travel budget."),
        ("Who drafted the register?", "The analyst wrote the register."),
        ("Which team reviews the monthly accounts?", "Finance reviews the monthly accounts."),
        ("Who is responsible for submitting forms?", "The auditor files the forms."),
        ("Who may verify readings?", "The coordinator may verify readings."),
    ],
)
def test_actor_alignment_supports_related_verbs_and_passive_voice(question, text):
    assert verify_answer(question, text + " [S1]", [text]).accepted


def test_actor_requires_the_cited_action_even_when_other_source_supports_it():
    docs = ["Analysts prepared the inventory.", "The director approved the inventory."]
    q = "Who approved the inventory?"
    assert not verify_answer(q, docs[0] + " [S1]", docs).accepted
    assert verify_answer(q, docs[1] + " [S2]", docs).citation_indices == (1,)


def test_multi_record_alignment_keeps_verbatim_requirement():
    docs = ["The calibration team logs the weight.", "Technicians weigh the sample."]
    q = "What is weighed and which team records the measurement?"
    draft = docs[1] + " [S2]\n" + docs[0] + " [S1]"
    result = verify_answer(q, draft, docs)
    assert result.accepted and result.citation_indices == (1, 0)
    assert not verify_answer(q, draft.replace("logs", "records"), docs).accepted
    assert not verify_answer(q, docs[1] + " [S2]", docs).accepted
