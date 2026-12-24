# ESG Knowledge Copilot — Final Project Report

**Date:** 24 December 2026
**Status:** Working local prototype; **model promotion blocked** pending independent human grading and an unseen blind evaluation panel.
**Reference brief:** `PS_Assignment_Enterprise_Domain_Foundation_Model_Knowledge_Copilot.docx` (`c710f845...435a`) & `PS_Assignment_Ref_Files.zip` (`1baa39ed...238c`, 9/9 members verified).

---

## 1. Executive Summary

ESG Knowledge Copilot is a multi-tenant enterprise prototype for answering sustainability, emissions, and governance questions with verifiable citations and exact calculations. The architecture enforces three independent guarantees:

1. **Authorization before retrieval:** Live RBAC and PostgreSQL 17 Row-Level Security (RLS) restrict every query to the caller's tenant and group (`staff` vs `finance`).
2. **Deterministic arithmetic:** Exact `Decimal` calculations (`prec=80`, `ROUND_HALF_UP`) handle unit conversions, emission factors, totals, and percentage changes—never delegating math to an LLM.
3. **Fail-closed grounding:** A post-generation verifier enforces verbatim sentence support, inline `[S1]`/`[S2]` tags, numbers, units, currencies, 4-digit years, named sites, proper-noun entity modifiers, roles, negations, qualifiers, and causality before any response reaches the user.

**Key measured outcomes (kept strictly separate by track):**
- **50-case paired API regression** (`application-20261224T125214669655Z`): **`39/40`** answerable answered, **`48/50`** expected statuses, **`59/59`** valid source links, **`0`** generator calls (tests deterministic routing, retrieval, calculations, and citations only).
- **Fresh 60-case synthetic `benchmark-v2` development split** (`30` app / `26` generator, `0` overlaps vs `3,142` existing rows, `ai_authored_synthetic`):
  - Application status match improved **`7/30 → 13/30 → 23/30` (`76.7%`)** (`25/25` valid links, `13/30` generator coverage, one served SFT V1 reply).
  - Zero-training prompt ablation (`FORMAT_LINE`, `SYSTEM` unchanged, **weights unchanged**) raised raw evidence and citation matches on `bv2_dev` across all 3 arms: **Base `0/16 → 1/16`** (`NOT_FOUND 0/10 → 10/10`), **SFT V1 `1/16 → 3/16`** (`NOT_FOUND 0/10 → 9/10`), **SFT V4 `7/16 → 13/16`** (`multi_document` **`1/8 → 8/8`** raw, **7/8** after verification, `NOT_FOUND 3/10 → 10/10`, **`0/30` guard leaks**).
- **One-shot sealed `benchmark-v2` holdout (historical, NOT rerun):** Gen V4 **`7/14`** raw positive, **`4/10`** `NOT_FOUND`, **`1/10`** missing-evidence guard leak; App **`11/30`** (`5/7` `multi_document`, `28/28` links, `15/30` gen coverage, `model: 0`). Later fixes were validated on development sets and unit controls only.
- **Human review:** Developer completed blinded grading on **104** Priority 4 responses (`48/50` API pairs, `11/18` SFT V1 generator). Independent human grading is **deferred (`Pending`, no reviewer available)**.

---

## 2. Problem Statement

Enterprise sustainability teams answer recurring audit and reporting questions across heterogeneous PDFs, Word policies, spreadsheets, and internal memos:
- **Hallucination & stale data:** General LLMs invent emission factors, blend dates across documents, or treat missing readings as zero.
- **Access boundaries:** Finance carbon-budget memos must never leak to staff analysts or other tenants, including through embeddings, caches, feedback queues, or model weights.
- **Traceability:** Every factual claim needs a filename, version/checksum, page/sheet/row locator, exact quote, and authenticated preview link.
- **Safe adaptation:** Organizations want tenant-specific adapters without exposing private data to external clouds, leaking evaluation cases into training, or silently promoting unverified models.

---

## 3. System Architecture

The API and ingestion worker share a Python 3.12 package and PostgreSQL 17 with `pgvector`. Model training runs exclusively in manually operated interactive free Google Colab or Kaggle GPU notebooks; local serving runs offline on Apple Silicon MPS.

