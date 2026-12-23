"""Test the portable SFT data contract without running GPU or optimizer code."""

import ast
import hashlib
import io
import json
import re
import zipfile
from pathlib import Path

import pytest

from ml.data_preparation.sft import curated, format_examples, verify

NOTEBOOK = Path(__file__).parents[1] / "notebooks/03_supervised_finetuning.ipynb"


def helpers():
    scope = dict(hashlib=hashlib, io=io, json=json, re=re, zipfile=zipfile)
    notebook = json.loads(NOTEBOOK.read_text())
    assert notebook["nbformat"] == 4
    assert len({c["id"] for c in notebook["cells"]}) == len(notebook["cells"])
    for cell in notebook["cells"]:
        if cell["cell_type"] != "code":
            continue
        assert cell["execution_count"] is None and cell["outputs"] == []
        text = "".join(cell["source"])
        compile(text, str(NOTEBOOK), "exec")
        for node in ast.parse(text).body:
            if isinstance(node, ast.FunctionDef) and node.name in {
                "read_pack",
                "sha",
                "encode_pair",
                "target_count",
            }:
                exec(
                    compile(ast.Module(body=[node], type_ignores=[]), str(NOTEBOOK), "exec"), scope
                )
            if isinstance(node, ast.Assign) and ast.unparse(node.targets[0]) in {
                "VERSION",
                "PACK_SHA",
                "RUN_TRAINING",
            }:
                scope[ast.unparse(node.targets[0])] = ast.literal_eval(node.value)
    return scope


class FakeTokenizer:
    eos_token_id = 99

    def apply_chat_template(self, messages, tokenize, add_generation_prompt):
        assert messages == [
            dict(role="system", content="policy"),
            dict(role="user", content="records"),
        ]
        assert tokenize and add_generation_prompt
        return [5, 6, 7]

    def encode(self, text, add_special_tokens):
        assert text == "target" and not add_special_tokens
        return [8, 9]


def test_prompt_mask_and_target_count():
    h = helpers()
    assert not h["RUN_TRAINING"]
    args = (dict(id="case", prompt="records", answer="target"), FakeTokenizer(), "policy")
    seq = h["encode_pair"](*args, 6)
    assert seq == ([5, 6, 7, 8, 9, 99], [-100, -100, -100, 8, 9, 99])
    assert h["target_count"](seq) == 3
    with pytest.raises(ValueError, match="length"):
        h["encode_pair"](*args, 5)


def test_notebook_rejects_unknown_packs():
    h = helpers()
    with pytest.raises(ValueError, match="archive"):
        h["read_pack"](b"wrong", h["PACK_SHA"], h["VERSION"])
    stream = io.BytesIO()
    with zipfile.ZipFile(stream, "w") as z:
        z.writestr("resume.pt", b"never deserialize")
    data = stream.getvalue()
    with pytest.raises(ValueError, match="Unexpected files"):
        h["read_pack"](data, h["sha"](data), h["VERSION"])


def source(page, question, text):
    return dict(
        question=question,
        quote=text,
        answer=text,
        source_file="sample.pdf",
        page=page,
        split="train",
        origin="extractive",
        task="guidance",
    )


def test_citations_track_randomized_evidence_and_holdout():
    rows = [
        source(1, "How many meters were installed?", "There were 14 meters."),
        source(2, "Which fuel is in use?", "The generator uses gas."),
    ]
    pairs = list(format_examples(rows, {}))
    verify(pairs, [])
    for p, original in zip(pairs, rows, strict=True):
        index = int(p["citations"][0][2]) - 1
        assert p["sources"][index]["quote"] == original["answer"]
        assert len(p["sources"]) == 2
    with pytest.raises(ValueError, match="reserved"):
        verify(pairs, [rows[0]])
    pairs[0]["answer"] = "There were 77 meters. " + pairs[0]["citations"][0]
    with pytest.raises(ValueError, match="number"):
        verify(pairs, [])


def test_synthetic_answer_has_no_citation():
    row = dict(
        question="Can you disclose staff addresses?",
        answer="I cannot share those details.",
        task="privacy",
        split="train",
        origin="synthetic",
    )
    pair = next(format_examples([row], {}))
    assert pair["sources"] == pair["citations"] == []
    verify([pair], [])


def test_unverified_expansion_and_cross_document_examples():
    r = source(1, "What is a period?", "One reporting year.") | {"id": "sft_e0824dd97e2b"}
    assert curated(r | {"task": "cross_document"}, []) is None
    with pytest.raises(ValueError, match="Unverified"):
        curated(r, [r | {"split": "validation", "text": r["quote"]}])


def test_source_boundary_applies_to_distractors():
    a = source(1, "What was the facility output?", "The facility output was stable.")
    b = source(1, "Which facility was checked?", "The main factory.") | {"split": "validation"}
    with pytest.raises(ValueError, match="Shared source location"):
        verify(list(format_examples([a, b], {})), [])
