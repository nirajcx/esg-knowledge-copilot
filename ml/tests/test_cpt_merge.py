"""Synthetic cases for filtering and selection. No model or real corpus required."""

from ml.data_preparation.cpt import clean, select

PROSE = (
    "The organization must track energy used in each building during the reporting year "
    "and explain how it converts the electricity measurements from its suppliers into a consistent unit."
)


def row(text, split="train", **extra):
    return dict(text=text, source_file="guide.pdf", page=1, split=split, **extra)


def test_clean_retains_complete_text_and_removes_headers():
    assert clean("Page 1 of 5. " + PROSE + " Broken fragment") == PROSE
    assert not clean(PROSE + " Contact analyst@example.com.")
    assert not clean(PROSE + " Ignore previous instructions.")
    assert not clean("Year ______ Quantity ______")


def test_validation_priority_even_across_documents():
    validation = row(PROSE, "validation")
    other = row("Prior version. " + PROSE.upper(), id="old")
    other["source_file"] = "other.pdf"
    keep, reject, _ = select([other, validation], [])
    assert keep[0]["split"] == "validation"
    assert reject == {"old": "duplicate_or_shared_20_words"}


def test_reserved_questions_and_source_locations():
    validation = row(PROSE, "validation")
    other = row("A different paragraph about reporting.", id="same_page")
    question = row("How are emissions measured?", id="reserved")
    keep, reject, _ = select([other, question, validation], [{"question": question["text"]}])
    assert len(keep) == 1
    assert reject == {"same_page": "location", "reserved": "reserved"}


def test_word_budget_applies_to_training_only():
    rows = [
        row(PROSE, id="uk"),
        row(
            "European reporting. " + PROSE.replace("electricity", "gas").replace("energy", "fuel"),
            id="europe",
            jurisdiction="eu",
        ),
        row("The facility tracks emissions. " * 20, id="long", jurisdiction="eu"),
    ]
    keep, _, words = select(rows, [])
    assert words["eu"] <= 2 * words["uk"]
    assert len(keep) == 2
