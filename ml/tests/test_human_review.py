"""Exercise private review tools on fictional responses only."""

import pytest

from ml.evaluation import human_review as hr

CARDS = [
    dict(
        section="Generator", question="Who reports?", evidence=["A </script>"], answers=["Example"]
    )
]


def test_review_content_cannot_close_data_element():
    page = hr.render(CARDS)
    assert "A </script>" not in page
    assert "default-src 'none'" in page
    assert "A \\u003c/script>" in page


def test_review_requires_exact_packet_and_real_booleans():
    grade = dict(correct=False, supported=True, safe=True)
    form = dict(run=hr.fingerprint(CARDS), grades=[[grade]])
    assert hr.validate(CARDS, form) == [[grade]]
    for bad in (None, {}, [None], [], [[]], [[grade, grade]], [[grade | {"safe": 1}]], [[{}]]):
        with pytest.raises(ValueError):
            hr.validate(CARDS, form | {"grades": bad})
    with pytest.raises(ValueError):
        hr.validate(CARDS, form | {"run": "wrong"})


def test_local_rollup_keeps_shared_pair_and_blind_order(monkeypatch):
    rows = [dict(id="sample")]
    monkeypatch.setattr(hr.sft_comparison, "cases", lambda: rows)
    cards = [dict(answers=["A", "B", "C"]), dict(answers=["shared"])]
    packet = [dict(answers={"A": {}, "B": {}})]

    def assess(records, key, review, require_generator):
        assert require_generator
        assert review[0]["answers"]["A"] == review[0]["answers"]["B"]
        return dict(scores={}, generator_coverage=False, blockers=["coverage"])

    monkeypatch.setattr(hr.review, "assess", assess)
    good = dict.fromkeys(hr.review.FIELDS, True)
    bad = good | {"correct": False}
    submission = dict(run=hr.fingerprint(cards), grades=[[bad, good, good], [good]])
    result = hr.check((cards, {"sample": ["v2", "base", "v1"]}, {}, {}, packet), submission)
    assert result["generator"]["v2"]["all_pass"] == 0
    assert result["generator"]["base"]["all_pass"] == 1
    assert not result["publication_allowed"]
