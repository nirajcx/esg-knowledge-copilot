"""Pinned inference files. Only the explicit fetch command uses the network."""

import hashlib
import subprocess
from pathlib import Path

from ml.data_preparation.sft import MODEL, REVISION

ROOT = Path(__file__).resolve().parents[2]
BASE = ROOT / ".cache/qwen"
SFT = ROOT / "data/artifacts/sft/esg-sft-20261222-200057"
MODEL_FILES = {
    "model.safetensors": "dd924a11b4c220f385b51ffa522daea7c9f3d850e31b162bb5661df483c6d3ee",
    "config.json": "98d2ff8cc47488d08a2b0b3acf4eb99ef210779b42bd48605f6b8e36acdbf670",
    "generation_config.json": "e558847a8b4402616f1273797b015104dc266fe4b520056fca88823ba8f8ebe6",
    "tokenizer.json": "c0382117ea329cdf097041132f6d735924b697924d6f6fc3945713e96ce87539",
    "tokenizer_config.json": "5b5d4f65d0acd3b2d56a35b56d374a36cbc1c8fa5cf3b3febbbfabf22f359583",
    "merges.txt": "599bab54075088774b1733fde865d5bd747cbcc7a547c5bc12610e874e26f5e3",
    "vocab.json": "ca10d7e9fb3ed18575dd1e277a2579c16d108e32f27439684afa0e10b1440910",
    "LICENSE": "832dd9e00a68dd83b3c3fb9f5588dad7dcf337a0db50f7d9483f310cd292e92e",
}
ADAPTER_FILES = {
    "adapter_config.json": "a8193c803949d7f80764bdc9dd4e42b1d5fc2e5f0d33994b92ed10495ad2467d",
    "adapter_model.safetensors": "a5582a9702d732126ce4b7735a21214ded88dbf94ec0e7316763d146436a2410",
}


def file_digest(path: Path) -> str:
    if not path.is_file() or path.is_symlink():
        raise ValueError(f"Missing or invalid local file {path}")
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def verify(path: Path, expected: str) -> None:
    if file_digest(path) != expected:
        raise ValueError(f"Checksum mismatch for {path.name}")


def prepare(download=False):
    for name, expected in ADAPTER_FILES.items():
        verify(SFT / name, expected)
    for name, expected in MODEL_FILES.items():
        path = BASE / name
        if download and not path.exists():
            BASE.mkdir(mode=0o700, parents=True, exist_ok=True)
            partial = BASE / (name + ".part")
            if partial.is_symlink() or path.is_symlink():
                raise ValueError("Unexpected symlink in the model cache")
            if partial.exists() and file_digest(partial) == expected:
                partial.replace(path)
                continue
            subprocess.run(
                [
                    "curl",
                    "--fail",
                    "--location",
                    "--proto",
                    "=https",
                    "--retry",
                    "3",
                    "--continue-at",
                    "-",
                    "--output",
                    str(partial),
                    f"https://huggingface.co/{MODEL}/resolve/{REVISION}/{name}",
                ],
                check=True,
            )
            verify(partial, expected)
            partial.replace(path)
        else:
            verify(path, expected)


if __name__ == "__main__":
    prepare(download=True)
    print("Base model and SFT adapter verified.")
