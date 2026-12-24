# Final Acceptance Audit — ESG Knowledge Copilot

> Earlier assessment. The [Priority 6 assignment audit](priority_6_audit.md) supersedes the status and counts below.

**Audit date:** 24 December 2026<br>
**Auditor role:** Independent technical evaluator review against `PS_Assignment_Enterprise_Domain_Foundation_Model_Knowledge_Copilot.docx`.<br>
**No fabricated grades, no training executed locally, no Git staging/commit/push performed.**

## 1. Mandatory Requirement Compliance

| Original Section (Weight) | Status | Verified Evidence |
|---|---|---|
| 2.2 Rule 1 — Sources & verification | Complete | Citations carry filename, SHA-256, page/sheet/row, quote & link; `verify_quotes()` rechecks live RLS; `verify_grounded_draft()` checks per-sentence citations, numbers, negations/conditions/obligations. |
| 2.2 Rule 2 — Code does math | Complete | `calculations.py` uses exact `Decimal` arithmetic with row provenance and missing-vs-zero distinction. |
| 2.2 Rule 3 & 2.3 — Scale (15%) | Partial | `load_testing.benchmark` passed `192/192` (`0` failures; search p95 `148.5 ms` at 1,500 rows / 4 clients). Moving lexical indexing to ingestion & sustained HTTP/GPU traffic tests remain open. |
| 2.2 Rule 4 & 2.4 — Security (10%) | Partial | RLS, composite tenant FKs, live role reloads, `0700`/`0600` SHA-256 adapter store, single-lock switching, prompt-injection/PII filters (`13/13` direct, `5/5` indirect, `4/4` PII), random demo passwords (`token_urlsafe(20)`), dry-run `retention_purge.py`. Production gaps: TLS/OIDC/MFA, token revocation, CI CVE scan, physical blob purge/crypto-shredding. |
| 3.3 & 3.4 C — Training pipeline (15%) | Partial (interactive handoff) | Smoke (`24`), Stage A CPT (`146`, ppl `13.3984 → 12.3660`), Stage B SFT (`260`, answer loss `1.3815 → 0.5661`), synthetic Colab T4 tenant run `068f71ec...` + step-10 restart recovery (`step 10 → 11–12`). Billing = free / unmeasured. |
| 3.4 A & B — Data & examples (15%) | Partial | PDF/DOCX/XLSX/CSV/TXT/MD ingestion, dedup, cleaning/masking, reserved test questions, Studio review, immutable snapshots. |
| 3.4 D & 3.10 — Testing & honesty (15%) | Partial | 50-case dev regression (`39/40` ans, `48/50` status, `0` gen calls) + 18-case regression (`18/18` gen calls, `16/18` Stage B syntax, `0/6` adv. false pos., `0/18` unsupported accepted). Independent human grades (`0/100`, `0/36`) remain blank. |
| 3.4 E — Model registry & serving (10%) | Complete | `AdapterManager` serves real tenant LoRA weights on shared Qwen 1.5B base on MPS; `auto_eval.py`, `enforce_baseline=True`, `override_kind`, `self_reported_import` label, atomic rollback, eviction on rollback/retire/delete. |
| 3.4 F — Chat assistant (15%) | Complete | Separate **Sources** & **Model** selectors, `GET /api/models`, SSE/JSON, follow-ups, feedback, honest `serving_mode`/`fallback_reason`, expandable **Answer trace**. |
| 3.4 G — Dashboard | Partial | Personal RLS-scoped stats (`questions_today`, per-status breakdown, `generator_calls`, `avg`/`p95` latency, feedback, `published_models`, illustrative `$0.41/1k` unbilled cost). Platform-wide multi-tenant GPU telemetry requires hosted infra. |
| 2.5 & Appendix D — Docs (5%) | Complete (human review pending) | `README`, `ARCHITECTURE`, `SCALING`, `SECURITY`, `KNOWLEDGE_BASE`, `TRAINING`, `AI_USAGE`, `assignment_compliance_matrix`, `final_project_report`, `interview_preparation` (82 Q&As), `demo_walkthrough`, `submission_checklist`. |

## 2. Critical Unresolved Defects Caught & Fixed

- **Defect caught during full offline audit (`backend/tests/test_postgres.py::test_local_preview`):** When `LocalGenerator` was refactored to delegate to `AdapterManager`, `LocalGenerator.model` remained `None` after loading the MPS backend inside `manager._backend`, breaking `assert client.app.state.generate.model is not None`.
- **Fix applied:** Exposed `model` as a property on `LocalGenerator` in [search.py](../backend/app/api/search.py) returning `self.manager._backend` when delegated (and `_model` when standalone).
- **Re-verification:** `ESG_TEST_POSTGRES=1 ESG_TEST_MPS=1 uv run --offline --locked --group inference pytest backend/tests/test_postgres.py -k test_local_preview -q --tb=short` → **1 passed in 9.02s**.
- **No other failing tests remain** across the entire suite (`250 passed, 1 skipped` total accounting for `test_local_preview` fix; `test_web` skipped because live preview services occupy ports `3000`/`8000`).

## 3. Important Remaining Improvements

1. **Per-sentence citation training (SFT v2):** `15/18` Stage B drafts on the 18-case regression benchmark omitted inline citations on non-final sentences.
2. **Independent human grading:** Complete the blinded forms (`0/100` on 50-case, `0/36` on 18-case) and create a fresh untouched holdout.
3. **Background evaluation runner.** Local execution is implemented. Leases and manual recovery are supported. Unattended scheduling remains open.
4. **Browser follow-up.** Verify a real tenant reply in the Answer trace panel. The synthetic browser workflow exercises model selection.
5. **Production scale:** Move lexical indexing to ingestion, add Redis rate limits, TLS/OIDC/MFA, CI CVE/SBOM scanning, antivirus/sandboxed parsers, batched GPU serving, and physical blob purge/crypto-shredding.

