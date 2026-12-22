"""Check notebook structure and pure data helpers without executing GPU cells."""

import ast
import hashlib
import io
import json
import re
import zipfile
from pathlib import Path

import pytest

NOTEBOOK = Path(__file__).parents[1] / "notebooks" / "02_continued_pretraining.ipynb"


def code_cells():
    notebook = json.loads(NOTEBOOK.read_text())
    assert notebook["nbformat"] == 4
    assert len({c["id"] for c in notebook["cells"]}) == len(notebook["cells"])
    for cell in notebook["cells"]:
        if cell["cell_type"] == "code":
            assert cell["execution_count"] is None and cell["outputs"] == []
            yield "".join(cell["source"])


def helpers():
    scope = dict(hashlib=hashlib, io=io, json=json, re=re, zipfile=zipfile)
    for cell in code_cells():
        for node in ast.parse(cell).body:
            if isinstance(node, ast.FunctionDef) and node.name in {"chunks", "sha", "read_pack"}:
                exec(
                    compile(ast.Module(body=[node], type_ignores=[]), str(NOTEBOOK), "exec"), scope
                )
            if isinstance(node, ast.Assign) and ast.unparse(node.targets[0]) in {
                "PACK_SHA",
                "VERSION",
                "RUN_TRAINING",
            }:
                scope[ast.unparse(node.targets[0])] = ast.literal_eval(node.value)
    return scope


def test_notebook_compiles_with_training_disabled():
    for cell in code_cells():
        compile(cell, str(NOTEBOOK), "exec")
    assert helpers()["RUN_TRAINING"] is False


def test_each_target_occurs_once_across_chunk_boundaries():
    chunks = helpers()["chunks"]
    for n in (2, 511, 512, 513, 1023, 1024, 1800):
        ids = list(range(n))
        parts = list(chunks(ids, 512))
        assert all(2 <= len(p) <= 512 for p in parts)
        assert [t for p in parts for t in p[1:]] == ids[1:]


@pytest.mark.parametrize("issue", ["clean", "page", "text", "digest", "sft", "overlap"])
def test_public_archive_guard(issue):
    h = helpers()
    raw = io.BytesIO()
    members = {}
    for split, page, text in [("train", 1, "Alpha"), ("validation", 2, "Bravo")]:
        row = dict(
            source_file="guide.pdf",
            page=1 if issue == "page" else page,
            text="Alpha"
            if issue == "text"
            else ("shared " * 20 + text if issue == "overlap" else text),
            split=split,
        )
        members[f"domain_{split}.jsonl"] = json.dumps(row).encode()
    if issue == "sft":
        members["sft_train.jsonl"] = b"must stay offline"
    manifest = json.dumps(
        dict(
            stage="cpt",
            access="internal",
            sources={"guide.pdf": {}},
            counts=dict.fromkeys(members, 1),
            sha256={n: h["sha"](data) for n, data in members.items()},
        )
    ).encode()
    with zipfile.ZipFile(raw, "w") as pack:
        for name, data in members.items():
            pack.writestr(name, data)
        pack.writestr("manifest.json", manifest)
    payload = raw.getvalue()
    args = (payload, "changed" if issue == "digest" else h["sha"](payload), h["sha"](manifest)[:16])
    if issue == "clean":
        assert h["read_pack"](*args) == {"train": ["Alpha"], "validation": ["Bravo"]}
    else:
        with pytest.raises(ValueError):
            h["read_pack"](*args)
