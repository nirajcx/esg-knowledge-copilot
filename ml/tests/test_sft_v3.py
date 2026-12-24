"""Exercise SFT v3 helpers and notebook generation with synthetic fixtures only."""

import ast
import json

import pytest

from backend.app.services.evidence import verify_grounded_draft
from ml.data_preparation.sft import verify
from ml.data_preparation.sft_v3 import (
    _check_zero_leakage,
    _distractor_safe,
    _pick_cross_pairs,
    all_reserved,
    notebook,
    prose_inline,
    select,
)
from ml.tests import test_sft

DOCS = [
    dict(file="a", location="page 1", quote="Report the period. Include all reporting units."),
    dict(file="b", location="page 4", quote="Do not include estimated totals."),
]


def test_prose_inline_uses_single_space_tags_and_no_newlines():
    row = prose_inline("train", "cross_document", "Which totals and units?", DOCS, [1, 0])
    assert "\n" not in row["answer"]
    assert row["citations"] == ["[S2]", "[S1]", "[S1]"]
    assert row["answer"] == (
        "Do not include estimated totals. [S2] "
        "Report the period. [S1] "
        "Include all reporting units. [S1]"
    )
    assert verify_grounded_draft(row["answer"], [d["quote"] for d in DOCS]).accepted
    verify([row], [])
    with pytest.raises(ValueError, match="two different"):
        prose_inline("train", "cross_document", "What?", [DOCS[0]] * 2, [0, 1])


def test_near_match_inline_target_is_not_found():
    row = prose_inline("train", "near_match", "What month does the period start?", DOCS, [])
    assert row["answer"] == "NOT_FOUND"
    assert row["citations"] == []
    verify([row], [], allow_near_match=True)


def test_distractor_safe_checks_content_word_overlap():
    q = "Which exchange rate is prescribed for the water intensity denominator?"
    assert _distractor_safe(q, "Statutory auditors must attend committee meetings.")
    assert not _distractor_safe(q, "Water withdrawals are metered quarterly.")
    assert not _distractor_safe("What is that?", "Unrelated sentence here.")


def test_pick_cross_pairs_only_expands_unique_cross_file_train_pairs():
    guidance = [
        dict(sources=[dict(file="a", quote="q1")], citations=["[S1]"]),
        dict(sources=[dict(file="a", quote="q2")], citations=["[S1]"]),
        dict(sources=[dict(file="b", quote="q3")], citations=["[S1]"]),
        dict(sources=[dict(file="c", quote="q4")], citations=["[S1]"]),
    ]
    existing = [(0, 2)]
    assert _pick_cross_pairs(guidance, existing, "validation") == existing
    expanded = _pick_cross_pairs(guidance, existing, "train")
    assert existing[0] in expanded
    assert len(expanded) == len({tuple(sorted(p)) for p in expanded})
    for a, b in expanded:
        assert guidance[a]["sources"][0]["file"] != guidance[b]["sources"][0]["file"]


def test_zero_leakage_blocks_holdout_and_cross_split_near_duplicates():
    train_row = prose_inline(
        "train",
        "guidance",
        "Which reporting units should be included?",
        [DOCS[0]],
        [0],
    )
    val_row = prose_inline(
        "validation",
        "guidance",
        "Which reporting unit should be included?",
        [DOCS[1]],
        [0],
    )
    with pytest.raises(ValueError, match="Reserved holdout"):
        _check_zero_leakage([train_row], [{"question": "Which reporting unit should be included?"}])
    with pytest.raises(ValueError, match="Train/val near-duplicate"):
        _check_zero_leakage([train_row, val_row], [])
    _check_zero_leakage([train_row], [{"question": "What methodology applies to aviation fuel?"}])


def test_selection_enforces_both_grounded_and_answer_verifiers():
    class Tokenizer:
        def apply_chat_template(self, *args, **kwargs):
            return [0]

        def encode(self, text, **kwargs):
            return list(text)

    good = prose_inline("train", "guidance", "What should we report for units?", [DOCS[0]], [0])
    ungrounded = good | {"id": "bad1", "answer": "Report other totals. [S1]"}
    missing_detail = prose_inline(
        "train",
        "guidance",
        "Which year must we report?",
        [DOCS[1]],
        [0],
        variant="mdet",
    )
    long_row = prose_inline(
        "train",
        "guidance",
        "What units should we report?",
        [DOCS[0] | {"quote": "Report all units. " * 12}],
        [0],
        variant="lng",
    )
    kept, audit = select([good, ungrounded, missing_detail, long_row], Tokenizer())
    assert kept == [good]
    assert any(k.startswith("grounded:") for k in audit["excluded"])
    assert audit["excluded"]["answer:missing_requested_detail"] == 1
    assert audit["excluded"]["guidance_length"] == 1


def test_all_reserved_rejects_modified_eval_file(tmp_path):
    (tmp_path / "evaluation").mkdir()
    (tmp_path / "evaluation/heldout.jsonl").write_text('{"question": "changed"}\n')
    with pytest.raises(ValueError, match="Reserved evaluation file changed"):
        all_reserved(tmp_path, tmp_path)


def test_v3_notebook_schedule_pins_and_safety(tmp_path, monkeypatch):
    path = tmp_path / "03_sft_v3.ipynb"
    path.write_bytes(notebook("v3test", "testsha", 321))
    monkeypatch.setattr(test_sft, "NOTEBOOK", path)
    h = test_sft.helpers()
    assert (h["VERSION"], h["PACK_SHA"], h["RUN_TRAINING"]) == ("v3test", "testsha", False)
    nb = json.loads(path.read_text())
    assert nb["nbformat"] == 4
    code = []
    for cell in nb["cells"]:
        if cell["cell_type"] == "code":
            assert cell["outputs"] == [] and cell["execution_count"] is None
            src = "".join(cell["source"])
            ast.parse(src)
            code.append(src)
    text = "\n".join(code)
    assert "03-sft-v3" in text and '"esg-sft-v3-"' in text
    assert "BATCH = 1" in text and "ACCUM = 4" in text and "LR = 5e-5" in text
    assert "epochs=3" in text and "random.Random(SEED + _ep)" in text
    assert 'else row["task"]' in text
    assert "RUN_TRAINING = True" not in text and "train_seqs" not in text
    all_text = "".join("".join(c["source"]) for c in nb["cells"])
    assert "2,077" not in all_text and "~241 optimizer updates" in all_text
