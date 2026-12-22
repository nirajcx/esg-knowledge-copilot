"""Allowlisted government files only. Never scan the customer upload directory."""

import hashlib
import json
from datetime import UTC, datetime
from pathlib import Path
from urllib.request import urlopen

from openpyxl import load_workbook
from pypdf import PdfReader

LICENSE = "https://www.nationalarchives.gov.uk/doc/open-government-licence/version/3/"
BASE = "https://assets.publishing.service.gov.uk/media/"
SOURCES = {
    "method.pdf": {
        "name": "2025 GHG conversion factors methodology",
        "publisher": "Department for Energy Security and Net Zero",
        "version": "2025",
        "url": BASE + "6846b0870392ed9b784c0187/2025-GHG-CF-methodology-paper.pdf",
        "sha256": "62774f77c18ba93f6464b8777f44ad74989de43b1f49e087380a38101bd880b1",
        "use": "Domain text and extraction questions",
    },
    "reporting.pdf": {
        "name": "Environmental reporting guidelines",
        "publisher": "UK Government, Defra and BEIS",
        "version": "March 2019",
        "url": BASE
        + "67161e8696def6d27a4c9ab3/environmental-reporting-guidance-secr-march-2019.pdf",
        "sha256": "3ea42e20da70551094edd42a3cbde2188f3c25b38d33be184b6c4643d667c66f",
        "use": "Historical reporting concepts only",
    },
    "factors.xlsx": {
        "name": "GHG conversion factors for company reporting, flat file",
        "publisher": "Department for Energy Security and Net Zero",
        "version": "2025 v1",
        "url": BASE + "6846b6ea57f3515d9611f0dd/ghg-conversion-factors-2025-flat-format.xlsx",
        "sha256": "8bfdb45b81ec4a88e3bdf4584637330f62e6bd09ce1940e654c5d7b7f736de94",
        "use": "Grounded activity and conversion factor questions",
    },
}


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def acquire(root: Path) -> list[dict]:
    root.mkdir(parents=True, exist_ok=True)
    manifest = []
    for name, meta in SOURCES.items():
        path = root / name
        if path.is_symlink():
            raise ValueError("Unexpected symlink in public source cache")
        if not path.exists():
            with urlopen(meta["url"], timeout=90) as response:
                data = response.read(16 * 1024 * 1024)
            if digest(data) != meta["sha256"]:
                raise ValueError(
                    f"Publisher bytes changed for {name}. Check version and reuse terms."
                )
            path.write_bytes(data)
        if digest(path.read_bytes()) != meta["sha256"]:
            raise ValueError(f"Checksum mismatch: {name}")
        if name.endswith(".pdf"):
            size = {"pages": len(PdfReader(path).pages)}
        else:
            book = load_workbook(path, read_only=True)
            size = {"sheet": "Factors by Category", "rows": book["Factors by Category"].max_row}
            book.close()
        manifest.append(
            {
                **meta,
                **size,
                "file": name,
                "format": path.suffix[1:],
                "downloaded_utc": datetime.fromtimestamp(path.stat().st_mtime, UTC).isoformat(),
                "access": "shared_public",
                "training_eligible": "Selected factual text and data only",
                "license": LICENSE,
                "exclusions": "Personal details, logos, third-party content and credits",
            }
        )
    (root / "manifest.json").write_text(json.dumps(manifest, indent=2))
    return manifest
