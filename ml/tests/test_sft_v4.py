"""Offline notebook checks. Never execute training cells."""

import ast
import hashlib
import json

import pytest

from ml.data_preparation import sft_v3, sft_v4


@pytest.fixture
def source(tmp_path, monkeypatch):
    pack = b"synthetic pack"
    digest = hashlib.sha256(pack).hexdigest()
    monkeypatch.setattr(sft_v4, "V3_SHA", digest)
    (tmp_path / "esg_sft.zip").write_bytes(pack)
    path = tmp_path / "03_sft_v3.ipynb"
    path.write_bytes(sft_v3.notebook(sft_v4.V3_VERSION, digest, 321))
    return path


def test_ablation(source):
    raw = sft_v4.build_notebook(source)
    assert raw == sft_v4.build_notebook(source)
    code = []
    for cell in json.loads(raw)["cells"]:
        if cell["cell_type"] == "code":
            assert cell["outputs"] == [] and cell["execution_count"] is None
            text = "".join(cell["source"])
            ast.parse(text)
            code.append(text)
    text = "\n".join(code)
    assert text.count("weighted = loss / len(group)") == 1
    assert "loss * (n / targets)" not in text
    assert "RUN_TRAINING = False" in text and "RUN_TRAINING = True" not in text
    assert "03-sft-v4" in text and "near_match validation NOT_FOUND" in text
    assert sft_v4.V3_SHA in text and sft_v4.V3_VERSION in text
    assert "7.5% of train" in raw.decode()


def test_reject_modified_pack(source):
    source.with_name("esg_sft.zip").write_bytes(b"changed")
    with pytest.raises(ValueError, match="archive digest"):
        sft_v4.build_notebook(source)


@pytest.mark.parametrize("original", [b"BATCH = 1", b"RUN_TRAINING = False", b"PACK_SHA ="])
def test_reject_modified_source(source, original):
    source.write_bytes(source.read_bytes().replace(original, b"changed"))
    with pytest.raises(ValueError, match="notebook code"):
        sft_v4.build_notebook(source)
