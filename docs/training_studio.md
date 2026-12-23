# Training Studio

Sign in as an administrator and open [Training Studio](http://127.0.0.1:3000/#studio). Start the API, worker and Next.js as described in the [README](../README.md). Apply migration 0005 with `uv run --locked alembic upgrade head` on an existing installation.

## Prepare and review

1. Choose a dataset. Only ready source versions in that group are selectable. Staff and Finance have independent workspaces. Check the rights, provenance, confidentiality and intended use of every selected source.
2. Lock 1–20 test questions for the dataset before adding examples. Keep your original questions, expected answers and rubrics separately for evaluation. The database stores normalized question text. The API also requires the original private reservation and starter file to agree. Restore these locally before using Studio or its browser test. Test questions never belong in an export.
3. Generate drafts or import CSV or JSONL for one selected version. Generation uses the first substantial sentence of a passage and a question based on its location. Each click adds at most ten drafts from the first 200 passages. Imported files are limited to 1 MiB. The workspace holds up to 100 examples. All entries in an import must pass. For example, given a matching synthetic text file on page one, use

```csv
question,answer,source_file,quote,page
How often is the meter checked?,weekly,meter.txt,The meter is checked weekly.,1
```

For tables replace page with sheet and row. CSV uses the sheet name CSV. The upload filename in source_file must match the selected version. Supplied approvals have no effect.

4. Compare each answer with its quote. Edit generic questions, reject irrelevant pairs and remove unwanted drafts. The answer must be a verbatim part of the quote. Editing resets approval. Checks cover normalized question overlap, duplicates, common private fields, instruction patterns and evidence location. A reviewer must still catch paraphrased test cases, unsupported implications, missing context and undiscovered sensitive content. No unreviewed feedback enters training.

## Queue and run

Choose the conservative preset (one epoch at 0.00002) or standard preset (two epochs at 0.00005). Both plan one optimizer update per example per epoch. The time depends on the assigned device and sequence lengths. The pinned 1.5B Qwen base uses 4-bit NF4 with a fresh rank-8 query/value adapter and assistant-only targets. No shared or previous tenant weights are merged.

Confirm training rights to freeze approved rows and their lineage. Only one handoff may be open per dataset. A changed draft does not change a queued snapshot. Cancel an obsolete run before transferring any data. The immutable history retains the original approved examples locally even after draft removal. Retiring a candidate does not erase artifacts.

Download the notebook and snapshot locally. Treat the JSON as confidential. There is no remote job scheduler. Do not transfer tenant material without explicit authorization covering the destination and data. Check the notebook SHA-256 against Run details **before editing**. Use only a private interactive free T4 or L4 Colab or Kaggle session matching the selected provider. Billing status requires manual verification. Stop if unavailable.

In [notebook 04](../ml/notebooks/04_tenant_adapter.ipynb), set the input path, run ID and digest from Run details. Confirm the three switches only after checking the permissions and environment. Sequences over 1,024 tokens stop preparation. The notebook saves resume.pt, report.json and the adapter every ten updates and at completion. Keep the checkpoint and its printed digest private. Resume an interrupted run using the same snapshot, run ID, checkpoint path and separate checkpoint digest. Stop a hosted run using the notebook interrupt control. Cancelling the local handoff only blocks future exports and registration. It cannot recall downloaded files.

## Monitor and register

Import the matching report.json and adapter_model.safetensors after a checkpoint or at completion. Progress updates are manual. Earlier loss values must be preserved and step counts must advance. The API verifies the planned run, provider, snapshot, finite losses, safetensors layout and file digest. It discards the uploaded bytes after checking. Store adapter_config.json and the original weights privately with their version.

The registry shows reported training loss, elapsed time, device, version, checksums and action history. A digest ties an uploaded file to the reported result. It cannot authenticate the notebook operator, attest execution or prove answer quality. A complete report creates an experimental candidate. Evaluate on the reserved cases and run privacy checks before considering release. Publishing, serving tenant adapters and rolling back a deployment remain unavailable. Chat continues to use the configured shared model or extractive backend.
