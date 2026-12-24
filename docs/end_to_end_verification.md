# End-to-End Acceptance Verification

> Earlier assessment. The [Priority 6 assignment audit](priority_6_audit.md) supersedes the status and counts below.

**Date:** 24 December 2026
**Environment:** Loopback PostgreSQL 17 + pgvector (`0008 (head)`), FastAPI, Next.js 16.4.6, offline Apple Silicon MPS (`Qwen/Qwen2.5-1.5B-Instruct` + `BAAI/bge-small-en-v1.5`).
**No model training ran locally. No existing user workspace or live releases were modified.**

## 1. Real Offline 3-Way Tenant Inference (Real MPS, Disposable Store)

Verified with the authorized synthetic Colab T4 tenant adapter (`run_id`: `068f71ec-48fa-4618-8f77-1e75e43c3932`, `adapter_model.safetensors` SHA-256 `4284d21c62aa4d6fc663ae92c041265ed62137c9862d3a4265bcd9942143d800`, `adapter_config.json` SHA-256 `a9b1c0f1a6a80b5197c1b836d11e1097b2f872a24869c023f8a2d9423ebb49ad`):

| Arm | Measured Latency | Runtime Identity | `layer0.q_proj.lora_B` Norm | Status |
|---|---:|---|---:|---|
| Base (no adapter) | `9.35 s` (incl. cold load) | adapter disabled | — | PASS |
| Shared Stage B SFT | `0.74 s` (warm) | `shared_sft` | `0.153205` | PASS |
| Tenant Colab T4 | `0.80 s` (warm) | `t_50f89ba7fcf86659f4a18228` | `0.017678` | PASS |

- `active_adapter` matched the expected tenant PEFT name exactly.
- `evict(run_id='068f71ec-48fa-4618-8f77-1e75e43c3932')` removed the tenant adapter cleanly: `['shared_sft', 't_50f89ba7fcf86659f4a18228'] → ['shared_sft']`.
- Distinct model weights and distinct wording confirmed across base, shared, and tenant arms.

## 2. Full Automated Acceptance Suite (Synthetic Disposable Postgres + Real BGE + Real MPS)

Executed:
```sh
ESG_TEST_WEB=1 ESG_TEST_BGE=1 ESG_TEST_POSTGRES=1 ESG_TEST_MPS=1 uv run --offline --locked --group inference pytest -q --tb=short
```
**Measured result:** **`253 passed, 1 skipped in 79.07s`** (`test_web` skipped because live preview services occupy ports `3000`/`8000`).

| Customer Journey Area | Mode | Verified By |
|---|---|---|
| Login, RBAC, tenant & group isolation, RLS | Synthetic Postgres | `test_postgres.py`, `test_api.py` |
| Ingestion (PDF/DOCX/XLSX/CSV/TXT/MD), dedup, masking, versions | Synthetic Postgres | `test_ingestion.py`, `test_text_cleaner.py`, `test_postgres.py` |
| Hybrid BM25 + BGE vector retrieval (tenant + shared) | Real BGE + Postgres | `test_shared_vectors.py`, `test_postgres.py` |
| Deterministic `Decimal` calculations & row provenance | Synthetic Postgres | `test_calculations.py`, `test_grounding.py` |
| Follow-ups, saved threads, feedback, `not_found`/`refused`/`clarification` | Synthetic Postgres | `test_conversations.py`, `test_facts.py`, `test_relations.py` |
| Multi-sentence verifier & exact-span `repair_citations()` | Synthetic unit | `test_evidence_verifier.py` |
| Studio reserve/generate/import/review/snapshot/registration | Synthetic Postgres | `test_studio.py` |
| Durable short-tx auto-eval, heartbeat/lease, retry, cancel | Synthetic Postgres | `test_durable_eval.py`, `test_auto_eval_gates.py` |
| Release gate, `enforce_baseline`, publish, rollback, deletion cascade | Synthetic Postgres | `test_releases.py`, `test_auto_eval_gates.py` |
| Two-tenant LoRA storage, concurrency lock, LRU eviction, fallback | Synthetic + Real MPS | `test_tenant_adapters.py` + Section 1 above |
| Local preview inference (`LocalGenerator.model` fix) | Real MPS + Postgres | `test_postgres.py::test_local_preview` |
| Frontend TypeScript + production build | Static/build | `npm --prefix frontend run check && build` (Next.js 16.4.6) |

## 3. Known Limitations (Honest)

- Full visual coverage at 1440, 1024, 768, 390 and 360 px, including cancellation and retry controls, remains open.
- Independent human grades (`0/100` on 50-case, `0/36` on 18-case) remain unfilled.
- SFT v2 has since completed on Colab T4. See the [updated tests and evaluation](priority_6_audit.md#what-the-measurements-establish).

## 4. Reproduction

```sh
# 1. Default checks
uv run --locked ruff check . && uv run --locked ruff format --check . && uv run --locked pytest -q
# 2. Full offline Postgres + BGE + MPS suite (leave 3198/8000 free to include test_web)
ESG_TEST_WEB=1 ESG_TEST_BGE=1 ESG_TEST_POSTGRES=1 ESG_TEST_MPS=1 uv run --offline --locked --group inference pytest -q --tb=short
# 3. Frontend type-check & production build
npm --prefix frontend run check && npm --prefix frontend run build
```

## 5. Follow-up run

The full command above passed 254 tests including Chrome in 240.68 seconds. The browser fixture uses synthetic artifacts. Its success does not establish domain accuracy or full visual coverage.
