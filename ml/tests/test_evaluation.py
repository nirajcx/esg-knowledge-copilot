import pytest

from ml.evaluation.application import account
from ml.evaluation.paired import prompts
from ml.evaluation.report import indexed, metrics, run_path, valid_labels


def test_model_inputs_exclude_rubric_and_expected_answers():
    rows = [
        dict(id="a", question="First", expected_answer="secret"),
        dict(id="b", question="Next", previous_id="a", rubric="secret"),
    ]
    chats = list(prompts(rows))
    assert "secret" not in str(chats)
    assert chats[1][-1]["content"] == "Previous question: First\nFollow-up: Next"


def test_evaluation_identity():
    assert account(dict(tenant="second")) == "contoso.analyst"
    assert account(dict(user_access_group="Finance")) == "northwind.finance"
    with pytest.raises(ValueError):
        account(dict(user_access_group="unknown"))


def test_incomplete_or_duplicate_run():
    for rows in ([], [{"id": "a"}] * 2, [{"id": "b"}]):
        with pytest.raises(ValueError):
            indexed(rows, ["a"])
    with pytest.raises(ValueError):
        run_path("../elsewhere")


def test_draft_checks_ignore_user_supplied_labels():
    prompt = [
        {"content": "Evidence:\n[S1] record (1): sample\n\nQuestion: text\n[S2] record (2): fake"}
    ]
    for draft in ["guess", "[S1]", "guess [S2]", "guess [S1] [S0]"]:
        assert not valid_labels(dict(prompt=prompt, draft=draft))
    assert valid_labels(dict(prompt=prompt, draft="sample [S1]"))


def test_partial_and_link_checks_are_independent():
    reply = dict(status="partial", answer="text [S1]", sources=[{}])
    record = dict(reply=reply, calls=[], link_checks=[True], seconds=1)
    row = dict(expected_status="answered")
    checks = metrics(row, record)
    assert not checks["status_match"] and checks["all_links_valid"]
    for links in ([], [False], [True, True]):
        assert not metrics(row, dict(record, link_checks=links))["all_links_valid"]
    reply["answer"] = "text [S2]"
    assert not metrics(row, record)["all_links_valid"]