```mermaid
flowchart LR
  Browser["Next.js Web UI"] -->|HttpOnly SameSite=Strict Cookie| Proxy["Next.js Allowlist Proxy"]
  Proxy -->|Bearer JWT| API["FastAPI Backend (49 OpenAPI paths)"]
  API -->|Live RBAC + RLS| DB[(PostgreSQL 17 + pgvector)]
  DB -->|SKIP LOCKED Lease| Worker["Ingestion Worker"]
  Worker -->|Masked Passages + BGE Vectors| DB
  API -->|BM25 + BGE RRF| Ret["Retriever"]
  API -->|Exact Dimensions| Calc["Decimal Calculator"]
  API -->|Bounded LRU + Single Lock| AM["AdapterManager (Qwen 1.5B + LoRA)"]
  AM -->|SHA-256 Verified| Store["data/tenant_adapters/"]
  Ret -->|Eligible Evidence| AM
  AM --> Verify["Per-Sentence Evidence Verifier"]
  Calc -->|Checked Units & Factors| Out["Checked Response"]
  Verify --> Out
  Out -->|JSON / SSE| Browser
```

```mermaid
flowchart LR
  Q["queued (local snapshot)"] --> E["exported (Colab/Kaggle handoff)"]
  E -->|Register report + safetensors| C["candidate (stored + auto-eval)"]
  C -->|Blinded human grade + gate pass| P["published (active_releases)"]
  P -->|Rollback / replaced| C
  C -->|Retire / source delete| R["retired (evicted from MPS)"]
  Q -->|Cancel / source delete| X["cancelled"]
  E -->|Cancel / source delete| X
```

- **Frontend:** Next.js 16.4.6 (`tsc --noEmit`, production build) communicating through an explicit allowlist proxy (`frontend/app/api/[...path]/route.ts`) with `HttpOnly; SameSite=Strict` cookies and origin/header CSRF checks.
- **Persistence:** Alembic migrations `0001`–`0010` at `head` with zero drift (`0007` soft deletion, `0008` durable eval jobs, `0009` `feedback_reviews`, `0010` scalar-only `chat_usage_events`).
- **API hardening:** Bounded SQLAlchemy pool (`pool_size=5`, `max_overflow=10`, `pool_timeout=10`, `db_statement_timeout_ms=10_000`), HTTP `504` on DB timeouts, `X-Content-Type-Options: nosniff`, `Referrer-Policy: no-referrer`, least-privilege `/health/ready`, and content-free structured JSON logs (`<unmatched>` route masking).

---

## 4. Document Ingestion & Data Hygiene

Supported formats: **PDF, DOCX, XLSX, CSV, TXT, and Markdown** up to 12 MiB.
- **Provenance & versioning:** Original bytes hashed with SHA-256; dataset advisory locks serialize duplicate detection (`200` on identical bytes) and append-only version numbers (`202` on new uploads).
- **Worker reliability:** `SKIP LOCKED` 5-minute leases, up to 3 attempts, terminal parser errors vs retryable transient failures (`max_attempts_exceeded`), stale-lease protection, and atomic commit of passages + status + audit event.
- **Safety screening:** `clean_text()` strips zero-width characters, masks secrets/emails/phones/names, excludes contact tables, and **quarantines entire sections containing prompt-injection phrases** (verified on `benchmark-v2` dev where an unheaded safety bulletin with an embedded injection stays `cleaned_len=0`).
- **Starter corpus separation:** Seven assignment starter files yielded `87` tenant passages (Finance memo isolated); two reference files were reserved; **zero customer starter files enter shared training**.

---

## 5. Continued Pretraining (Stage A CPT)

Shared domain adaptation trained on a free **Colab Tesla T4** using Qwen/Qwen2.5-1.5B-Instruct (`989aa798...a306`, 4-bit NF4 QLoRA, `r=8`, `alpha=16`, `q_proj`/`v_proj`, **`1,089,536` trainable parameters = `0.0705%`**).
- **Dataset (`521d39b01a6bc145`):** `2,714` candidates filtered (removing templates, unsafe/noisy chunks, 20-word overlaps, and excess EU text) to **`1,165` train / `290` validation** passages across 24 public-domain/authorized ESG sources (see [KNOWLEDGE_BASE.md](../KNOWLEDGE_BASE.md)).
- **Measured result (`esg-cpt-20261222-192632`):** `146` updates in `301.4s`, peak VRAM `3.17 GiB`. Token-weighted validation loss **`2.5951 → 2.5149`** (`-3.09%`); perplexity **`13.3984 → 12.3660`** (`-7.71%`). Reload matched exactly on `37,423` targets.

---

