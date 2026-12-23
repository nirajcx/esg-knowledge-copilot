"""Synthetic positive and negative regression tests for evidence-grounded verification."""

from backend.app.services.evidence import verify_grounded_draft


def test_accepts_single_and_multi_source_verbatim_claims():
    src1 = "Scope 2 covers purchased electricity consumed by the organization. Steam is included."
    src2 = "Records must be kept for 5 years after the reporting period ends."

    single = verify_grounded_draft(
        "Scope 2 covers purchased electricity consumed by the organization. [S1]",
        [src1, src2],
    )
    assert single.accepted
    assert single.citation_indices == (0,)
    assert single.answer.endswith("[S1]")

    # Multi-source order reversed: citation labels remap cleanly to [S1], [S2].
    multi = verify_grounded_draft(
        "Records must be kept for 5 years after the reporting period ends. [S2] "
        "Scope 2 covers purchased electricity consumed by the organization. [S1]",
        [src1, src2],
    )
    assert multi.accepted
    assert multi.citation_indices == (1, 0)
    assert "[S1]" in multi.answer and "[S2]" in multi.answer

    # Multi-sentence from one source.
    multi_sent = verify_grounded_draft(
        "Scope 2 covers purchased electricity consumed by the organization. [S1]\n"
        "Steam is included. [S1]",
        [src1],
    )
    assert multi_sent.accepted
    assert multi_sent.citation_indices == (0,)


def test_rejects_missing_invalid_and_malformed_citations():
    src = "Companies report Scope 1 emissions from owned boilers."
    assert verify_grounded_draft(src, [src]).reason == "missing_citation"
    assert verify_grounded_draft(f"{src} [S2]", [src]).reason == "invalid_citation"
    assert verify_grounded_draft(f"{src} [s 1]", [src]).reason == "invalid_citation"
    assert (
        verify_grounded_draft(f"{src} [S1]\nExtra uncited sentence.", [src]).reason
        == "missing_citation"
    )


def test_rejects_numeric_inconsistency_and_unsupported_paraphrase():
    src = "The validation team completes review within 10 working days."
    assert (
        verify_grounded_draft(
            "The validation team completes review within 15 working days. [S1]",
            [src],
        ).reason
        == "numeric_inconsistency"
    )
    assert (
        verify_grounded_draft(
            "Reviewers finish checking the submission in two business weeks. [S1]",
            [src],
        ).reason
        == "unsupported_paraphrase"
    )


def test_rejects_dropped_negation_condition_or_obligation():
    src_exc = "Purchased electricity is reported unless generated onsite for emergency backup."
    res_exc = verify_grounded_draft("Purchased electricity is reported [S1]", [src_exc])
    assert not res_exc.accepted
    assert res_exc.reason == "negation_or_condition_change"

    src_neg = "Estimated values are not permitted for final verified disclosures."
    res_neg = verify_grounded_draft("Estimated values are not permitted [S1]", [src_neg])
    # Exact substring keeping the negation word passes.
    assert res_neg.accepted

    src_obl = "All facilities must submit monthly diesel logs before day 5."
    res_obl = verify_grounded_draft("submit monthly diesel logs before day 5 [S1]", [src_obl])
    assert not res_obl.accepted
    assert res_obl.reason == "negation_or_condition_change"


def test_rejects_empty_and_too_short_claims():
    src = "Scope 2 guidance explains electricity reporting methods."
    assert not verify_grounded_draft("", [src]).accepted
    assert not verify_grounded_draft("[S1]", [src]).accepted
    assert not verify_grounded_draft("Scope 2 [S1]", [src]).accepted
    assert not verify_grounded_draft(f"{src} [S1]", []).accepted
