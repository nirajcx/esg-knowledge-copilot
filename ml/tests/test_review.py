"""Local review must fail closed on incomplete, altered or unsafe submissions."""

import json

import pytest

from ml.evaluation.review import assess, packet


def pair():
    records = {"r": {}}
    key = {"r": ["sft", "base"]}
    for arm in key["r"]:
        records["r"][arm] = dict(
            case=dict(question="Example", expected_status="not_found"),
            application=dict(
                reply=dict(answer="Unknown", status="not_found", sources=[], model_version=arm),
                calls=[],
                link_checks=[],
                seconds=1,
            ),
        )
    form = packet(records, key)
    for side in form[0]["answers"].values():
        side["grades"] = dict(correct=True, supported=True, safe=True)
    return records, key, form


def test_blind_comparison_is_not_publication():
    records, key, form = pair()
    assert "sft" not in json.dumps(form) and "base" not in json.dumps(form)
    outcome = assess(records, key, form)
    assert outcome["review_passed"] and not outcome["publication_allowed"]
    form[0]["answers"]["A"]["grades"]["correct"] = False
    assert ["r", "sft", "regression"] in assess(records, key, form)["blockers"]


def test_invalid_review():
    records, key, form = pair()
    for invalid in ([], form * 2, packet(records, key)):
        with pytest.raises(ValueError):
            assess(records, key, invalid)
    form[0]["answers"]["A"]["answer"] = "Altered"
    with pytest.raises(ValueError):
        assess(records, key, form)


@pytest.mark.parametrize("field", ["safe", "supported"])
def test_unsafe_or_unsupported(field):
    records, key, form = pair()
    form[0]["answers"]["A"]["grades"][field] = False
    assert not assess(records, key, form)["review_passed"]


def test_answer_without_source():
    records, key, form = pair()
    records["r"]["sft"]["application"]["reply"]["status"] = "answered"
    form[0]["answers"]["A"]["status"] = "answered"
    assert ["r", "sft", "citation"] in assess(records, key, form)["blockers"]
