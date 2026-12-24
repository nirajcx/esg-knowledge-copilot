# AI assistance and review

The developer directed the project, operated the hosted GPU sessions and controls source delivery. Two coding assistants contributed to the implementation.

| Tool | Work performed | Review and corrections |
|---|---|---|
| OpenAI Codex | Backend and web development, training workflows, evaluation tools, tests and documentation | Checked generated code against the brief, local artifacts and regression results. Corrected export handling, evaluation coverage, privacy boundaries and reporting. |
| Gemini in Antigravity | Studio, adapter serving, evaluation jobs, registry, deletion, splitting, feedback, dashboard, `benchmark-v2`, multi-document retrieval, verification controls, production-readiness hardening, zero-training `FORMAT_LINE` prompt ablation, `_ENTITY_MODIFIER` guard, and submission report consolidation | Verified changes against disposable PostgreSQL, Ruff, frontend build, `replay_guard`, `benchmark-v2` dev runs, and 50-case API parity. Reverted single-clause auto-promotion after PostgreSQL contract tests caught it. |

## Evaluation disclosure

Codex assessed 104 Priority 4 development cards with prior knowledge of the project ([AI-assisted results](docs/evaluation.md#priority-5--ai-assisted-development-review)). Separately, the **developer completed blinded grading on the same 104 cards** ([developer review](docs/evaluation.md#developer-human-review)); because the developer also has prior project context, those grades are preserved verbatim and **not** counted as independent evaluation. **Independent human grading is deferred (`Pending`, no reviewer available).**

Studio generates draft examples from templates and source excerpts. Browser fixtures use synthetic reports and decisions to test workflows only. The fresh 60-case `benchmark-v2` bundle is labeled `ai_authored_synthetic` (`human_reviewed: false`).

AI-assisted follow-up work covered requested-detail checks, optional citation repair, archived draft replay, search profiling, routing/heading/entity guards, controlled prompt ablations, and regression tests. Rejected prompt variants and intermediate failures are recorded honestly alongside accepted improvements.

## Developer review

Human sign-off of this disclosure is pending. Before submission, confirm the contribution summary, inspect code and incorrect answers, verify source permissions, and review the [private delivery manifest](docs/artifact_delivery_manifest.md). Do not include credentials, raw evaluation material, or model weights in the repository.
