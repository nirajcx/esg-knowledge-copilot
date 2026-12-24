# ESG model training

## QLoRA smoke test — 22 December 2026

The first [notebook](ml/notebooks/01_qlora_smoke.ipynb) tests whether a hosted GPU can train, export and reload a small adapter. The figures below come from the developer's Google Colab console output. All 24 examples are synthetic. No customer documents or evaluation prompts were needed.

| Setting or measurement | Value |
|---|---|
| Base | Qwen/Qwen2.5-1.5B-Instruct at `989aa7980e4cf806f80c7fef2b1adb7bc71aa306` |
| GPU and runtime | Tesla T4, PyTorch 2.14.1+cu130, CUDA 13.0 |
| Libraries | Transformers 4.57.6, PEFT 0.18.1, Accelerate 1.12.0, bitsandbytes 0.48.2 |
| Quantization | 4-bit NF4 with double quantization and FP16 compute |
| LoRA | Query and value projections, rank 8, alpha 16, dropout 0.05 |
| Trainable parameters | 1,089,536 of 1,544,803,840 (0.0705%) |
| Optimization | AdamW, learning rate 0.0001, seed 42, batch size 1, one epoch |
| Training loop | 24 updates in 18.9 seconds, excluding downloads, initialization and export |
| Peak PyTorch allocation during training | 1.62 GiB |
| Mean loss | 3.5578 across the 24 printed step losses |
| Cost | No billing measurement recorded |

The weight-change assertion passed. The notebook saved the adapter, checked its files, loaded a fresh quantized base and generated a nonempty response about invoices in energy audits. The response ended mid-sentence with a generation limit of 48 new tokens. This run provides no held-out accuracy or evidence of domain improvement.

## Reproduction and artifact verification

Run the notebook interactively in a free Colab or Kaggle CUDA session. Only the Colab run is recorded here. The last cell plots the loss and starts the download in Colab. Store the archive outside Git. Compare its SHA-256 with the value printed by the export cell before using it.

| Item | SHA-256 reported by Colab |
|---|---|
| Synthetic pairs | `35e2a24522981f8a46e5184f0d8847b33ce0b7aaf66301b6c783f9a377fb7012` |
| `esg-smoke-20261222-182331.zip` | `3926f32122e87b6515bc11332878da35307ca5cf62af5deae108ed4b2648eb45` |

The local download matched the Colab archive digest. The adapter weights (4,372,840 bytes) and configuration matched the checksums in the report. The report confirmed all 24 loss values and the recorded timing and memory figures. The verified copy is in the ignored `data/artifacts/smoke/` directory.

The ZIP has no optimizer state for mid-run resume. A future domain run should start from the pinned base, keep the smoke adapter separate and compare the same held-out prompts before and after training.

## Stage A — merged continued pretraining

