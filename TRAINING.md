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

## Stage A — continued pretraining

[Notebook 02](ml/notebooks/02_continued_pretraining.ipynb) is prepared for an interactive free GPU session. The model and training cells have not been run. The pilot uses the public archive in [KNOWLEDGE_BASE.md](KNOWLEDGE_BASE.md). A local check of the notebook reader returned 328 training and 88 validation passages. The supervised records are reserved for Stage B.

1. Review source eligibility and holdout checks locally. For the planned combined run, merge and validate the expansion locally first, rebuild the standard public pack, then update VERSION and PACK_SHA in section 3. Never upload the external expansion archive directly. Increment CODE_VERSION for changes to training logic.
2. Open the notebook in a fresh free Colab or Kaggle GPU session. Run sections 1–4 and check the reported version and counts. Sections 5–8 download the tokenizer and base, display token targets and measure the frozen baseline. These sections consume GPU session time.
3. Enable training only for the intended run as described in section 9. After each ten updates and at epoch end, the runtime writes a recovery checkpoint. Copy it from the Files panel before runtime recycling. For an interrupted run, restore only your own verified checkpoint using the printed digest and a matching environment. Keep recovery files private.
4. Run sections 10–11. Download the adapter ZIP and retain its separately printed SHA-256. Compare the digest locally and store the ZIP under ignored data/artifacts/cpt/. The report includes token-weighted losses, timing, session peak GPU allocation, configuration, per-update history and adapter checksums. Cost remains unknown. No gain is assumed.
