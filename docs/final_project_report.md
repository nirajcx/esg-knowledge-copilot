# ESG Knowledge Copilot — Final Project Report

**Date:** 24 December 2026<br>
**Repository:** `esg-knowledge-copilot`<br>
**Status:** Local full-stack prototype with verified shared CPT/SFT models, verified synthetic Colab T4 tenant training & checkpoint recovery, real offline Apple MPS multi-adapter LoRA serving, hardened evaluation quality gates, and honest remaining gaps (independent human grades and production infrastructure).

---

## 1. Executive Summary

ESG Knowledge Copilot is a multi-tenant, source-grounded enterprise AI system combining a fine-tuned domain foundation model (`Qwen/Qwen2.5-1.5B-Instruct` with QLoRA adapters), hybrid BM25 + offline BGE vector retrieval, deterministic `Decimal` emissions calculations, PostgreSQL Row-Level Security (RLS), a self-service Training Studio, and real on-demand tenant LoRA adapter serving.

Key measured outcomes:
- **Training:** Stage A CPT (146 updates, Colab T4) reduced validation perplexity from `13.3984 → 12.3660`. Stage B SFT (260 updates, Colab T4) reduced answer loss from `1.3815 → 0.5661`. Synthetic tenant run `068f71ec-48fa-4618-8f77-1e75e43c3932` verified fresh runtime restart recovery (`step 10 → 11–12`, exact 10-step loss prefix preservation).
- **Serving:** Real offline Apple MPS verification proved one shared pinned base model serving both `shared_sft` (`lora_B` norm `0.153205`) and the synthetic Colab T4 tenant adapter (`lora_B` norm `0.017678`) with distinct outputs (`7.99s` cold load vs `0.77s` warm tenant switch) and clean eviction.
- **Evaluation honesty:** On the 50-case development regression benchmark, deterministic extraction + helpers reached `39/40` answered, `48/50` exact status matches, `40/40` valid links, and `0` generator calls. On the frozen 18-case shared-generator regression benchmark (now labeled regression, not untouched holdout), adding an offline BGE index doubled generator reach (`9/18 → 18/18`), Stage B achieved `16/18` (`88.9%`) valid document-level citation syntax vs `0/18` for base, and our per-sentence verifier (`verify_grounded_draft`) caught `15/18` uncited non-final sentences and `3/18` paraphrases — keeping **adversarial false positives at `0/6`** and **unsupported accepted answers at `0/18`**.
- **Verification:** `300 passed, 35 skipped` default pytest, `ruff check`/`format` clean across 169 files, `alembic 0010 (head)` zero drift, `frontend run check && build` clean, `load_testing.benchmark` `192/192` passed (`0` failures).

## 2. Business Problem

General LLMs hallucinate emission factors, mix up Scope 1/2/3 definitions, drop reporting conditions, lack citations to customer policies, and risk cross-tenant leakage. Enterprises need a copilot that (1) cites exact verifiable sources, (2) computes numbers in deterministic code, (3) isolates every tenant strictly, and (4) allows customer admins to fine-tune isolated adapters safely.

## 3. Original Requirements

All mandatory criteria come from `PS_Assignment_Enterprise_Domain_Foundation_Model_Knowledge_Copilot.docx` (Sections 2.2–2.5, 3.3–3.12, Appendix D). Full requirement-by-requirement traceability is documented in [assignment_compliance_matrix.md](assignment_compliance_matrix.md).

## 4. Architecture and Data Flow

```mermaid
flowchart LR
  Browser["Next.js Web UI"] -->|HttpOnly SameSite=Strict Cookie| Proxy["Next.js Route Allowlist Proxy"]
  Proxy -->|Bearer JWT| API["FastAPI Backend"]
  API -->|Live RBAC + RLS| DB[(PostgreSQL 17 + pgvector)]
  DB -->|SKIP LOCKED Lease| Worker["Ingestion Worker"]
  Worker -->|Masked Passages + BGE Vectors| DB
  API -->|Hybrid BM25 + BGE RRF| Ret["Retriever"]
  API -->|Exact Dimensions| Calc["Decimal Calculator"]
  API -->|Bounded LRU + Single Lock| AM["AdapterManager (Qwen 1.5B + LoRA)"]
  AM -->|SHA-256 Verified| Store["data/tenant_adapters/"]
  AM --> Verify["Per-Sentence Evidence Verifier"]
  Calc --> Verify
  Verify -->|Checked SSE / JSON| Browser
```