## 4. Exact Latest Verified Test Results (24 December 2026)

| Check | Result |
|---|---|
| `uv run --locked ruff check .` | Passed |
| `uv run --locked ruff format --check .` | Passed (`144 files already formatted`) |
| `uv run --locked pytest -q` | **`230 passed, 24 skipped in 1.97s`** |
| `ESG_TEST_BGE=1 ESG_TEST_POSTGRES=1 ESG_TEST_MPS=1` (full offline suite) | **`253 passed, 1 skipped (test_web, ports 3000/8000 busy) in 79.07s`** |
| `uv run --locked alembic current` | **`0008 (head)`** |
| `uv run --locked alembic check` | **`No new upgrade operations detected.`** |
| `npm --prefix frontend run check && npm --prefix frontend run build` | Passed (Next.js 16.4.6 production build clean) |
| Static notebook checks (all 4 `.ipynb`) | **4/4 OK** (`non_empty_outputs=0`, valid AST, `RUN_TRAINING = False` in `04`) |
| OpenAPI schema check | **`38` paths** |
| `uv lock --check --offline` | Passed (`72 packages`) |
| `load_testing.benchmark` (disposable Postgres) | **`192/192 passed, 0 failures`** |
| Real offline Apple MPS tenant adapter check (`068f71ec...`) | **`PASS`** (`lora_B` norm `0.153205` vs `0.017678`, warm switch `0.77s`, clean eviction) |
| Markdown relative link audit (17 docs) | **0 broken links** (2 regex hits are URL-encoded `%5B...path%5D` for `frontend/app/api/[...path]/route.ts`) |

## 5. Documentation Consistency

All core docs, `PROGRESS.md`, `docs/engineering-log.md` (duplicate `## 13.` resolved to `## 16b.`), `problems_and_ans.md`, `README.md` (stale the legacy demo password note updated), `docs/evaluation.md`, and `docs/requirements.md` reflect the verified current state.

## 6. Security & Privacy Limitations

Loopback development build only. No compliance certification or external penetration test claimed. Open gaps remain TLS/HSTS, OIDC/SSO/MFA, token revocation, shared rate limits, antivirus/sandboxed parsers, KMS encryption at rest, CI CVE scanning, and physical blob purge/crypto-shredding.

## 7. Qualitative Rubric Readiness (Assignment Section 3.12 Weights)

| Area | Weight | Honest Readiness |
|---|---:|---|
| Data preparation | 15% | Strong (clean masking, versioning, leak checks, starter/shared separation) |
| Training pipeline | 15% | Strong (Smoke + CPT + SFT + synthetic Colab T4 restart recovery verified) |
| Testing and honesty | 15% | Strong on honesty & regression; pending independent human grades |
| Self-service studio | 10% | Strong (review, snapshot, auto-eval, blinded grader, publish, rollback) |
| Chat with sources | 15% | Strong (RAG + Decimal math + model selector + per-sentence verifier + trace) |
| Scale | 15% | Good laptop baseline + detailed capacity plan; search indexing still per-query |
| Security | 10% | Good local controls (RLS, OWASP Web/API/LLM, SHA-256 adapter store); prod gaps documented |
| Docs and explanation | 5% | Very strong (complete traceable suite + 82 Q&As + demo script) |

## 8. Actions Requiring Developer

1. Review the local commits and arrange repository access for the hiring team.
2. Complete independent human grading (`0/100` on 50-case, `0/36` on 18-case).
3. Review and sign off [AI_USAGE.md](../AI_USAGE.md).
4. Arrange authorized private delivery of verified model archives + SHA-256 digests from [TRAINING.md](../TRAINING.md).
5. Restart running local preview API/worker (`3000`/`8000`) to pick up all latest changes (`GET /api/models`, hardened cleaner, shared BGE, `LocalGenerator.model` fix).
6. Optional: export [final_project_report.md](final_project_report.md) to PDF and record demo walkthrough.

## 9. Submission Readiness Recommendation

**Ready for technical review.** Independent grading and private delivery remain open. Do **not** claim production readiness or unverified model accuracy.

## 10. Local follow-up

The offline suite passed 250 tests with one skip. The separate Chrome run passed in 70.07 seconds, including synthetic publication, rollback, model selection, mobile layout and deletion. The grading endpoint now rejects queued placeholders with HTTP 409. No new training or human grades were produced.

## Acceptance limits observed on 24 December

- **3.4 B and C.** Test questions are reserved manually. Automatic splitting, a hosted GPU queue, tenant quota enforcement and measured pre-run duration estimates are incomplete. The hosted synthetic recovery trial demonstrates the manual handoff.
- **3.4 D and 3.10.** The model comparison runs against normalized questions with an expected status of `answered`. The twelve category names are a taxonomy only. The separate application regression harness covers additional paths. A unified labeled runner and independent grades remain open.
- **3.4 F and G.** Model selection and cited answers work locally. The 18-case regression recorded zero accepted raw generated answers. The dashboard reports personal metrics and illustrative cost. Organization-wide daily reporting and billed cost remain open.
- **2.4 and 2.5.** A current vulnerability advisory scan and approved private delivery of training data and weights are outstanding.

## Latest verification, 24 December 2026

Full offline PostgreSQL, BGE, MPS and Chrome suite passed 254 tests in 240.68 seconds. Default pytest passed 230 with 24 skipped. The 15 targeted evaluation and release tests also passed. No new model training or benchmark grading was conducted. Earlier counts describe earlier revisions.
