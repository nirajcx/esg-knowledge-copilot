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
