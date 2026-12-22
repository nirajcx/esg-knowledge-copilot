# Local document ingestion

Use Python 3.12 and run from the repository root. Put the extracted starter files directly in `data/raw/`. This folder is for the Northwind demo only. Never mix customers in a single input folder.

```sh
uv sync --locked
uv run --locked python -m scripts.prepare_data
uv run --locked pytest -q
```

## What the importer writes

The command reads the raw files, computes SHA-256 over their original bytes and produces a private manifest under `data/processed/northwind/manifests/`. The printed version is the first 12 characters of the manifest filename. Processed files live under `data/processed/northwind/<group>/<kind>/<storage_key>.json`. Only the local administrator should read the manifests. Do not serve this directory as static files.

A document owns its tenant, original filename, checksum, group and warnings. Its passages carry source coordinates and cleaned text. PDFs and DOCX use one-based pages. DOCX pages follow explicit hard breaks. TXT and Markdown use form feeds as page boundaries. Excel and CSV preserve physical row numbers and structured fields. A multiline CSV record starts at its first physical line. The importer skips hidden and instructional worksheets, and rows containing formulas or Excel errors, with warnings.

The demo keeps the Finance memo separate. The bundle README and starter questions are reserved. Repeating the import reparses inputs but avoids duplicate output files within a tenant, group and document type. Changed file bytes produce a new version. The snapshot identifier tracks inputs, not parser code. After changing parsing rules, use a fresh output directory with `prepare_data(raw, output)` to rebuild. Older versions remain on disk.

## Review examples

CSV or JSONL examples require question, answer, source_file, quote and either page or row. Include sheet for Excel. The source file must be in the same import. For example, given a synthetic `policy.txt` containing `Review monthly.`, a valid candidate is

```json
{"question":"How often should we review?","answer":"Monthly.","source_file":"policy.txt","page":1,"quote":"Review monthly."}
```

The importer checks the exact quote in a cleaned passage at the cited location under matching tenant and access group. It removes repeated and held-out questions using normalized text. Accepted candidates remain pending review. Quote presence alone cannot establish that an answer follows from the evidence.

## Boundaries

This is a local file pipeline. A production API still needs authenticated identity, authorization on every read, isolated file processing, malware scanning and deletion handling. Pattern-based masking can miss personal data and instructions. Inspect the warnings and cleaned content before training. Scans require OCR. Search indexing, model training and answer generation are separate stages.
