"""Frozen BGE encoder. Only the explicit module entry point downloads public weights."""

import os
import subprocess
from functools import lru_cache
from pathlib import Path
from tempfile import NamedTemporaryFile
from threading import Lock

from .assets import ROOT, verify

DIRECTORY = ROOT / ".cache/bge-small"
REVISION = "5c38ec7c405ec4b44b94cc5a9bb96e735b38267a"
FILES = {
    "config.json": "094f8e891b932f2000c92cfc663bac4c62069f5d8af5b5278c4306aef3084750",
    "tokenizer.json": "d241a60d5e8f04cc1b2b3e9ef7a4921b27bf526d9f6050ab90f9267a1f9e5c66",
    "tokenizer_config.json": "9261e7d79b44c8195c1cada2b453e55b00aeb81e907a6664974b4d7776172ab3",
    "special_tokens_map.json": "b6d346be366a7d1d48332dbc9fdf3bf8960b5d879522b7799ddba59e76237ee3",
    "vocab.txt": "07eced375cec144d27c900241f3e339478dec958f92fddbc551f295c992038a3",
    "model.safetensors": "3c9f31665447c8911517620762200d2245a2518d6e7208acc78cd9db317e21ad",
}
LOCK = Lock()


def prepare(download=False):
    for name, digest in FILES.items():
        path = DIRECTORY / name
        if download and not path.exists():
            DIRECTORY.mkdir(exist_ok=True, parents=True)

            with NamedTemporaryFile(dir=DIRECTORY, delete_on_close=False) as temp:
                subprocess.run(
                    [
                        "curl",
                        "-fsSL",
                        "--proto",
                        "=https",
                        "--retry",
                        "3",
                        f"https://huggingface.co/BAAI/bge-small-en-v1.5/resolve/{REVISION}/{name}",
                    ],
                    check=True,
                    stdout=temp,
                )
                temp.close()

                verify(Path(temp.name), digest)
                path.hardlink_to(temp.name)
        verify(path, digest)


@lru_cache(maxsize=1)
def _encoder():
    prepare()
    os.environ["HF_HUB_OFFLINE"] = "1"
    from transformers import AutoModel, AutoTokenizer

    tokenizer = AutoTokenizer.from_pretrained(DIRECTORY, local_files_only=True)
    model = AutoModel.from_pretrained(DIRECTORY, local_files_only=True, use_safetensors=True).eval()
    model.requires_grad_(False)
    return tokenizer, model


def encode(texts: list[str], *, query=False) -> list[list[float]]:
    """Normalize the first-token representation for cosine distance. No text is cached."""
    import torch

    if query:
        texts = ["Represent this sentence for searching relevant passages: " + t for t in texts]
    vectors = []
    with LOCK, torch.inference_mode():
        tokenizer, model = _encoder()
        for start in range(0, len(texts), 16):
            inputs = tokenizer(
                texts[start : start + 16],
                padding=True,
                truncation=True,
                max_length=512,
                return_tensors="pt",
            )
            cls = model(**inputs).last_hidden_state[:, 0]
            vectors.extend(torch.nn.functional.normalize(cls, dim=1).tolist())
    return vectors


if __name__ == "__main__":
    prepare(download=True)
    print("Verified BGE-small-en-v1.5")