## 5. Technology Selection

- **Backend:** Python 3.12, `uv`, FastAPI, SQLAlchemy 2, Alembic, PostgreSQL 17 + pgvector.
- **Frontend:** Next.js 16, React, TypeScript, Tailwind CSS.
- **ML / Inference:** `Qwen/Qwen2.5-1.5B-Instruct` (pinned revision), PEFT LoRA (`r=8`, `alpha=16`, `q_proj`/`v_proj`), `BAAI/bge-small-en-v1.5` (384-dim L2-normalized), Apple Silicon MPS offline inference, free Colab T4 for training.
- **Security:** Argon2id password hashing, HS256 JWT, HttpOnly cookies, PostgreSQL RLS, `safetensors`-only adapters.

## 6. Data Ingestion and Cleaning

```mermaid
flowchart LR
  Upload["Upload PDF/DOCX/XLSX/CSV/TXT/MD (<=12 MiB)"] --> Validate["Type, Size & SHA-256 Dedup"]
  Validate --> Queue["PostgreSQL source_files (advisory lock)"]
  Queue --> Lease["Worker Lease (5 min, max 3 retries)"]
  Lease --> Clean["text_cleaner.py (PII mask, zero-width & injection drop)"]
  Clean --> Embed["Optional BGE 384-d Embeddings"]
  Embed --> Commit["Passages + Ready Status + Audit Event"]
```

## 7. Metadata and Source Traceability

Every passage preserves `tenant_id`, `file_id`, `version`, `sha256`, `page` (or `sheet` + physical `row`), `section`, and cleaned `quote`. `verify_quotes()` re-queries authorized rows immediately before returning any response.

## 8. Dataset Preparation

- **Starter customer bundle:** 7 files → 87 passages (`Finance` restricted; 2 reference files reserved). Kept strictly separate from shared domain training.
- **Stage A CPT (`521d39b01a6bc145`):** 24 sources → 1,165 train / 290 validation passages (zero shared PDF pages, workbook IDs, or normalized prose across splits).
- **Stage B SFT (`d747c663e6f7dcf0`):** 2,077 train / 247 validation examples (workbook answers = 92.4% of validation targets — noted honestly as skew).

## 9. Model Selection and QLoRA

`Qwen/Qwen2.5-1.5B-Instruct` fits free 15 GB Colab T4 GPUs in 4-bit NF4 quantization with rank-8 LoRA adapters (`1,089,536` trainable params, `0.0705%` of total, `4,372,840` bytes per `.safetensors` file), enabling cheap per-tenant storage and single-base multi-adapter serving.

## 10. Continued Pretraining (Stage A)

Colab T4, 146 updates in `301.4 s`, peak `3.17 GiB`. Validation loss fell `2.595133 → 2.514949` (`-3.09%`); perplexity fell `13.398375 → 12.365977` (`-7.71%`). Fresh reload reproduced scores exactly.

## 11. Supervised Fine-Tuning (Stage B)

Colab T4, 260 updates in `847.7 s`, peak `3.02 GiB`. Answer validation loss fell `1.381488 → 0.566092` (perplexity `3.980820 → 1.761370`). Behavior validation loss rose slightly on the single example (`3.855 → 3.884`).

## 12. Tenant-Specific Training

Executed [04_tenant_adapter.ipynb](../ml/notebooks/04_tenant_adapter.ipynb) on free Colab T4 using 12 fictional *Nova Plant* synthetic TXT files in `contoso` Staff Studio (`run_id`: `068f71ec-48fa-4618-8f77-1e75e43c3932`). No customer data left the machine.

## 13. Checkpoint Recovery

Paused at update 10 (`21.97 s`, `resume.pt` SHA-256 `94298a33...aeab`), registered intermediate `10/12` in Studio, restarted Colab runtime cleanly, resumed at update `11/12` (`0.3167`), and finished `12/12` (`0.3685`, cumulative `30.58 s`). All 10 prior losses matched identically (`True`).

## 14. Retrieval Architecture

```mermaid
flowchart LR
  Q["User Question"] --> Filter["eligible(): RLS + Injection + Number + Framework Filter"]
  Filter --> BM25["BM25 Lexical Search (top 8)"]
  Filter --> BGE["Offline BGE Cosine Scan <= 0.35 (top 8)"]
  BM25 --> RRF["Reciprocal Rank Fusion (k=60)"]
  BGE --> RRF
  RRF --> Top2["Top 2 Passages"]
```

