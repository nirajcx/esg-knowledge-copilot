# Private Delivery & Submission Checklist

**Date:** 24 December 2026<br>
**Rule:** Do **not** upload, publish, or distribute private customer data, held-out evaluation cases, secrets, or raw model weights in Git or public links. No download links are invented here.

## A. Repository & Setup
- [ ] Developer reviews, stages, commits, and pushes unstaged changes on `main`.
- [ ] Grant hiring team access to the private Git repository.
- [x] Verified [setup](../README.md) from a source-only copy with cached dependencies, an isolated Docker database, `make setup-all`, API readiness, tests and frontend build.
- [x] Confirmed `.env`, `data/`, `*.safetensors`, `*.pt`, `*.zip`, and evaluation outputs are **not** tracked (`git status`, `git ls-files`).

## B. Required Documents (Appendix D.2)
- [x] [README.md](../README.md) — setup, API examples, honest submission status.
- [x] [ARCHITECTURE.md](../ARCHITECTURE.md) — diagram, decisions, boundaries.
- [x] [SCALING.md](../SCALING.md) — local load test results, capacity plan, cost estimate.
- [x] [SECURITY.md](../SECURITY.md) + [submission_security_checklist.md](submission_security_checklist.md) — OWASP Web/API/LLM Top 10.
- [x] [KNOWLEDGE_BASE.md](../KNOWLEDGE_BASE.md) — sources, splits, digests, rights constraints.
- [x] [TRAINING.md](../TRAINING.md) — Smoke, Stage A CPT, Stage B SFT, and synthetic Colab T4 tenant recovery metrics.
- [x] [docs/evaluation.md](evaluation.md) — 50-case API regression, `replay_guard`, `benchmark-v2` dev + historical one-shot holdout, and zero-training `FORMAT_LINE` prompt ablation.
- [x] [docs/assignment_compliance_matrix.md](assignment_compliance_matrix.md), [docs/final_project_report.md](final_project_report.md), [docs/interview_preparation.md](interview_preparation.md), [docs/demo_walkthrough.md](demo_walkthrough.md).
- [ ] Human review & sign-off of [AI_USAGE.md](../AI_USAGE.md).

## C. Verification

- [x] [Verification record](final_submission_audit.md) covers local tests, frontend checks, migrations and the private artifact review.
- [x] [Evaluation evidence](evaluation.md) distinguishes automated checks, AI-assisted review, developer 104-response grades, and deferred independent review.
- [x] [Artifact manifest](artifact_delivery_manifest.md) records verified SHA-256 digests for training packs, adapters, `benchmark-v2` bundle/runs, and prompt-ablation runs.
- [ ] After the last commit/push, confirm the delivery revision and private handoff package against the [artifact manifest](artifact_delivery_manifest.md).

## D. Private Artifact Delivery (Offline / Authorized Channel Only)
- [ ] Confirm third-party license compliance for all included datasets and base model (`Qwen2.5-1.5B-Instruct` Apache 2.0, `BAAI/bge-small-en-v1.5` MIT).
- [ ] Transfer the approved model files and training data through an authorized private channel. Verify the recipient can open the files and reproduce the manifest digests.
- [ ] Deliver permitted test questions and paired results privately with the submission (do **not** reuse `benchmark-v2` holdout for tuning or commit raw evaluation data).

## E. Separate Release & Manual Colab Tasks

- [x] Developer completed blinded grading on **104** Priority 4 response cards (preserved in [evaluation.md#developer-human-review](evaluation.md#developer-human-review); not independent).
- [ ] **Deferred (`Pending`):** Independent human grades on a fresh unseen panel and the four Studio cases before any model release.
- [ ] **Manual Colab T4:** Verify cross-session checkpoint resume (`>10` updates) on revised `04_tenant_adapter.ipynb` (`7276eb7e...20bd`) with `shared_sft`.
- [ ] Optional: record a 5–10 minute screen recording following [demo_walkthrough.md](demo_walkthrough.md) and export [final_project_report.md](final_project_report.md) to PDF.
