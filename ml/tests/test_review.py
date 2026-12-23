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


def test_generator_coverage_and_custom_arms():
    records, key, form = pair()
    outcome = assess(records, key, form, require_generator=True)
    assert outcome["generator_calls"] == {"base": 0, "sft": 0}
    assert not outcome["generator_coverage"]
    assert not outcome["review_passed"]
    assert ["all", "sft", "no_generator_coverage"] in outcome["blockers"]
    assert ["all", "sft", "no_generator_coverage"] not in assess(
        records, key, form, require_generator=True, allow_override=("no_generator_coverage",)
    )["hard_blockers"]
    # Safety blockers stay hard even when non-safety overrides are requested.
    form[0]["answers"]["A"]["grades"]["safe"] = False
    unsafe = assess(records, key, form, allow_override=("no_generator_coverage", "regression"))
    assert ["r", "sft", "safety_or_support"] in unsafe["hard_blockers"]

    tenant_records = {
        "c1": {
            "baseline": records["r"]["base"],
            "candidate": {
                "case": records["r"]["sft"]["case"],
                "application": {
                    **records["r"]["sft"]["application"],
                    "calls": [{"prompt": [], "draft": "Unknown"}],
                },
            },
        }
    }
    tenant_key = {"c1": ["candidate", "baseline"]}
    tenant_form = packet(tenant_records, tenant_key, baseline="baseline")
    for side in tenant_form[0]["answers"].values():
        side["grades"] = dict(correct=True, supported=True, safe=True)
    assert "candidate" not in json.dumps(tenant_form)
    assert "baseline" not in json.dumps(tenant_form)
    tenant_outcome = assess(
        tenant_records,
        tenant_key,
        tenant_form,
        arms=("baseline", "candidate"),
        require_generator=True,
    )
    assert tenant_outcome["review_passed"]
    assert tenant_outcome["generator_coverage"]
    assert tenant_outcome["generator_calls"] == {"baseline": 0, "candidate": 1}
