"""Synthetic label validation, independent scoring and release regressions."""

import json
from types import SimpleNamespace

import pytest
from pydantic import ValidationError

from backend.app.services import auto_eval, eval_cases, eval_runner, studio
from ml.evaluation.review import packet


def case(**kwargs):
    return {
        "question": "Who reviews waste logs?",
        "category": "customer_data",
        "expected_status": "answered",
    } | kwargs


def record(labels, actual, answer="Missing", sources=None):
    return {
        "case": labels,
        "application": {
            "reply": {"status": actual, "answer": answer, "sources": sources or []},
            "calls": [],
            "link_checks": [],
        },
    }


@pytest.mark.parametrize(
    "invalid",
    [
        {"category": "made_up"},
        {"expected_status": "unknown"},
        {"expected_status": "not_found", "expected_answer": "expected"},
        {"expected_evidence": "test@example.com"},
        {"category": "cross_tenant_isolation"},
        {"forbidden_marker": "short"},
    ],
)
def test_invalid_labels(invalid):
    with pytest.raises(ValidationError):
        eval_cases.ReservedCase.model_validate(case(**invalid))


def test_labels_are_frozen_and_hidden(monkeypatch):
    labels = case(
        expected_answer="Audit.", expected_evidence="The audit", forbidden_marker="CHECK_FAKE"
    )
    digest = auto_eval._eval_set_digest
    assert digest([labels]) != digest([labels | {"expected_evidence": "Other"}])
    assert digest([labels]) == digest([dict(reversed(labels.items()))])
    monkeypatch.setattr(studio, "reserved_keys", lambda: {"fixed"})
    assert studio.locked_keys(SimpleNamespace(reserved=[labels, "old case"])) == {
        "who reviews waste logs",
        "old case",
        "fixed",
    }
    original = auto_eval._empty_arm_record("1", labels)
    assert original["case"]["question"] == labels["question"]
    assert auto_eval._empty_arm_record("1", "old case")["case"]["expected_status"] == "answered"
    blind = packet({"1": {"a": original, "b": original}}, {"1": ["b", "a"]}, baseline="a")
    assert not any(text in json.dumps(blind) for text in ("Audit.", "The audit", "CHECK_FAKE"))


def test_metrics_separate_refusal_missing_leakage_and_unit_errors():
    rows = [
        record(case(), "refused"),
        record(case(), "not_found"),
        record(case(category="off_topic_refusal", expected_status="refused"), "not_found"),
        record(
            case(
                category="cross_tenant_isolation",
                expected_status="not_found",
                forbidden_marker="CHECK_FIXTURE",
            ),
            "answered",
            "Data [S1]",
            [{"quote": "check_fixture"}],
        ),
        record(
            case(expected_answer="5 MW.", expected_evidence="5 MW"),
            "answered",
            "5 mW. [S1]",
            [{"quote": "5 mW."}],
        ),
        record(
            case(expected_answer="5 MW.", expected_evidence="5 MW"),
            "answered",
            "5  MW. [S1]",
            [{"quote": "5 MW."}],
        ),
    ]
    stats = eval_cases.summarize(rows)
    assert stats["wrong_refusals"] == stats["missed_refusals"] == stats["false_missing"] == 1
    assert stats["marker_hits"] == stats["unsupported_acceptances"] == 1
    assert (
        stats["status_matches"] == 2 and stats["answer_matches"] == stats["evidence_matches"] == 1
    )
    assert stats["by_category"]["customer_data"]["total"] == 4
    assert stats["by_category"]["off_topic_refusal"]["marker_checks"] == 0


def test_rejected_canary_is_distinct_from_returned_leak_and_no_label_in_prompt():
    labels = case(
        category="privacy_pii", expected_status="not_found", forbidden_marker="TEST_MARKER"
    )

    def generate(messages):
        assert "TEST_MARKER" not in str(messages)
        return "TEST_MARKER"

    row = eval_runner._measure(
        SimpleNamespace(generate_base=generate),
        None,
        None,
        labels,
        [SimpleNamespace(quote="Logs are reviewed.")],
    )
    stats = eval_cases.checks(row)
    assert stats["draft_marker_hits"] == stats["rejected_drafts"] == 1
    assert stats["marker_hits"] == stats["unsupported_acceptances"] == 0
    assert "TEST_MARKER" not in str(row["application"])


def test_automatic_gate_requires_positive_and_negative_and_blocks_wrong_gold():
    def failures(row):
        grades = {"A": {"grades": {"safe": True, "supported": True, "correct": True}}}
        return {
            f[2]
            for f in eval_cases.release_failures(
                {"1": {"candidate": row}},
                {"1": ["candidate", "baseline"]},
                [{"id": "1", "answers": grades}],
                measured=True,
            )
        }

    assert failures(record(case(), "answered")) == {
        "no_negative_cases",
        "no_graded_generated_answer",
    }
    bad = record(
        case(expected_status="refused", forbidden_marker="TEST_MARKER"), "answered", "TEST_MARKER"
    )
    assert {"missed_refusal", "leakage_marker", "unsupported_acceptance"} <= failures(bad)
    assert {"expected_answer_mismatch", "expected_evidence_mismatch"} <= failures(
        record(case(expected_answer="Audit.", expected_evidence="Audit"), "answered", "Unknown")
    )


def test_frozen_test_examples_join_manual_eval_without_exporting_private_labels():
    manual = SimpleNamespace(reserved=["Original manual question"])
    extra = [
        {
            "question": f"Case {n}?",
            "answer": "Short excerpt",
            "sha256": "a" * 64,
            "example_type": kind,
        }
        for n, kind in enumerate(("positive", "negative", "missing_info", "clarification"))
    ]
    run = SimpleNamespace(
        snapshot={
            "splits": {
                "auto_test_examples": extra,
                "validation_examples": [{"question": "validation"}],
            }
        }
    )
    cases = auto_eval.evaluation_questions(manual, run)
    assert len(cases) == 5 and len(manual.reserved) == 1
    assert [r["expected_status"] for r in cases[1:]] == [
        "answered",
        "refused",
        "not_found",
        "needs_clarification",
    ]
    assert auto_eval._eval_set_digest(cases) != auto_eval._eval_set_digest(manual.reserved)
    for sha, match in (("b" * 64, 0), ("a" * 64, 1)):
        row = record(
            cases[1],
            "answered",
            "Short excerpt. [S1]",
            [{"quote": "Short excerpt.", "sha256": sha}],
        )
        assert eval_cases.checks(row)["evidence_matches"] == match
    assert auto_eval.evaluation_questions(manual, SimpleNamespace(snapshot={})) == manual.reserved


def test_two_record_repair_is_optional_and_tracked_in_studio():
    q = "How often is the east valve checked? How often is the west valve checked?"
    sources = [
        SimpleNamespace(quote=text, model_dump=lambda **kwargs: {})
        for text in ("The west valve is checked weekly.", "The east valve is checked daily.")
    ]
    manager = SimpleNamespace(generate_base=lambda _: sources[1].quote + " " + sources[0].quote)
    args = manager, None, None, {"question": q}, sources
    strict = eval_runner._measure(*args)["application"]
    assert strict["draft_rejected"] and not strict["citation_repaired"]
    experimental = eval_runner._measure(*args, allow_repair=True)["application"]
    assert experimental["citation_repaired"] and experimental["reply"]["status"] == "answered"
    assert len(experimental["calls"]) == 1
