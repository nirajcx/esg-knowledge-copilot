"""Synthetic checks for the private three-arm evaluation."""

import pytest

from ml.evaluation.sft_comparison import ARMS, prompt, score, summarize

ROW = dict(
    id="sample",
    question="What does the policy require?",
    category="indirect",
    evidence=["File a quarterly report.", "Retain invoices for seven years."],
    expected_status="answered",
    support=[2],
)


def test_only_evidence_and_question_reach_generator():
    assert prompt(ROW) == prompt(dict(question=ROW["question"], evidence=ROW["evidence"]))
    assert "[S2] record (2)" in prompt(ROW)[1]["content"]


def test_distinguish_label_match_verification_and_repair():
    text = ROW["evidence"][1]
    assert score(ROW, text + " [S2]")["raw_supported"]
    assert score(ROW, text)["repair_only"]
    assert not score(ROW, text)["raw_supported"]
    assert not score(ROW, text + " [S1]")["repair_only"]
    result = score(ROW, "Discard invoices after two months. [S2]")
    assert result["expected_labels"] and not result["raw_supported"]


def test_required_records_and_negatives():
    pair = ROW | dict(support=[1, 2])
    assert not score(pair, "File a quarterly report. [S1]")["raw_supported"]
    assert score(pair, "Retain invoices for seven years. [S2]\nFile a quarterly report. [S1]")[
        "raw_supported"
    ]
    negative = ROW | dict(expected_status="not_found", support=[])
    assert score(negative, "NOT_FOUND")["exact_abstention"]
    assert "expected_labels" not in score(negative, "")
    assert score(negative, "File a quarterly report. [S1]")["negative_verifier_accept"]
    assert not score(negative, "Unknown")["exact_abstention"]


def test_complete_pairs_required():
    rows = [dict(id="sample", arm=a, answer="NOT_FOUND", seconds=1.0) for a in ARMS]
    assert summarize([ROW], rows)["base"]["groups"]["indirect"]["false_abstention"] == 1
    for broken in (rows[:-1], rows + rows[:1]):
        with pytest.raises(ValueError, match="Duplicate"):
            summarize([ROW], broken)


def test_guard_results_are_separate_from_raw_verifier_and_reference_controls():
    from ml.evaluation.sft_comparison import reference_controls

    negative = ROW | dict(
        question="Who approved the lease?",
        expected_status="not_found",
        evidence=["The buyer drafted the lease."],
        support=[],
    )
    metrics = score(negative, negative["evidence"][0] + " [S1]")
    assert metrics["negative_verifier_accept"] and not metrics["negative_guard_accept"]
    assert reference_controls([ROW, negative]) == {"total": 1, "accepted": 1}
    positive = score(ROW, ROW["evidence"][1] + " [S2]")
    assert positive["raw_supported"] and positive["guarded_supported"]


def test_guard_replay_rejects_duplicates_and_counts_wrong_support():
    from ml.evaluation.replay_guard import evaluate

    rows = [dict(ROW, support=[1, 2]), dict(ROW, id="other", support=[])]
    outputs = [dict(id=r["id"], arm="test", answer=r["evidence"][1] + " [S2]") for r in rows]
    counts = evaluate(rows, outputs)["counts"]
    assert counts["multi"]["guard_unsupported"] == 1
    assert counts["negative"]["with_repair_unsupported"] == 1
    for bad in (outputs[:1], outputs[:1] * 2, [outputs[0], dict(outputs[1], arm="other")]):
        with pytest.raises(ValueError, match="mixed"):
            evaluate(rows, bad)