Both tenant uploads (`Passage.bge_small_v15` via pgvector) and the shared library (`shared_bge_small_v15.f32`, `1,165 × 384`, SHA-256 verified, zero pickle) use hybrid BM25 + BGE RRF.

## 15. Deterministic Calculations

[calculations.py](../backend/app/services/calculations.py) matches exact activity/region/year/method/unit dimensions using `Decimal` arithmetic (unrounded until final display), attaches row-level provenance citations, distinguishes missing values from recorded zero, and stops on conflicting/incomplete inputs.

## 16. Grounded Generation and Verification

`verify_grounded_draft()` in [evidence.py](../backend/app/services/evidence.py) supports multi-sentence and multi-source verbatim replies with automatic citation remapping (`[S1]`, `[S2]`). Every sentence must carry a valid inline citation, preserve numbers/negations/conditions/obligations, and match normalized source text.

## 17. Model Evaluation Methodology

Strict separation between: (1) closed-book base vs Stage B, (2) 50-case paired application regression (`ml.evaluation.application`), (3) frozen 18-case shared-generator regression benchmark, and (4) blinded A/B human grading (`ml.evaluation.review` + Studio `BlindGrader`). Automated metrics, AI-assisted reviews, and human grades are stored separately.

## 18. Before/After Measured Results

| Benchmark | Earlier Baseline | Latest Verified Result |
|---|---:|---:|
| 50-case dev regression (answered / 40) | `3/40` (initial) → `4/40` → `24/40` | **`39/40`** (`48/50` status, `40/40` links, `0` gen calls) |
| 18-case shared-generator (gen reach) | `9/18` (BM25 only) | **`18/18`** (BM25 + BGE RRF) |
| 18-case Stage B valid citation syntax | `0/18` (base) | **`16/18` (`88.9%`)** (Stage B, `3.373 s` median vs `5.775 s` base) |
| 18-case accepted / adv. false positives | `0/18` / `0/6` | **`0/18` / `0/6`** (strict per-sentence verifier) |
| Automated test suite | `119` default passed (initial) | **`300 passed, 35 skipped`**, `alembic 0010 (head)` clean |

## 19. Failure Analysis

Aggregate failure categories on the frozen 18-case BGE run revealed why Stage B drafts were rejected: **`15/18` omitted inline citations on non-final sentences**, **`10/16` cited drafts altered negation/condition qualifiers**, **`2/16` had numeric drift**, and **`16/16` were non-verbatim paraphrases**. BGE cosine distances overlapped completely between `answered` (`0.1911–0.3078`) and `not_found` (`0.1989–0.3366`), proving why dense similarity alone cannot justify accepting claims or abstaining.

## 20. Security and Tenant Isolation

- Full mappings in [SECURITY.md](../SECURITY.md) (OWASP Web 2025, API Security 2023 `API1–API10`, LLM 2025 `LLM01–LLM10`) and [submission_security_checklist.md](submission_security_checklist.md).
- Live roles, composite tenant FKs, PostgreSQL RLS, `0700`/`0600` atomic SHA-256 adapter store, single-lock inference switching, prompt-injection/zero-width/PII filters (`13/13` direct, `5/5` indirect, `4/4` PII probes blocked), hardcoded demo password removed (`token_urlsafe(20)`), and dry-run retention purge CLI (`scripts/retention_purge.py`).

## 21. Dashboard and Training Studio

- **Dashboard ([page.tsx](../frontend/app/page.tsx)):** RLS-scoped document/version counts, conversations, `questions_today`, per-status breakdown, `generator_calls`, `avg`/`p95` latency, feedback, `published_models`, and illustrative cost estimate (`$0.41/1k`, unbilled).
- **Training Studio ([studio.tsx](../frontend/app/studio.tsx)):** Test question locking, draft generation, CSV/JSONL import, review, immutable snapshots, Colab/Kaggle handoff with T4 duration estimates, checkpoint/final registration, automatic blinded evaluation creation (`auto_eval.py`), `X / Y graded` progress, trust badges (`self_reported_import` vs `measured_local`), gated publish, `override_kind`, and rollback.

## 22. Model Version Lifecycle

