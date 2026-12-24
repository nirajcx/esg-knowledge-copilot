"""Exercise SFT v2 with synthetic fixtures only."""

import json

import pytest

from backend.app.services.evidence import verify_grounded_draft
from ml.data_preparation.sft import verify
from ml.data_preparation.sft_v2 import notebook, prose, reserved, select, workbook
from ml.tests import test_sft

DOCS = [
    dict(file="a", location="page 1", quote="Report the period. Include all reporting units."),
    dict(file="b", location="page 4", quote="Do not include estimated totals."),
]


def test_sentences_keep_reversed_source_order():
    row = prose("train", "cross_document", "Which totals and units?", DOCS, [1, 0])
    assert row["citations"] == ["[S2]", "[S1]", "[S1]"]
    assert row["answer"].startswith("Do not include estimated totals. [S2]\n")
    assert verify_grounded_draft(row["answer"], [d["quote"] for d in DOCS]).accepted
    verify([row], [])
    with pytest.raises(ValueError, match="two different"):
        prose("train", "cross_document", "What?", [DOCS[0]] * 2, [0, 1])


def test_negative_is_narrowly_allowed_and_checked_for_leakage():
    row = prose("train", "near_match", "What month does the period start?", DOCS, [])
    verify([row], [], allow_near_match=True)
    with pytest.raises(ValueError, match="citation"):
        verify([row], [])
    with pytest.raises(ValueError, match="near-match"):
        verify([row | {"answer": "January"}], [], allow_near_match=True)
    with pytest.raises(ValueError, match="reserved"):
        verify([row], [row], allow_near_match=True)
    other = prose("validation", "guidance", "What should we report?", DOCS, [0])
    with pytest.raises(ValueError, match="location"):
        verify([row, other], [], allow_near_match=True)


def test_pinned_reservations(tmp_path):
    (tmp_path / "evaluation").mkdir()
    (tmp_path / "evaluation/heldout.jsonl").write_text("{}")
    with pytest.raises(ValueError, match="Reserved"):
        reserved(tmp_path, tmp_path)


def test_workbook_units_and_values():
    row = dict(
        task="lookup",
        sources=[dict(quote="A | Scope 1 | tonnes | kg CO2e | 5")],
        citations=["[S1]"],
        answer="5 kg CO2e per tonne. [S1]",
    )
    assert workbook(row) == row
    with pytest.raises(ValueError, match="Workbook"):
        workbook(row | {"answer": "5 kg CO2e per km. [S1]"})


def test_selection_rejects_unverified_and_long_targets():
    class Tokenizer:
        def apply_chat_template(self, *args, **kwargs):
            return [0]

        def encode(self, text, **kwargs):
            return list(text)

    row = prose("train", "guidance", "What units?", DOCS, [0])
    bad = row | {"answer": "Report other totals. [S1]"}
    long = prose(
        "train", "guidance", "What else?", [DOCS[0] | {"quote": "Report all units. " * 12}], [0]
    )
    kept, audit = select([row, bad, long], Tokenizer())
    assert kept == [row]
    assert audit["excluded"]["guidance_length"] == 1


def test_private_notebook_pins_and_preview(tmp_path, monkeypatch):
    path = tmp_path / "v2.ipynb"
    path.write_bytes(notebook("v2test", "testsha"))
    monkeypatch.setattr(test_sft, "NOTEBOOK", path)
    h = test_sft.helpers()
    assert (h["VERSION"], h["PACK_SHA"], h["RUN_TRAINING"]) == ("v2test", "testsha", False)
    text = "".join("".join(c["source"]) for c in json.loads(path.read_text())["cells"])
    assert "esg-sft-v2-" in text and "03-sft-v2" in text
    assert 'else row["task"]' in text and "2,077" not in text