[Notebook 02](ml/notebooks/02_continued_pretraining.ipynb) pins internal [dataset 521d39b01a6bc145](KNOWLEDGE_BASE.md#internal-continued-pretraining-build). The notebook reader was tested against the actual ZIP locally. The developer completed sections 9–11 on Colab. Checkpoint recovery remains untested.

1. Start a fresh private interactive free Colab T4 or Kaggle GPU session. Open the current notebook. Run sections 1 and 2. In section 3 change RUN_TRAINING to True for the training run. Leave it False for preview and stop after section 8.
2. Upload only `data/training/521d39b01a6bc145/esg_cpt.zip` in section 4. Confirm 1,165 training and 290 validation passages. The reader rejects both parent archives. Sections 5–8 inspect token targets, load a fresh Qwen base and establish frozen validation loss.
3. Section 9 trains one epoch. After every ten updates and at epoch end the runtime saves a recovery checkpoint. Copy it from the Files panel before runtime recycling. Restore only your own checkpoint with its printed digest on a matching runtime. Keep it private.
4. Run sections 10–11. Download the adapter ZIP and retain the separately printed digest. Compare the digest locally and store the ZIP under ignored data/artifacts/cpt/. The report includes token-weighted losses, timing, session peak GPU allocation, configuration, per-update history and adapter checksums. Cost remains unknown. No gain is assumed.

### Section 9 results from the Colab console

The supplied log for `esg-cpt-20261222-192632` contains all 146 optimizer updates and 15 writes to the same recovery checkpoint. One epoch on a Tesla T4 took 301.4 seconds in the training loop. Peak allocated GPU memory was 3.17 GiB. Both evaluations used the same 290 validation sequences and 37,423 next-token targets.

| Metric | Frozen base | Adapted | Relative reduction |
|---|---:|---:|---:|
| Token-weighted validation loss | 2.595133 | 2.514949 | 3.09% |
| Validation perplexity | 13.398375 | 12.365977 | 7.71% |

This single run improved prediction on the validation prose. QA accuracy remains unmeasured. After loading the saved adapter on a fresh base in Colab, loss and perplexity exactly matched the adapted values on 37,423 validation targets.

### Verified Stage A artifacts

The original ZIP, its four members and the final recovery checkpoint are stored in the ignored directory `data/artifacts/cpt/esg-cpt-20261222-192632/`. Both downloads matched their Colab digests. The adapter configuration and weights matched the report. The safetensors header lists 112 tensors with 1,089,536 parameters in total. The weights file is 4,372,840 bytes. Recomputing the token-weighted training loss across 146 updates and 135,244 targets yielded 2.782519.

| File | SHA-256 |
|---|---|
| `esg-cpt-20261222-192632.zip` | `b5bfc266adfaae7f89220add63d4905ca4915b04d61a4beee91aef934117d293` |
| `adapter_model.safetensors` | `41a37417ee3d89e543c2ea923ae329f8d63da49de64dec00de85ead53d921a4c` |
| `resume.pt` | `073d37b9ddb1b504a45d9ee58ba87c821c22dfe328cb10d7d1c0cbd6083a5676` |

Keep this adapter as the Stage A baseline. Use a separate output directory for supervised fine-tuning. The recovery file was verified by digest only. No checkpoint was deserialized on the Mac.

## Stage B — supervised fine-tuning

[Notebook 03](ml/notebooks/03_supervised_finetuning.ipynb) continues the verified Stage A adapter on the [internal supervised dataset](KNOWLEDGE_BASE.md#internal-supervised-dataset). The pack includes the parent weights. Preserve the Stage A archive separately. The developer completed sections 9–11 on Colab.

1. Start a fresh private interactive free Colab T4 or Kaggle GPU session. Use only `esg_sft.zip` from build d747c663e6f7dcf0. Sections 1–4 check the environment, archive, parent adapter and split integrity.
2. Sections 5–8 use the Qwen chat template, mask the prompt and padding, load the CPT adapter as trainable and evaluate it on assistant answer tokens including citations and the end marker. The preview stops before optimization. An oversized sequence stops the run without silent truncation.
3. For training enable RUN_TRAINING in section 3. Run section 9 once. A fresh AdamW optimizer uses a peak learning rate of 0.00002, 26 warmup updates and a single epoch of 260 updates. Resume only with a matching SFT recovery checkpoint and digest.
4. Sections 10–11 reload the updated adapter directly on the original base and export an independent ZIP. Compare answer loss, subgroup loss and paired greedy generations with the CPT baseline. The sample covers one example per validation task. Exact text and citation-label agreement are diagnostic only. Preserve the CPT version if the SFT regression checks fail. Review the private held-out cases separately before publication.

### Stage B console results before reload

Run `esg-sft-20261222-200057` completed 260 optimizer updates in 847.7 seconds with 3.02 GiB peak allocation. All logged step losses were finite. The log shows 26 writes to one recovery file. Its final reported SHA-256 is `f079de0107f19790d8e579c5b805fc12af08eddb5ff76c209ed06c4314a2fa4e`.

| Answer loss | Examples | Targets | CPT | SFT |
|---|---:|---:|---:|---:|
| Guidance | 15 | 560 | 0.273870 | 0.108088 |
| Workbook | 231 | 7,039 | 1.461875 | 0.592159 |
| Behavior | 1 | 22 | 3.855087 | 3.884098 |
| All, weighted by targets | 247 | 7,621 | 1.381488 | 0.566092 |

Answer perplexity fell from 3.980820 to 1.761370. Workbook questions supply 92.4% of the validation targets. Behavior loss increased on the only example, leaving behavior quality uncertain. After reload, aggregate and group losses matched section 9 exactly. The downloaded report reproduced the console results.

### Stage B generation review before export

The Colab log matched the local reference targets for the first validation example in each of 11 tasks. Exact response matches rose from 0 to 2. Citation set matches rose from 1 to 7. The CPT match came from correctly omitting citations on the only case without records. On the ten cases with evidence, matching label sets rose from 0 to 7. These counts measure formatting and label agreement on a small diagnostic sample. They do not establish factual accuracy or generalization to the private holdout.

| Task | SFT result |
|---|---|
| Guidance and lookup | Matched both reference answers exactly. |
| Unit check | Correct factor and litre basis, omitted the numerator unit. |
| Selection | Selected the correct kilometre row, omitted the factor and comparison with miles. |
| Year | Accepted a 2025 factor for 2023 and mislabeled its source. |
| Audit and scope | Both classifications were correct. |
| Missing quantity | Declined to calculate, confused missing activity with missing units and conflated two unrelated rows. |
| Record | Correct scope and factor, omitted the requested worksheet and row. |
| Calculator | Correct factor, omitted the activity input. |
| Supplier nonresponse | Invented zero and cited a nonexistent record. |

Keep this adapter as an experiment. Block publication until missing evidence, mismatched years and unsupported citations are handled and independently retested. Keep the final 50 cases separate from remediation examples.

### Stage B export verification

The archive and its four files are stored under the ignored directory `data/artifacts/sft/esg-sft-20261222-200057/`. The download matched the Colab SHA-256. The report matched the parent CPT archive and SFT pack digests. The adapter configuration and weight checksums matched the report. The 4,372,840-byte weights contain 112 LoRA tensors with 1,089,536 parameters. The token-weighted training loss recalculated from 260 updates was 0.875759 over 63,436 assistant targets. Both sets of diagnostic responses were checked against the corresponding local validation records.

| File | SHA-256 |
|---|---|
| `esg-sft-20261222-200057.zip` | `352d25f618f3a52eba5154aab4fad030067e044d3c3da8529b0626c8fbb3a758` |
| `adapter_model.safetensors` | `a5582a9702d732126ce4b7735a21214ded88dbf94ec0e7316763d146436a2410` |

The ZIP contains the updated adapter for use with the original pinned Qwen base. Recovery state is separate. The final SFT recovery file was unavailable during export verification.

The [50-case paired evaluation](docs/evaluation.md) covers closed-book inference and the full chat API. Stage B remains experimental.

## Tenant adapter handoff

[Training Studio](docs/training_studio.md) exports a private reviewed snapshot and [notebook 04](ml/notebooks/04_tenant_adapter.ipynb). All three safety switches (`FREE_INTERACTIVE_GPU`, `APPROVED_PRIVATE_HANDOFF`, `RUN_TRAINING`) default to `False`. No remote GPU scheduler exists; Google Colab/Kaggle execution remains manual and operator-authorized.

Notebook 04 (`SHA-256: 7276eb7ed0b21a391298c58e29d276921f85a0e69216d743ebbde2edd44320bd`, shared_sft verified on a hosted T4, shared_cpt checked locally only) supports both:
- **`fresh_base`** (default): trains a fresh rank-8 LoRA on the pinned `Qwen/Qwen2.5-1.5B-Instruct` base (`989aa7980e4cf806f80c7fef2b1adb7bc71aa306`).
- **Verified shared parent initialization** (`shared_sft` or `shared_cpt`): requires setting `PARENT_ADAPTER_DIR` to the local private parent directory; verifies `adapter_model.safetensors` SHA-256, `base_model_name_or_path`, `revision`, `peft_type="LORA"`, `r=8`, `lora_alpha=16` and `target_modules={"q_proj","v_proj"}` before loading with `is_trainable=True`.

Checkpoints (`resume.pt`) record `base_revision`, `parent_adapter_id` and `parent_adapter_sha256` and refuse to resume on any mismatch. Generated `report.json` files record `checkpoint_sha256`, `resumed_from_step`, `resumed_from_checkpoint_sha256`, `parent_adapter_id`, `parent_adapter_sha256` and `peak_vram_gib`. Local pre-flight verification on 24 December 2026 confirmed all three parent options (`fresh_base`, `shared_sft` `a5582a97...2410`, and `shared_cpt` `41a37417...1a4c`) pass SHA-256, safetensors header, base revision and LoRA config checks. The 23 December 2026 synthetic trial below used the earlier `fresh_base` notebook digest (`977276e2...d10c`) preserved for audit accuracy.

### Verified synthetic Colab T4 checkpoint-resume trial — 23 December 2026

A synthetic end-to-end trial used **12 fictional *Nova Plant* TXT sources** (one approved QA pair per file, two separate reserved synthetic questions) in the local `contoso` Staff Studio workspace. No real customer documents or evaluation prompts were transferred. A temporary `if len(losses) == 10: break` line was added in the Colab copy of the final cell to pause immediately after step 10 and removed before resuming.

| Setting or measurement | Value |
|---|---|
| Run ID | `068f71ec-48fa-4618-8f77-1e75e43c3932` |
| Snapshot digest | `4528dad011fdc00831da79d3ba53fcc51404a536022a4cf649550133e7015bde` |
| Pinned notebook SHA-256 | `977276e23bf5ded652c2b29fd32da97e27c900f06ac53fb6d9d0d7337fc3d10c` |
| GPU and runtime | Tesla T4 (14.5 GiB free of 14.6 GiB), PyTorch 2.14.1+cu130, CUDA 13.0 |
| Libraries | Transformers 4.57.6, PEFT 0.18.1, Accelerate 1.12.0, bitsandbytes 0.48.2 |
| Plan | Conservative (1 epoch, lr `0.00002`, 12 examples, 12 planned updates, rank 8) |
| Step-10 pause | Updates 1–10 in `21.97 s`; initial loss `0.3313`, update-10 loss `0.1869` |
| Resume after runtime restart | Resumed at **update 11 of 12** (`0.3167`), update 12 (`0.3685`); cumulative `30.58 s` |
| Prefix preservation | Final `report.json` matched `step10_report.json` on all 10 prior loss values exactly (`True`) |
| Studio registration | Step-10 imported as `10 / 12` (`exported`); final imported as `12 / 12` (`candidate`, `Lineage Intact`) |
| Cost | Free tier; billing unmeasured |

| Artifact | Size (bytes) | SHA-256 |
|---|---:|---|
| Step-10 `resume.pt` | 13,210,047 | `94298a3384b3acf0f24716b09af26434f22f9c0c10ba5cd1ba569a1e31fdaeab` |
| Step-10 `adapter_model.safetensors` | 4,372,840 | `6dd20f0fcfb8e626e230db356c8e6fc39a48025b078553b5d93e4d8bffdadbca` |
| Final `resume.pt` | — | `5e4d91af9448cb5f0abf98d38aaaf749f107102e34ff098215926f65f7ecd734` |
| Final `report.json` | 538 | `99bb4113094962c050a24d6ad10cd18670d9ec119b52a0dc689204aae7e9438e` |
| Final `adapter_model.safetensors` | 4,372,840 | `4284d21c62aa4d6fc663ae92c041265ed62137c9862d3a4265bcd9942143d800` |
| Final `adapter_config.json` | 978 | `a9b1c0f1a6a80b5197c1b836d11e1097b2f872a24869c023f8a2d9423ebb49ad` |

This proves end-to-end synthetic training, intermediate Studio registration, fresh runtime restart recovery and final candidate registration. It does **not** establish domain accuracy, production tenant quality or live LoRA serving. All downloaded weights and checkpoints stay outside Git.

## Stage B v2 candidate · 24 December 2026

Follow the [private v2 preparation and review procedure](docs/sft_v2_plan.md). The original Notebook 03 remains pinned to v1. The downloaded Colab Tesla T4 run `esg-sft-v2-20261224-051448` completed 38 updates in 92.7 seconds. Peak session allocation was 2.86 GiB. The private export is stored under `data/artifacts/sft/`. Local ZIP SHA-256 is `26a5a0c75fc606435a1bc1d2d5143e8bbfebdf0a6d2ec0983bbf529150f48876`. Comparison with the separately printed export digest is pending.

The archive passed CRC, adapter hash, dataset and parent checks. All 1,089,536 adapter values were finite. The Colab report records validation loss of 0.569928 before adaptation and 0.468759 after adaptation and reload. The six paired diagnostics show unchanged exact matches (0/6) and citation set matches (2/6). Empty citation sets count as matches. Keep the candidate offline pending independent evaluation. The separate recovery checkpoint is optional for inference and is absent from this ZIP.

## Local inference environment after integration review

The hosted training versions above describe the original runs. The reviewed Apple Silicon inference group now uses Transformers 5.27.1, Accelerate 1.16.0 and PEFT 0.22.0. See the [offline regression](docs/evaluation.md#post-integration-regression).

## Priority 11–12 hosted Colab T4 runs — 24 December 2026

Three additional authorized free **Tesla T4** runs completed with SHA-256 verification (full forensic tables in [docs/sft_v3_readiness.md](docs/sft_v3_readiness.md)):

| Run | Archive SHA-256 | Updates / Time / Peak VRAM | Val Loss (CPT → Run) | Single-Record (`10`) | Neg. Guard Leaks (`10`) | Promotion |
|---|---|---:|---:|---:|---:|---|
| SFT V3 (`5ea3e98bcd679b27`, token-wt, `lr=5e-5`, `3 ep`) | `81c0a479...3464` | `241` / `419.1s` / `2.20 GiB` | `0.5745 → 0.1204` | **`10/10`** | `5/10` | Blocked |
| SFT V4 (`5ea3e98bcd679b27`, equal/ex, `lr=5e-5`, `3 ep`) | `6b88e462...aec37` | `241` / `444.9s` / `2.20 GiB` | `0.5745 → 0.0752` (`near_match: 0.155`) | **`10/10`** | `3/10` | Blocked |
| Tenant Run B (`dd157eae-...`, NB04 `7276eb7e...20bd`, **`shared_sft`**) | `e8a7f9e4...d25d` | `8` / `18.1s` / `2.002 GiB` | Train loss `0.1326 → 0.0754` | N/A | N/A | Studio `Lineage Intact`, `4/4` comparisons ready for review, zero model calls |

*Note:* The equal per-example weighting ablation (V3 → V4) cut `near_match` validation loss **11.5×** (`1.790 → 0.155`) and `comparison` guard leaks in half (`4/6 → 2/6`). Remaining `0/10` unseen `NOT_FOUND` recall motivates testing more diverse negatives (`24` unique `EXTRA` train negatives). Cross-session resume on revised NB04 was not separately re-triggered in the 8-step `shared_sft` trial (step-8 `resume.pt` `a8e030ad...cdd6` created and verified).

The V3/V4 negative counts above use the original guard. The [later replay](docs/evaluation.md#guard-replay) changed verification only. No weights changed.

## Shared-parent recovery

Run `d0c796d2-f7ec-4a87-8201-6f43dc1b169a` used private working copies of revision `7276eb7e…20bd` of Notebook 04. One copy paused after saving update 10. The second checked the partial checkpoint and optimizer step before continuing. We reserved three controls locally and exported 12 synthetic examples from four fictional documents for one conservative epoch with the verified shared SFT v1 parent.

| Colab T4 report | Updates | Cumulative training time | Last training loss |
|---|---:|---:|---:|
| Partial | 10/12 | 20.55 s | 0.056940 |
| Resumed | 12/12 | 38.59 s | 0.015945 |

The final report identifies step 10 and its exact checkpoint SHA-256. All ten earlier losses matched exactly. Updates 11 and 12 added losses of 0.046614 and 0.015945. The run ID, snapshot, base revision, parent and adapter file hashes passed local checks. Both sessions reported 2.002 GiB peak allocated VRAM. The isolated Studio database accepted the partial report and registered the final adapter as a candidate. No release was published. This synthetic test demonstrates continuity only. The files do not independently attest the hosted runtime. See the [private archive inventory](docs/artifact_delivery_manifest.md).