```mermaid
flowchart LR
  Q["queued (local snapshot)"] --> E["exported (notebook handoff)"]
  E -->|Register report + safetensors| C["candidate (stored + auto-eval pending)"]
  C -->|Blinded human grade + gate pass| P["published (active_releases pointer)"]
  P -->|Rollback / replaced| C
  C -->|Retire or source delete| R["retired (evicted from MPS)"]
  Q -->|Cancel or source delete| X["cancelled"]
  E -->|Cancel or source delete| X
```

## 23. Performance and Scalability

Local `load_testing.benchmark` (24 Dec 2026, disposable Postgres, **192/192 passed, 0 failures**):
- `overview` (50 / 1,500 rows, 4 clients): `77.3 QPS` (p95 `65.5 ms`) / `81.97 QPS` (p95 `56.4 ms`).
- `search` (50 / 1,500 rows, 4 clients): `315.9 QPS` (p95 `13.6 ms`) / `30.19 QPS` (p95 `148.5 ms`).

First bottleneck: per-query lexical index rebuild. Production capacity plan targeting 1,000 tenants / 1M QPD / 200 peak QPS / 99.9% uptime is detailed in [SCALING.md](../SCALING.md).

## 24. Training and Serving Costs

- **Training cost:** Free interactive Google Colab T4 tier (`billing = free / unmeasured`).
- **Serving cost (illustrative planning estimate only, unbilled):** **`USD 0.21 – 0.61 per 1,000 requests`** assuming L4-class spot/reserved GPUs, ~50% utilization, and ~35–50% deterministic bypass (see [SCALING.md](../SCALING.md)).

## 25. Engineering Problems Encountered and Solutions

The chronological record of incidents, root causes, fixes, and verification results lives in [engineering-log.md](engineering-log.md) and [problems_and_ans.md](../problems_and_ans.md).

## 26. Alternatives Considered

- **Training from scratch** — Rejected (cost/data prohibitive; LoRA adaptation on Qwen2.5-1.5B-Instruct matches assignment guidance).
- **One full model copy per tenant** — Rejected (VRAM/storage explosion; replaced by shared base + LRU-evicted LoRA adapters).
- **LLM arithmetic** — Rejected (hallucination risk; replaced by deterministic `Decimal` calculator).
- **Tightening BGE `max_distance` on 18 cases** — Rejected (overfitting risk due to overlapping distance distributions).

## 27. Known Limitations

