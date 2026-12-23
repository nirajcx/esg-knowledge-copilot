"""Verify checksum, path pinning and eligibility guards on the shared BGE vector index."""

import hashlib
import json
from array import array
from uuid import uuid4

import pytest

from backend.app.services import retrieval


def test_shared_vectors_reject_tampered_manifest_and_traversal(tmp_path, monkeypatch):
    pytest.importorskip("torch")
    cpt = "testcpt"
    index_dir = tmp_path / "data/training" / cpt
    index_dir.mkdir(parents=True)
    vec_file = index_dir / "shared_bge_small_v15.f32"
    payload = array("f", [1.0, 0.0, 0.0, 1.0]).tobytes()
    vec_file.write_bytes(payload)
    manifest = {
        "cpt_sha256": retrieval.CPT_SHA,
        "bge_revision": retrieval.BGE_REVISION,
        "bge_model_sha256": retrieval.BGE_FILES["model.safetensors"],
        "count": 2,
        "dim": 2,
        "vectors_file": "shared_bge_small_v15.f32",
        "vectors_sha256": hashlib.sha256(payload).hexdigest(),
        "ids": [str(uuid4()), str(uuid4())],
    }
    monkeypatch.setattr(retrieval, "ROOT", tmp_path)
    monkeypatch.setattr(retrieval, "CPT", cpt)

    # Missing manifest falls back cleanly to None
    retrieval.shared_vectors.cache_clear()
    assert retrieval.shared_vectors() is None

    # Path traversal rejected
    manifest_path = index_dir / "shared_bge_small_v15.json"
    bad = {**manifest, "vectors_file": "../escape.f32"}
    manifest_path.write_text(json.dumps(bad))
    retrieval.shared_vectors.cache_clear()
    with pytest.raises(ValueError, match="pinned"):
        retrieval.shared_vectors()

    # Tampered vectors SHA-256 rejected
    bad_hash = {**manifest, "vectors_sha256": "0" * 64}
    manifest_path.write_text(json.dumps(bad_hash))
    retrieval.shared_vectors.cache_clear()
    with pytest.raises(ValueError):
        retrieval.shared_vectors()

    # Valid manifest loads and filters strictly to permitted items
    manifest_path.write_text(json.dumps(manifest))
    retrieval.shared_vectors.cache_clear()
    allowed_id = retrieval.UUID(manifest["ids"][1])
    monkeypatch.setattr(retrieval, "encode", lambda texts, query=False: [[0.0, 1.0]])
    hits = retrieval.semantic_shared("query", {allowed_id: object()}, max_distance=0.35)
    assert hits == [allowed_id]
    # Excluded passage cannot leak even with distance 0.0
    assert retrieval.semantic_shared("query", {uuid4(): object()}, max_distance=0.35) == []
    retrieval.shared_vectors.cache_clear()
