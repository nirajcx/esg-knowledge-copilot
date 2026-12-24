# Notebook 04 · shared-parent recovery test

**Purpose.** Demonstrate that a new hosted process can restore a partially trained adapter with the same shared parent, optimizer state and loss history. The earlier fresh-base experiment tested a different notebook revision. Run B finished at update eight, so its final checkpoint cannot demonstrate continuation.

## 1. Prepare a new synthetic handoff

1. In a disposable dataset, reserve synthetic test questions before generating examples. Use distinct fictional sources. Review and approve only examples backed by exact excerpts.
2. Select the free Colab provider, the verified `shared_sft` parent and the conservative one-epoch preset. Check the **planned update count after splitting**. It must exceed ten. Add distinct synthetic sources if necessary. Approved rows held for validation or testing do not count.
3. Record the new run ID, notebook digest, snapshot digest, base revision and parent digests from Studio. Download the [notebook](../ml/notebooks/04_tenant_adapter.ipynb) and snapshot. Keep the original bytes. Do not reserialize the JSON.
4. Verify the notebook hash before editing the private working copy. Confirm authorization for the synthetic snapshot and the shared parent files. Exclude private test questions, credentials, customer records and all unrelated files.

## 2. Save a partial checkpoint

Use an interactive private **free** Colab runtime only. Stop if the notebook cannot confirm compatible CUDA hardware and at least 8 GiB free. The developer confirms the free tier. Never run training cells locally.

1. Run code cell 1. In cell 2 set `INPUT`, `EXPECTED_RUN`, `EXPECTED_DIGEST` and `PARENT_ADAPTER_DIR`. The parent directory must contain the original shared `adapter_config.json` and `adapter_model.safetensors`. Leave both resume fields empty on the first pass.
2. Set the three approval switches only after verifying permissions and runtime. In the private copy only, insert the following immediately after `write_result()` at the same indentation in the final loop. Record the temporary edit. This stops after the notebook has saved the checkpoint and report.

   ```python
   if len(losses) == 10:
       break
   ```

3. Run code cells 2–5. Confirm ten losses and save the printed checkpoint SHA-256 separately. Download `resume.pt`, `report.json`, `adapter_model.safetensors` and `adapter_config.json` into a dedicated step-ten directory. Keep the shared parent separate.
4. Register the partial report and adapter in Studio. Confirm ten completed updates and an unfinished run. Remove the temporary break from the private notebook.

## 3. Restart and verify continuity

1. Start a fresh free GPU session. Restore the original snapshot, original shared parent and the step-ten checkpoint. Never substitute the partial tenant weights for the shared parent.
2. Repeat the host check. Restore the same run ID, snapshot digest and parent settings. Set `RESUME` to the step-ten checkpoint path and `RESUME_SHA256` to its independently recorded digest.
3. Run the remaining cells. The first new update must be eleven. Stop on a hash, identity or history mismatch. Do not bypass notebook checks.
4. Save final outputs separately. Verify `resumed_from_step == 10`, `resumed_from_checkpoint_sha256` equals the saved digest, all ten previous losses match exactly, and the number of losses equals the planned count. Check parent identity and base revision again.
5. Register the final files. Confirm the state becomes `candidate`. Keep publication and grading separate. Record measured timing, hardware, checksums and limitations in [TRAINING.md](../TRAINING.md). Remove temporary hosted files and end the runtime.

**Pass condition.** A new process resumed from the verified partial checkpoint, preserved the original loss prefix and completed the same run. A downloaded checkpoint alone is insufficient.
