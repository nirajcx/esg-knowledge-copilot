"""Build the checksum-verified offline BGE vector index for the shared training partition."""

import hashlib
import json
from array import array
from pathlib import Path

from backend.app.services.retrieval import shared_library
from ml.data_preparation.sft import CPT, CPT_SHA
from ml.inference.assets import ROOT
from ml.inference.embeddings import FILES, REVISION, encode

INDEX_DIR = ROOT / "data/training" / CPT
VECTORS_FILE = INDEX_DIR / "shared_bge_small_v15.f32"
MANIFEST_FILE = INDEX_DIR / "shared_bge_small_v15.json"


def build() -> dict:
    library = shared_library()
    items = sorted(library.items(), key=lambda pair: str(pair[0]))
    ids = [str(key) for key, _ in items]
    texts = [citation.quote for _, citation in items]
    print(f"Encoding {len(texts)} shared training passages with offline BGE-small-en-v1.5...")
    vectors = encode(texts, query=False)
    dim = len(vectors[0])
    if any(len(v) != dim for v in vectors):
        raise ValueError("Inconsistent embedding dimensions")
    raw = array("f")
    for vec in vectors:
        raw.extend(vec)
    payload = raw.tobytes()
    VECTORS_FILE.write_bytes(payload)
    manifest = {
        "cpt_sha256": CPT_SHA,
        "bge_revision": REVISION,
        "bge_model_sha256": FILES["model.safetensors"],
        "count": len(ids),
        "dim": dim,
        "vectors_file": VECTORS_FILE.name,
        "vectors_sha256": hashlib.sha256(payload).hexdigest(),
        "ids": ids,
    }
    Path(MANIFEST_FILE).write_text(json.dumps(manifest), encoding="utf-8")
    print(
        f"Built {VECTORS_FILE.name} ({len(payload)} bytes, {len(ids)}x{dim}) "
        f"sha256={manifest['vectors_sha256']}"
    )
    return manifest


if __name__ == "__main__":
    build()