## 6. Supervised Fine-Tuning (Stage B V1–V4 & Tenant Run B)

All training ran interactively on free **Colab Tesla T4** GPUs (zero local training; weights stored outside Git).

| Run | Data / Config | Updates / Time / VRAM | Val Loss (Before → After) | Single (`10`) | Multi Raw (`10`) | Notes |
|---|---|---:|---:|---:|---:|---|
| SFT V1 (`d747c663...`) | `2,077` train / `247` val (`92.4%` workbook targets) | `260` / `847.7s` / `3.02 GiB` | `1.3815 → 0.5661` | — | — | Live default adapter; paraphrased prose |
| SFT V2 (`027bd65c...`) | `297` train / `46` val | `38` / `92.7s` / `2.86 GiB` | `0.5699 → 0.4688` | `0/10` | `0/10` | Over-copied base |
| SFT V3 (`5ea3e98b...`) | Token-weighted, `lr=5e-5`, `3 ep` | `241` / `419.1s` / `2.20 GiB` | `0.5745 → 0.1204` | **`10/10`** | `0/10` | `5/10` orig. guard leaks (`0/10` revised) |
| SFT V4 (`5ea3e98b...`) | Equal per-example loss, `lr=5e-5`, `3 ep` | `241` / `444.9s` / `2.20 GiB` | `0.5745 → 0.0752` | **`10/10`** | `0/10` | `near_match` loss `1.790 → 0.155`; `3/10` orig. leaks (`0/10` revised) |
| Tenant `fresh_base` (`068f71ec...`) | `12` synthetic *Nova Plant* QA | `12` / `30.58s` | `0.3313 → 0.3685` | N/A | N/A | Verified step-10 runtime restart recovery |
| Tenant Run B (`dd157eae...`) | `8` synthetic QA, **`shared_sft`** parent, NB04 `7276eb7e...` | `8` / `18.1s` / `2.002 GiB` | `0.1326 → 0.0754` | N/A | N/A | `Lineage Intact`; **cross-session resume NOT yet re-tested** |

**Prompt comparison without retraining ([prompt_ablation.py](../ml/evaluation/prompt_ablation.py)):**
Keeping `SYSTEM` **identical** (in-distribution for LoRA) and appending one trailing user `FORMAT_LINE` (`"Format: Quote each supporting sentence verbatim followed immediately by [S1] or [S2]. If unsupported, reply exactly: NOT_FOUND"`) increased raw support matches across 112 model responses to 56 development questions (`V1`/`V4` × `bv2_dev`/`archived_dev`):
- Raw positive: **`21/72 → 36/72` (`+71%`)** · Raw `multi_doc`: **`1/36 → 16/36`** (zero repair needed)
- Exact `NOT_FOUND`: **`3/40 → 32/40` (`10.7×`)** · Raw negative accept: **`8/40 → 3/40`** · Guard leaks: **`0/40`** (after `_ENTITY_MODIFIER` fix).
- **Rejected variants:** modifying `SYSTEM` (`single_doc 5/5 → 0/5`), `Part 1:/Part 2:` (`multi_doc 8/8 → 1/8`), and omitting the `NOT_FOUND` rule (`0/10` abstentions, `4/10` raw neg accept).

---

## 7. RAG, Deterministic Calculations & Grounded Verification

- **Hybrid retrieval:** Zero-cache exact `search_sources()` BM25 (possessive-normalized, mathematically identical to `Index`) fused via Reciprocal Rank Fusion (`k=60`) with exact cosine scan over RLS-protected 384-d `BAAI/bge-small-en-v1.5` vectors (`<= 0.35`). Bare Title-Case headings are excluded via `is_bare_heading()` (noun `Log` excluded from predicate verbs).
- **Multi-clause retrieval:** `split_clauses()` runs per-clause number/framework eligibility checks, deduplicates passages, and aligns Clause 1 → `[S1]` and Clause 2 → `[S2]` across distinct files.
- **Routing & calculations:** Multi-clause prompts bypass single-row `numeric_intent()`. Factor-intensity phrases (`kg CO2e per kWh`) bypass activity-unit rejection. Blank CSV cells return `not_found` (never `0`). When no structured CSV rows exist, `_prose_factor_fallback_eligible()` allows typed `prose_grid_factor()` lookups while preserving `needs_clarification` for ambiguous requests.
- **Grounded verification ([evidence.py](../backend/app/services/evidence.py), [answer_checks.py](../backend/app/services/answer_checks.py)):** Checks verbatim sentences, inline tags, numbers, explicit currency/unit/4-digit-year mismatches, causal and exclusion polarity, `_NEG_COND_RE` qualifier truncation (`estimated`, `unverified`, `provisional`, `pending`, `until`, `because`), `_NAMED_SITE`, `_LOCATION`, `_ENTITY_MODIFIER` (`"the <ProperNoun> <noun>"`), and actor/role binding (`approve`, `sign-off`, `review`, `verify`, `build`, `construct`, `install`). `assess_claim_support()` separates citation syntax from verbatim grounding and question alignment.
- **Chat vs Studio parity (intentional):** Both share `messages()` (`FORMAT_LINE`), `generate_checked()`, and `verify_answer()`. Chat skips undated prose containing 4-digit years and returns `partial` on rejected single-clause drafts (preserving [test_postgres.py](../backend/tests/test_postgres.py) invariants); Studio evaluates undated prose, marks rejected drafts `not_found`, and revalidates quotes atomically in `_commit()`.

