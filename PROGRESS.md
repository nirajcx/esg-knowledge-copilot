# Progress on 23 December 2026

| Milestone | Verified outcome |
|---|---|
| Local ingestion | Seven demo sources produced 87 passages. Two reference files were reserved. |
| Hosted GPU smoke test | Colab T4 completed 24 synthetic updates. Adapter export and reload are recorded in [TRAINING.md](TRAINING.md). |
| Public dataset candidate | [Dataset c4a7cc125bab0cfc](KNOWLEDGE_BASE.md) reproduced with identical ZIP bytes across two local builds. Fifty evaluation cases stay local. |

The current suite passes 46 tests. Ruff lint and format checks pass. The smoke notebook's 13 cells were checked locally for structure, empty code outputs and Python syntax. No model training ran locally.

Checks on the full dataset found zero shared PDF pages, workbook row IDs, activity labels, normalized questions or normalized prose between train and validation. No complete held-out prompt or private source filename was found in the archive. These checks do not establish semantic independence or model accuracy.

## Next milestone

Review the public data sample and its heavy emphasis on UK conversion factors. Prepare the second notebook for the original pinned base, GPU checks, manifest verification, baseline validation loss, domain adaptation and adapter export. Use an interactive free Colab or Kaggle GPU only. Keep the synthetic adapter separate. Follow with supervised fine-tuning and a comparison against the base on held-out cases. No domain training, tenant adaptation or end-to-end evaluation has been recorded yet.

Backend services, tenant-aware retrieval, calculator tools, self-service workflows, UI and deployment verification remain open. The developer owns staging, commits and pushes.