- Independent human grades (`50 API pairs and 54 three-arm responses awaiting review) remain unfilled.
- Stage B SFT emits citations only on final sentences in `15/18` multi-sentence drafts.
- Local inference is serialized per process (1 request in flight on Apple MPS).
- Production gaps: TLS/HSTS, OIDC/SSO/MFA, token revocation, shared rate limits, antivirus/sandboxed parsers, CI CVE scanning, physical blob purge/crypto-shredding, and ingestion-time lexical indexing.

## 28. Production Roadmap

1. Move lexical indexing to ingestion + tenant-partitioned search index.
2. Add TLS, OIDC/SSO, MFA, Redis rate limits, OpenTelemetry, and CI CVE/SBOM scanning.
3. Add batched multi-tenant GPU serving (e.g., vLLM LoRA) with circuit breakers.
4. Evaluate the trained v2 candidate on independently authored cases before any promotion.
5. Implement physical object-storage purge / crypto-shredding for deleted tenant sources.

## 29. Reproduction Instructions

See [README.md](../README.md):
```sh
make backend                                           # API + worker + Postgres
npm --prefix frontend ci
npm --prefix frontend run dev                          # Next.js UI on 127.0.0.1:3000
uv run --locked ruff check . && uv run --locked ruff format --check .
uv run --locked pytest -q                              # 300 passed, 35 skipped
uv run --locked python -m load_testing.benchmark       # 192/192 synthetic load test
```

## 30. AI Assistance Disclosure

See [AI_USAGE.md](../AI_USAGE.md) for full disclosure of AI coding assistance and pending human sign-off checklist.

## Integration review addendum

The local comparison runner releases its database connection during model generation. A five-minute lease and an attempt number prevent a replaced worker from changing the new result. The UI polls for progress. An administrator must retry an interrupted comparison. The three-attempt limit applies per job. Automatic evaluation combines locked manual labels and frozen test rows. The controlled comparison uses single-turn evidence. The separate 50-case application benchmark covers routing and calculations.

The [citation experiment](evaluation.md) produced no accepted raw generated answers on the 18-case regression. One experimental reply could be repaired with exact evidence. Citation repair remains outside live chat. The [SFT v2 experiment](sft_v2_plan.md) ran for 38 updates on Colab T4. Validation answer loss decreased from 0.5699 to 0.4688. The separate three-way comparison recorded 0/12 strictly supported raw v2 drafts. [AI-assisted assessment](evaluation.md#priority-5--ai-assisted-development-review) gave v2 9/18 across all three criteria. See the [current compliance audit](final_submission_audit.md). Independent grades and authorized artifact delivery remain outstanding.

## Final Submission Audit Addendum (Priorities 7–9B, 24 December 2026)

See [final_submission_audit.md](final_submission_audit.md) for the complete requirement-by-requirement verification and manual checklist.

- **Priority 7:** Labeled Studio reservations, per-category scoring, shared pre-retrieval guard, synthetic leakage markers, `auto_local` precedence over manual imports, and fresh 12-case synthetic generator challenge (`0/8` base, `2/8` V1, `0/8` V2 raw strict positive passes; `0/4` two-record; `0/4` literal `NOT_FOUND`).
- **Priority 8A:** Deterministic SHA-256 grouped `train`/`validation`/`test` splitting, Union-Find leakage prevention across versions/near-duplicates/shared quotes, `negative`/`missing_info`/`clarification` behavior examples, preserved manual reservations, honest `insufficient` blocking (`409`), and frozen checksums/lineage.
- **Priority 8B:** Tenant/dataset quotas, heuristic token/time/VRAM estimates with explicit assumptions, durable manual GPU handoff & failure recovery (`POST /runs/{id}/failure`), verified shared-parent adapter lineage (`fresh_base`/`shared_sft`/`shared_cpt`), and updated [04_tenant_adapter.ipynb](../ml/notebooks/04_tenant_adapter.ipynb) (`7276eb7e...20bd`, static-only, switches `False`).
- **Priority 9A:** Migration `0009` structured feedback categories/corrections, RLS-protected `feedback_reviews` queue, poisoning/reserved/deleted-source blocking, and pending-only draft conversion with local provenance stripped from exports.
- **Priority 9B + Audit Fix:** Migration `0010` scalar-only `chat_usage_events` (`implicit_returning=False`), SQL-aggregated `GET /api/analytics/admin` with date filters/pagination/RLS, responsive zero-dependency admin dashboard, and unified `record_usage()` fixing missing telemetry on standalone `POST /api/chat`.
- **Final verification.** See [current checks](final_submission_audit.md) for integration, browser, schema, dependency and evaluation results.

## Priority 11–12 Addendum — SFT V3/V4 Ablations & Hosted `shared_sft` Run (24 December 2026)

- **Controlled generator ablation ([sft_v3_readiness.md](sft_v3_readiness.md)):** Forensics showed SFT V2 was severely under-trained (`38` updates; `11/12` challenge outputs identical to Base). SFT V3 (`241` updates, `lr=5e-5`, `3` epochs, inline tags, `100%` verifier-checked prose) lifted single-record strict grounded accuracy to **`10/10`** (`6/6` `indirect`, `4/4` `single`) at `0.70–0.77s` median latency, but token-weighted loss starved 3-token `NOT_FOUND` (`1.8%` of val tokens), yielding `5/10` negative guard leaks. Equal per-example **SFT V4** (`loss / len(group)`) dropped val loss **`0.1204 → 0.0752`** (`near_match` **`1.790 → 0.155`**, **11.5×**), lifted `two_records` citation labels to **`5/6`**, held **`10/10`** single-record, and cut guard leaks **`5/10 → 3/10`**. Both V3 and V4 remain **blocked from promotion** by the `0/10` negative safety gate.
- **Hosted `shared_sft` tenant notebook verified:** Run `dd157eae-5643-4c39-86c0-87136d1a85e7` executed updated [04_tenant_adapter.ipynb](../ml/notebooks/04_tenant_adapter.ipynb) (`7276eb7e...20bd`) on free Colab Tesla T4 (`18.1s`, `2.002 GiB`, loss `0.1326 → 0.0754`, `parent_adapter_sha256: a5582a97...a2410`), registered in Training Studio (`Lineage Intact`), and completed the automatic offline **`4/4` local comparison** (`2` manual reserved + `2` frozen auto-test, `Ready for blinded review`).
- **Export integrity bug fixed:** Replaced `JSON.stringify(result)` with raw `await res.blob()` in [studio.tsx](../frontend/app/studio.tsx) so JS cannot strip `.0` from Python floats (`54.0 → 54`) and invalidate canonical SHA-256 digests.