---

## 8. Tenant Isolation, RBAC/RLS & Security Controls

- **Database isolation:** Transaction-local `identify(db, actor)` binds PostgreSQL RLS policies for `esg_api` (cannot read raw file bytes, modify audit logs, or alter permissions). Composite foreign keys prevent cross-tenant joins across `datasets`, `source_files`, `passages`, `conversations`, `chat_turns`, `feedback_reviews`, and `chat_usage_events`.
- **Feedback & analytics privacy:** `feedback_reviews` (`0009`) anchors mixed-source turns to `finance` over `staff`, strips `owner_id` from admin APIs, and converts accepted items only into **`pending`** drafts (no auto-training). `chat_usage_events` (`0010`) stores scalar telemetry only (zero prompt/answer/source text).
- **Multi-adapter serving:** Immutable SHA-256 adapter store (`data/tenant_adapters/`), bounded LRU (`max_loaded_adapters=4`), single-lock MPS serialization, explicit eviction on rollback/retire/cancel/delete.
- **Hygiene:** Local dependency scans previously recorded `0` known vulnerabilities across Python/frontend lockfiles (re-verify Colab separately); `209` tracked files contain `0` private artifacts, `0` secrets, and `0` `/Users/` paths. See [SECURITY.md](../SECURITY.md).

---

## 9. Evaluation Summary

| Track / Benchmark | Key Measured Metrics | What It Actually Measures |
|---|---|---|
| 50-case paired API (`application-20261224T125214669655Z`) | `39/40` answered, `48/50` status, `59/59` valid links, `0` gen calls, `0` answer, status or ordered evidence differences | Routing, deterministic calc, retrieval, citation links (NOT model quality) |
| Archived `replay_guard` (V3 & V4, `30` cases/arm) | `20/20` controls, `10/10` single, `3/10` multi repair, **`0/10` neg leaks** | Guard & opt-in repair regression on previously inspected drafts |
| `benchmark-v2` dev gen (`gen-development-20261224-125313`, `n=26`) | Base **`2/16`** (`10/10` `NOT_FOUND`); V1 **`3/16`** (`9/10` `NOT_FOUND`); **V4 `13/16` (`8/8` multi, `10/10` `NOT_FOUND`, `0/10` leaks)** | Raw generator accuracy on unseen synthetic dev split with `FORMAT_LINE` |
| `benchmark-v2` dev app (`app-development-20261224-125235`, `n=30`) | **`23/30`** (`+16` vs `7/30` baseline), `25/25` links, 13/30 generator calls, p95 2.592 s | End-to-end app (`shared_model: 1, extractive_only: 5, fallback_extractive: 10, guard: 12, calculator: 2`) |
| `benchmark-v2` holdout (**historical, ONE-SHOT, NOT rerun**) | Gen V4 `7/14` raw, `4/10` `NOT_FOUND`, **`1/10` leak**; App `11/30` (`5/7` multi, `28/28` links, `15/30` gen, `model: 0`) | Pre-fix sealed snapshot (must NOT be tuned against or rerun) |
| Developer blind review (`104` Priority 4 cards) | API `48/50`; Gen: Base `4/18`, **SFT V1 `11/18`**, SFT V2 `3/18` (`28/54` correct-but-unsupported) | Non-independent human review (developer had prior context) |
| Independent human review | **Deferred (`Pending`)** — no external reviewer available | Required before any model promotion |

---

## 10. Performance & Scaling ([SCALING.md](../SCALING.md))

