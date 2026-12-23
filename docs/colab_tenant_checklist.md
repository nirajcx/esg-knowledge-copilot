# Synthetic Colab verification checklist — Notebook 04

Use this checklist to verify [04_tenant_adapter.ipynb](../ml/notebooks/04_tenant_adapter.ipynb), intermediate checkpointing and resume recovery on a **free interactive Google Colab T4 or L4 GPU**.

> **Privacy rule:** Upload **only synthetic examples** (never real customer documents, private evaluation runs, credentials or secrets). Confirm billing is set to the free tier manually; stop if no compatible free GPU is available.

## 1. Prepare a synthetic run in Studio (local)

1. Run `uv run --locked alembic upgrade head` so migrations `0006` and `0007` are applied.
2. Open Training Studio (`http://127.0.0.1:3000/#studio`) and select a disposable/synthetic dataset (e.g., `staff`).
3. Upload 11–12 small synthetic TXT files with unique filenames and distinct evidence, one example per file (use ≥11 approved examples so the conservative 1-epoch plan executes **at least 11 updates**, triggering the step-10 checkpoint AND a post-resume step 11!).
4. Lock 1–2 synthetic test questions (distinct from all training examples).
5. Generate or import 11–12 synthetic pairs, review and approve all of them.
6. In **Configure**, select `Google Colab · free` and `Conservative · 1 epoch · 0.00002`, confirm provenance checkbox, and click **Queue handoff**.
7. In **Runs & versions**:
   - Click **Download notebook** (`04_tenant_adapter.ipynb`).
   - Expand **Run details** and copy `Run ID`, `Snapshot SHA-256` and `Notebook SHA-256`.
   - Click **Download snapshot** (`snapshot.json`).
   - Verify local notebook SHA-256 matches `Run details` before editing.

## 2. Run through step 10 on free Colab

1. Open Colab (private, do **not** publish or share), select **Runtime → Change runtime type → T4 GPU**.
2. Upload `04_tenant_adapter.ipynb` and upload `snapshot.json` into `/content/snapshot.json`.
3. Run cell 1 (`check_host()`): confirm it prints `colab`, `T4` (or `L4`), free VRAM ≥ 8 GiB, and CUDA available.
4. In cell 2, set:
   - `FREE_INTERACTIVE_GPU = True`
   - `APPROVED_PRIVATE_HANDOFF = True`
   - `RUN_TRAINING = True`
   - `EXPECTED_DIGEST = "<Snapshot SHA-256 from Studio>"`
   - `EXPECTED_RUN = "<Run ID from Studio>"`
5. Count code cells only. In the authorized private Colab working copy, add the following immediately **after** the indented call to `write_result()` in the final cell, at the same indentation as that call. Record this temporary change separately from the original notebook digest. Run code cells 2–5.

   ```python
   if len(losses) == 10:
       break
   ```

   The hash prints before the report is written. Wait for the cell to finish and verify ten loss entries. An uninterrupted run overwrites the checkpoint at the final update.
6. Right after update `10` prints `/content/<run_id>/resume.pt <resume_sha256>`:
   - **Record `<resume_sha256>`** separately.
   - Download `resume.pt`, `report.json` and `adapter_model.safetensors`.
   - Keep this step-10 copy separate from the final artifacts. Remove the temporary break before resuming.
7. Back in local Studio, import the step-10 `report.json` and `adapter_model.safetensors` under **Register notebook result** — verify the progress bar shows `10 / 11` (or `10 / 12`) updates and stays `exported`.

## 3. Resume from checkpoint and finish

1. Restart the Colab runtime (fresh process state!). Confirm `/content/snapshot.json` and `/content/<run_id>/resume.pt` exist (re-upload if runtime reset cleared `/content`).
2. Re-run cell 1.
3. In cell 2, set the same flags plus:
   - `RESUME = "/content/<run_id>/resume.pt"`
   - `RESUME_SHA256 = "<printed resume_sha256>"`
4. Run cells 2, 3, 4 and 5. Confirm updates continue from **11**, NOT 1!
5. Download the final `report.json`, `adapter_model.safetensors` and `adapter_config.json` privately. Keep them **outside Git**.
6. Register the final `report.json` and `adapter_model.safetensors` in Studio → confirm status transitions to **`candidate`** and the loss chart preserves steps 1–10 verbatim.

## 4. Cleanup and record results

1. Delete uploaded files from Colab and **Disconnect and delete runtime**.
2. Record exact measured values in `TRAINING.md` and `docs/engineering-log.md`: GPU model, CUDA/Torch versions, update count, initial/final loss, elapsed seconds, `adapter_sha256`, `resume_sha256` (truncated or full non-secret digest), and `billing = free / unmeasured`.
3. Optionally upload a synthetic evaluation pack in Studio → grade blinded A/B → test **Publish** and **Roll back** live!
