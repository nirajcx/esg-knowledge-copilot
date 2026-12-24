# Private Delivery & Submission Checklist

**Date:** 24 December 2026<br>
**Rule:** Do **not** upload, publish, or distribute private customer data, held-out evaluation cases, secrets, or raw model weights in Git or public links. No download links are invented here.

## A. Repository & Setup
- [ ] Developer reviews, stages, commits, and pushes unstaged changes on `main`.
- [ ] Grant hiring team access to the private Git repository.
- [ ] Verify clean checkout setup instructions in [README.md](../README.md) (`make backend`, `npm --prefix frontend run dev`).
- [ ] Confirm `.env`, `data/`, `*.safetensors`, `*.pt`, `*.zip`, and evaluation outputs are **not** tracked (`git status`, `git ls-files`).

## B. Required Documents (Appendix D.2)
- [x] [README.md](../README.md) — setup, API examples, honest submission status.
- [x] [ARCHITECTURE.md](../ARCHITECTURE.md) — diagram, decisions, boundaries.
- [x] [SCALING.md](../SCALING.md) — local load test results, capacity plan, cost estimate.
- [x] [SECURITY.md](../SECURITY.md) + [submission_security_checklist.md](submission_security_checklist.md) — OWASP Web/API/LLM Top 10.
- [x] [KNOWLEDGE_BASE.md](../KNOWLEDGE_BASE.md) — sources, splits, digests, rights constraints.
- [x] [TRAINING.md](../TRAINING.md) — Smoke, Stage A CPT, Stage B SFT, and synthetic Colab T4 tenant recovery metrics.
- [x] [docs/evaluation.md](evaluation.md) — 50-case dev regression + 18-case shared-generator regression results.
- [x] [docs/assignment_compliance_matrix.md](assignment_compliance_matrix.md), [docs/final_project_report.md](final_project_report.md), [docs/interview_preparation.md](interview_preparation.md), [docs/demo_walkthrough.md](demo_walkthrough.md).
- [ ] Human review & sign-off of [AI_USAGE.md](../AI_USAGE.md).

## C. Verified Test Evidence
- [x] `uv run --locked ruff check .` + `uv run --locked ruff format --check .` (155 files clean).
- [x] `uv run --locked pytest -q` (`280 passed, 24 skipped`).
- [x] PostgreSQL suites (`test_auto_eval_gates.py`, `test_releases.py`, `test_tenant_adapters.py`, `test_conversations.py`, `test_studio.py`, `test_postgres.py`).
- [x] `uv run --locked alembic current` (`0008 (head)`) + `alembic check` (zero drift).
- [x] `npm --prefix frontend run check && npm --prefix frontend run build` clean.
- [x] `uv lock --check --offline` (72 packages) + `load_testing.benchmark` (`192/192` passed, `0` failures).
- [x] Real offline Apple MPS verification of synthetic Colab T4 tenant adapter `068f71ec-48fa-4618-8f77-1e75e43c3932`.

## D. Private Artifact Delivery (Offline / Authorized Channel Only)
- [ ] Deliver verified archives privately with SHA-256 checksums matching [TRAINING.md](../TRAINING.md):
  - `esg-smoke-20261222-182331.zip` (`3926f321...eb45`)
  - `esg-cpt-20261222-192632.zip` (`b5bfc266...d293`) + `resume.pt` (`073d37b9...5676`)
  - `esg-sft-20261222-200057.zip` (`352d25f6...7758`)
  - SFT v2 experimental ZIP (`26a5a0c7...8876`) and training pack, if permitted
  - Synthetic tenant T4 adapter (`adapter_model.safetensors`: `4284d21c...d800`, `adapter_config.json`: `a9b1c0f1...49ad`)
- [ ] Confirm third-party license compliance for all included datasets and base model (`Qwen2.5-1.5B-Instruct` Apache 2.0, `BAAI/bge-small-en-v1.5` MIT).
- [ ] Keep private evaluation sets (`heldout.jsonl`, `~/.esg-private-eval/`) separate unless explicitly authorized by the hiring team.
- [ ] Complete independent human grades (`0/100` on 50-case, `0/36` on 18-case).
- [ ] Optional: record a 5–10 minute screen recording following [demo_walkthrough.md](demo_walkthrough.md).