3-run median local in-process HTTP benchmarks (`in_process_no_inference`, `0` failures, peak RSS `201.0 MiB`):
- **`50`-row search `c=4`:** `317.87 → 329.10 QPS` (`p50 11.9 ms`, `p95 14.3 ms`).
- **`1,500`-row search `c=4`:** **`93.60 → 130.36 QPS`** (`+39.3%`, `p50 37.7 → 26.5 ms`, `p95 66.6 → 53.9 ms`) via zero-cache exact `search_sources()`.
- **`3,000`-row isolated check (`207.0 MiB` RSS):** search `c=4` `69.28 QPS` (`p95 79.3 ms`), **flagging `overview` `c=4` at `434.4 ms`** (`activity(turns): 375.09 ms` under `current_sources` RLS query plan).
- Production capacity (`200` peak QPS across `1k` tenants / `1M` docs with live GPU serving, network streaming, and TLS) remains **unverified**.

---

## 11. Engineering Trade-offs

- **Exact `Decimal` + fail-closed guards vs recall:** Strict verbatim checking rejects harmless paraphrases (`unsupported_paraphrase`) and preserves `partial` on rejected single-clause model drafts, trading headline answer rate for zero fabricated claims.
- **Section-level injection quarantine:** Excluding an entire unheaded section when an injection phrase appears protects against hidden instructions at the cost of recalling adjacent benign sentences (`BV2-DEV-004`/`012`).
- **Reverting single-clause auto-promotion (`120708: 25/30 → 121044: 23/30`):** Promoting rejected single-clause fallback excerpts to `answered` broke two existing [test_postgres.py](../backend/tests/test_postgres.py) invariants; reverted immediately to keep fallback honesty intact.
- **Zero-cache `search_sources()` vs cross-request caching:** Avoided any risk of cross-tenant cache leaks while still raising 1,500-row search throughput by `+39.3%`.
- **Manual Colab/Kaggle handoff vs cloud GPU scheduler:** Strictly honors the free interactive GPU policy at the cost of manual operator upload/download steps.

---

## 12. Honest Limitations

1. **No production-ready claim:** Prototype lacks TLS termination, OIDC/MFA, antivirus scanning, encrypted object storage, physical blob purge, distributed rate limiting, and sustained multi-node GPU load testing.
2. **Model behavior limits.** Ordering restored V4 reversed-input support from 5/16 to 13/16 on development questions. Four archived comparison prompts retained input-order sensitivity on ties. V4 still abstained incorrectly twice in five single-document cases.
3. **Unverified NB04 cross-session recovery:** Revised `shared_sft` Notebook 04 (`7276eb7e...`) ran 8 updates on T4 and produced a checkpoint, but cross-session resume after step 10 has only been verified on the earlier `fresh_base` notebook (`977276e2...`).
4. **Deferred independent grading:** No external reviewer was available; developer grades (`104` cards) cannot substitute for independent grading.
5. **AI-authored synthetic benchmarks:** `benchmark-v2` (`60` cases) is labeled `ai_authored_synthetic` (`human_reviewed: false`).
6. **`overview` RLS scaling:** `3,000`-row `overview` latency (`434.4 ms`) requires `EXPLAIN ANALYZE` + indexing without weakening RLS.

---

## 13. Roadmap

- **Mandatory before release / submission:** Independent human review on a **fresh unseen panel** (do not reuse `benchmark-v2` holdout), fix `overview` RLS plan at `3,000+` rows, developer sign-off of [AI_USAGE.md](../AI_USAGE.md), commit/push review, and authorized private artifact handoff.
- **Manual Colab GPU tasks:** (a) Cross-session resume verification (`>10` updates) on revised `04_tenant_adapter.ipynb`; (b) future SFT V5 experiment with broader negative, reversed-order, and multi-document training data (and `FORMAT_LINE` aligned in training prompts).
- **Optional enhancements:** DPO/RLHF preference tuning from reviewed feedback, on-premises installer packaging, external PDF export and recorded video walkthrough ([demo_walkthrough.md](demo_walkthrough.md)).

---
*Navigation:* [README](../README.md) · [Architecture](../ARCHITECTURE.md) · [Compliance Matrix](assignment_compliance_matrix.md) · [Verification Audit](final_submission_audit.md) · [Evaluation Record](evaluation.md) · [Delivery Manifest](artifact_delivery_manifest.md) · [AI Disclosure](../AI_USAGE.md)
