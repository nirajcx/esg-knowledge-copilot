"""Regression tests for multi-document grounding, clause synthesis, deduplication, and guards."""

from __future__ import annotations

from uuid import uuid4

import pytest

from backend.app.services.answer_checks import (
    synthesize_clauses,
    verify_answer,
    verify_with_repair,
)
from backend.app.services.retrieval import (
    Citation,
    _clause_matches,
    _dedupe_citations,
    _select_multi_clause,
    retrieve,
    split_clauses,
)


def _cite(filename: str, quote: str, *, file_id=None) -> Citation:
    fid = file_id or uuid4()
    pid = uuid4()
    return Citation(
        file_id=fid,
        passage_id=pid,
        filename=filename,
        sha256="a" * 64,
        page=1,
        sheet=None,
        row=None,
        quote=quote,
        open_url=f"/api/files/{fid}/view?page=1",
    )


def test_split_clauses_and_per_clause_number_framework_matching():
    q = "When must leaks exceeding 2 kg be logged under GRI? And what did Depot B ship?"
    clauses = split_clauses(q)
    assert len(clauses) == 2
    assert _clause_matches("Leaks exceeding 2 kg must be logged under GRI.", {"2"}, {"gri"})
    assert not _clause_matches("Leaks exceeding 5 kg must be logged.", {"2"}, {"gri"})
    assert _clause_matches("Depot B shipped 12 tonnes of solvent.", set(), set())


def test_dedupe_and_distinct_file_selection_for_multi_clause():
    fid_a, fid_b = uuid4(), uuid4()
    dup_1 = _cite("doc_a_v1.txt", "Pump checks occur every Monday.", file_id=fid_a)
    dup_2 = _cite("doc_a_v2.txt", "Pump checks occur every Monday", file_id=uuid4())
    doc_a_other = _cite("doc_a_v1.txt", "Valve seals are replaced quarterly.", file_id=fid_a)
    doc_b = _cite("doc_b.txt", "Calibration records stay archived for 6 years.", file_id=fid_b)

    assert len(_dedupe_citations([dup_1, dup_2, doc_b])) == 2
    picked = _select_multi_clause(
        [[dup_1, dup_2, doc_a_other], [dup_1, doc_a_other, doc_b]], limit=2
    )
    assert [c.file_id for c in picked] == [fid_a, fid_b]
    assert picked[0].quote == dup_1.quote and picked[1].quote == doc_b.quote


def test_contradictory_documents_fail_closed_in_synthesis():
    sources = [
        "Compliance archives must be retained for 5 years.",
        "Compliance archives must be retained for 7 years.",
    ]
    q = "How long must compliance archives be retained? And which team audits sensors?"
    res = synthesize_clauses(q, sources)
    assert not res.accepted
    assert res.reason == "ambiguous_clause_evidence"


def test_reversed_source_order_and_bijection_repair():
    sources = [
        "One metric tonne equals 1,000 kilograms for Acme mass totals.",
        "The 2026 Acme location grid factor for West Hub is 0.74 kg CO2e per kWh.",
    ]
    q = (
        "How many kilograms equal one metric tonne under Acme rules? "
        "And what is West Hub's 2026 location grid factor?"
    )
    # Reversed draft order relative to sources
    for ordered in (sources, list(reversed(sources))):
        text = ordered[1] + " " + ordered[0]
        res = verify_with_repair(q, text, ordered)
        assert res.accepted and res.repaired and res.citation_indices == (1, 0)
        assert res.answer == ordered[1] + " [S1] " + ordered[0] + " [S2]"

    # Tie (no strictly stronger distinct overlap) must fail closed
    ambig_q = "What rule applies to Site A? What rule applies to Site A?"
    ambig_src = ["Site A follows rule alpha.", "Site A follows rule beta."]
    assert not verify_with_repair(ambig_q, ambig_src[0] + " " + ambig_src[1], ambig_src).accepted


def test_partial_clause_support_never_claims_full_answer():
    sources = [
        "Backup generators operated on site are classified under Scope 1 emissions.",
        "Warehouse cardboard shipments must be weighed before departure.",
    ]
    q = "How are backup generators classified? And what penalty fee applies to late shipping?"
    res = synthesize_clauses(q, sources)
    assert not res.accepted
    assert res.reason == "partial_clause_support"
    assert res.citation_indices == (0,)
    assert "[S1]" in res.answer and "[S2]" not in res.answer


def test_named_site_guard_blocks_wrong_facility_and_allows_possessive_org():
    # Wrong facility leak must be blocked even when topic words match verbatim
    wrong_site = "North Hub recorded 14,200 kilolitres of municipal water intake in January 2026."
    res_leak = verify_answer(
        "Which municipal water intake volume did South Mill report in January 2026?",
        wrong_site + " [S1]",
        [wrong_site],
    )
    assert not res_leak.accepted and res_leak.reason == "missing_requested_detail"

    # Possessive organization name must not be mistaken for a missing city/site location
    policy = "Emergency backup diesel generators on premises are classified under Scope 1."
    res_org = verify_answer(
        "How are emergency backup diesel generators classified in Horizon's inventory?",
        policy + " [S1]",
        [policy],
    )
    assert res_org.accepted


@pytest.mark.parametrize(
    ("claim", "expected"),
    [
        ("Post-lock adjustments require VP Operations sign-off.", True),
        ("Post-lock adjustments require Finance Director approval.", True),
        ("Post-lock adjustments require sign-off.", False),
        ("Post-lock adjustments do not require VP Operations sign-off.", False),
        ("Post-lock adjustments were signed off by Friday.", False),
    ],
)
def test_governance_sign_off_role_check(claim, expected):
    q = "Who must sign off post-lock adjustments?"
    res = verify_answer(q, claim + " [S1]", [claim])
    assert res.accepted == expected


def test_semicolon_does_not_hide_unsupported_clause():
    question = "How are generators classified; what penalty applies to late shipping?"
    source = "Backup generators are classified under Scope 1 emissions."
    assert not verify_answer(question, source + " [S1]", [source]).accepted
    assert synthesize_clauses(question, [source]).reason == "partial_clause_support"
    assert len(split_clauses("What is measured?Who records it?")) == 2


def test_temporal_sequence_does_not_establish_causality():
    source = "Water use dropped following the annual audit."
    assert not verify_answer("Why did water use drop?", source + " [S1]", [source]).accepted


def test_second_clause_cannot_relax_first_clause_year():
    wrong = _cite("old.txt", "Solar generation totals for 2022 were 900 kWh.")
    other = _cite("fleet.txt", "Fleet inspections occur monthly.")
    hits = retrieve(
        None,
        None,
        "Solar generation totals for 2025? Fleet inspections?",
        prose=True,
        items={c.passage_id: c for c in (wrong, other)},
    )
    assert hits == [other]
