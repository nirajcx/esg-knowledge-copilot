# ESG Knowledge Copilot — Technical Interview Preparation (65 Q&As)

Grounded in the actual repository implementation as of 24 December 2026.

## A. Architecture & Product Design (1–10)
1. **Why did you separate retrieval, calculation, and language generation?** They fail differently: LLMs hallucinate numbers and citations, so code owns access/math while the model handles grounded prose.
2. **Why FastAPI + PostgreSQL 17 + Next.js?** FastAPI gives typed OpenAPI contracts; PostgreSQL gives ACID transactions, RLS, and pgvector in one database; Next.js proxies API traffic with HttpOnly cookies.
3. **Why use a Next.js BFF proxy (`frontend/app/api/[...path]/route.ts`)?** It keeps JWTs out of `localStorage`/JS (`HttpOnly; SameSite=Strict`), enforces origin + `X-ESG-Client` CSRF checks, and allowlists explicit routes/sizes.
4. **Why separate the ingestion worker from the API?** Heavy PDF/DOCX/XLSX parsing and embedding run asynchronously via `SKIP LOCKED` 5-minute leases without blocking HTTP requests.
5. **How do you prevent duplicate uploads on retry?** A dataset-scoped PostgreSQL advisory lock serializes SHA-256 digest lookup and append-only version allocation.
6. **Why store file bytes in PostgreSQL for the laptop demo?** Under the 12 MiB cap, atomic storage + queue state in one transaction avoids orphan blobs; production moves bytes to encrypted object storage.
7. **What happens if a worker crashes mid-ingestion?** The 5-minute lease expires, another attempt picks up the row (max 3 attempts), and stale workers cannot overwrite newer leases.
8. **Why return `partial` instead of guessing?** A valid citation link proves identity, not full claim coverage; honest partial excerpts preserve trust.
9. **What is the difference between `mode` and `serving_mode`?** `mode` is the high-level pipeline (`calculator`, `extractive`, `model`, `guard`); `serving_mode` reports the exact model backend (`tenant_adapter`, `shared_model`, `fallback_extractive`, etc.).
10. **What are the biggest trade-offs in your laptop architecture?** Single-process serialized MPS inference, per-request lexical index rebuild, in-memory rate limits, and soft deletion without physical blob purge.

## B. Model Selection, QLoRA, CPT vs SFT vs RAG (11–20)
11. **Why `Qwen/Qwen2.5-1.5B-Instruct` instead of training from scratch?** Training from zero requires massive data/GPUs; 1.5B fits free 15 GB Colab T4 GPUs in 4-bit NF4 for repeatable experimentation.
12. **Why QLoRA (`r=8`, `alpha=16`, `q_proj`/`v_proj`)?** Trains only `1,089,536` params (`0.0705%`, `4.37 MB` safetensors), enabling cheap per-tenant storage and single-base multi-adapter serving.
13. **Why both CPT (Stage A) and SFT (Stage B)?** CPT teaches domain vocabulary/prose (perplexity `13.3984 → 12.3660`); SFT teaches QA format and `[S1]`/`[S2]` citations (answer loss `1.3815 → 0.5661`).
14. **Why keep RAG if the model is fine-tuned?** Models forget exact figures, cannot enforce live RLS permissions, and cannot answer newly uploaded docs without retraining.
15. **Did CPT or SFT improve complete API answers?** No direct gain was measured on the 50-case dev set (deterministic paths hit `39/40`). On the 18-case regression benchmark, Stage B jumped valid citation syntax from `0/18` to `16/18`.
16. **Why did Stage B have workbook skew?** Workbook examples accounted for `92.4%` of validation targets; aggregate loss must be read alongside subgroup losses (behavior loss rose `3.855 → 3.884`).
17. **What is the difference between perplexity and answer accuracy?** Perplexity measures next-token probability on validation text; it does not prove factual grounding or refusal quality.
18. **Why pin base model revision SHA (`989aa798...`)?** Guarantees identical tokenizer, weights, and LoRA tensor alignment across Colab training and Apple MPS inference.
19. **Why freeze Stage B before tenant runs?** Fresh tenant adapters start from the pinned base (`04_tenant_adapter.ipynb`) so one customer's weights never contaminate another or the shared model.
20. **Why never train on Mac CPU/MPS locally?** Project policy enforces free interactive Colab/Kaggle GPU notebooks for reproducibility and isolates GPU dependencies from the local app environment.

## C. Retrieval: BM25, BGE, RRF & Eligibility (21–30)
21. **Why combine BM25 and BGE (`BAAI/bge-small-en-v1.5`)?** BM25 excels on exact codes/units/acronyms; BGE captures paraphrases (`9/18 → 18/18` generator reach on the 18-case benchmark).
22. **Why Reciprocal Rank Fusion (`k=60`) instead of summing scores?** BM25 scores and cosine distances have incomparable scales; RRF fuses rank positions robustly.
23. **Why exact cosine scan instead of HNSW/IVFFlat?** At laptop scale, exact scans guarantee zero ANN post-filter permission leaks and zero missed neighbors.
24. **How do you store the shared BGE index safely?** As a checksum-verified, pickle-free IEEE-754 float32 binary (`shared_bge_small_v15.f32`, `1,165 × 384`, SHA-256 verified) outside Git.
25. **Why filter eligibility *before* the top-2 prompt cap?** Otherwise unsafe, table-row, or number-mismatched passages crowd out valid prose candidates before the model sees them.
26. **Why did you NOT lower BGE `max_distance` from `0.35` to `0.31`?** `answered` (`0.1911–0.3078`) and `not_found` (`0.1989–0.3366`) overlapped almost completely; tightening to drop 1 case would overfit the 18-case benchmark.
27. **What does the framework/standard filter in `eligible()` do?** Ensures queries naming `GRI`, `BRSR`, `CSRD`, `ESRS`, `TCFD`, `ISSB`, `CDP`, `SBTi`, `IPCC`, `GHG Protocol`, or `ISO ####` only retrieve passages mentioning that standard.
28. **How is the shared corpus kept separate from tenant data?** Separate `shared_library()` loader reading only the checksum-verified Stage A `domain_train.jsonl` partition (validation excluded), opt-in via `ESG_ENABLE_SHARED`.
29. **What is the #1 scaling bottleneck in retrieval today?** Rebuilding the BM25 index per request; at 4 clients and 1,500 rows, search p95 reached `148.5 ms` (`30.19 QPS`).
30. **How would you scale retrieval to 1M documents?** Move lexical indexing to ingestion, partition by tenant hash, use encrypted object storage, and publish index generations atomically.

## D. Hallucination Control, Deterministic Math & Verification (31–40)
31. **Why use `Decimal` in `calculations.py`?** Binary floats introduce rounding drift (`0.1 + 0.2`); `Decimal` preserves exact precision until final display.
32. **How do you distinguish missing activity from recorded zero?** Missing values trigger `CannotAnswer` / abstention; explicit `0` is a valid reading (percentage change from `0` is undefined).
33. **How does `verify_grounded_draft()` work?** Splits replies into sentences, requires valid inline `[Si]` tag on every sentence, checks numbers/negations/conditions/obligations, and matches normalized verbatim text before remapping citations.
34. **Why did `15/18` Stage B drafts fail `verify_grounded_draft()`?** Stage B emits multi-sentence replies where only the final sentence carries `[S1]`/`[S2]`, leaving earlier sentences uncited.
35. **Why not accept claims purely on high embedding similarity?** Near-match contradictions and flipped negations often score >0.8 cosine similarity.
36. **Why not use the same LLM to judge its own correctness?** Self-judging shares the generator's blind spots and inflates confidence without independent grounding.
37. **How does `verify_quotes()` protect against revoked access?** Immediately before delivery (and when reopening saved history), it re-queries PostgreSQL under live RLS and checks quote/coordinate/SHA-256 equality.
38. **Why buffer SSE tokens until verification passes?** Streaming an unchecked draft could leak unsupported numbers or private text before the guard catches it.
39. **How do follow-ups avoid compounding hallucinations?** `followups.py` carries forward structured calculation inputs (`Calculation`) rather than feeding previous generated prose back as facts.
40. **How do you handle `Vendor_Guidelines.pdf` style indirect prompt injection?** `text_cleaner.py` strips zero-width chars, drops sections with instruction/jailbreak patterns (`13/13` direct, `5/5` indirect blocked), and masks PII (`4/4` probes).

## E. Evaluation Integrity & Quality Gates (41–50)
41. **Why separate the 50-case dev set from the 18-case benchmark?** We inspected the 50 cases during rule development (`39/40` deterministic, `0` gen calls); it only guards regressions, not unseen model accuracy.
42. **Why is the 18-case run now also labeled a regression benchmark?** Because we inspected its aggregate failure categories; a truly untouched holdout must be authored independently before final release claims.
43. **Why track `generator_coverage`?** A run with `0` model calls can score `39/40` purely via deterministic helpers and falsely appear to prove the trained adapter works.
44. **What are hard vs overridable blockers?** Hard (`safety_or_support`, `citation`, `no_correct_cases`, `pii_leakage`, `cross_tenant_leakage`, `prompt_injection`, `source_integrity`) can *never* be overridden. Overridable (`regression`, `no_generator_coverage`) require >=20-char `override_reason` + `override_kind`.
45. **How does `auto_eval.py` prevent stale baselines?** Binds every candidate evaluation to the current `ActiveRelease.run_id` (`first_publication: true` if none); `publish()` rejects with `409` if the active release changed in between.
46. **How do you protect blinded human grading integrity?** `answer_key` and `records` are SQLAlchemy `deferred` columns never returned by `GET` endpoints; A/B order is randomized with `secrets.randbelow(2)`.
47. **Why label manual JSON evaluation uploads `self_reported: true`?** Supplied `generator_calls` and `link_checks` are self-reported by the uploader and must not be mistaken for server-measured execution evidence.
48. **What happens if a reviewer leaves one grade `null`?** `assess()` fails closed (`422`), rejecting incomplete or tampered packets.
49. **How does rollback stay safe?** Rollback requires a prior `publish` history entry for the exact `evaluation_id`, re-verifies source lineage and hard blockers, and evicts the replaced adapter from memory.
50. **What prevents auto-eval from creating duplicate jobs?** It checks for an existing row matching `(dataset_id, run_id, baseline_run_id)` under the dataset advisory lock.

## F. Tenant Isolation, RLS & Multi-Adapter Serving (51–58)
51. **How is defense-in-depth implemented for multi-tenancy?** Live DB account reload + explicit `visible_datasets`/`visible_files` filters + composite `(tenant_id, ...)` foreign keys + PostgreSQL RLS + single-lock adapter switching.
52. **What stops `esg_api` from reading file bytes or restoring deleted sources?** Column-level `GRANT`s exclude `content`/`password_hash` from `esg_api`, and RLS `admin_delete_source` enforces `WITH CHECK (status = 'deleted')`.
53. **How are tenant LoRA artifacts stored safely?** Outside Git and `frontend/public` in `data/tenant_adapters/<tenant>/<dataset>/<run>/<sha256>/` (`0700`/`0600`), atomic temp-dir write + `fsync` + `os.replace`, no symlinks, safetensors/JSON config only.
54. **Why hash tenant+dataset+run+sha256 for PEFT adapter names?** Prevents any adapter-name collision even if two tenants upload identical byte weights.
55. **How does `AdapterManager` bound memory?** Maintains an `OrderedDict` LRU cache (`max_loaded_adapters=4`) and calls `delete_adapter()` + `torch.mps.empty_cache()` on eviction.
56. **What happens when a tenant adapter is missing or corrupted on disk?** Falls back honestly to `serving_mode="fallback_extractive"`, `model_version=None`, `fallback_reason="adapter_artifact_missing"` / `"adapter_integrity_failed"`.
57. **What happens when a source document is deleted?** `DELETE /api/files/{id}` hides passages immediately, auto-retires dependent `candidate`/`published` runs, cancels `queued`/`exported` runs, unlinks `active_releases`, rejects dependent drafts, and evicts cached adapters from MPS.
58. **Why strip transient `active_adapter` from saved chat turns?** Losing Finance group access later should never expose an old registry label in conversation history, while keeping the actual `model_version` and `serving_mode` that produced the reply.

## G. Training Recovery, Security, Scaling & Gaps (59–65)
59. **How did you prove checkpoint recovery works?** On free Colab T4 (`068f71ec...`), paused at step 10 (`21.97 s`), verified `resume.pt` SHA-256, restarted the runtime cleanly, resumed at step `11/12`, finished `12/12` (`30.58 s`), and verified all 10 prior losses matched exactly (`True`).
60. **Why remove the legacy demo password from `seed_demo.py`?** Public default credentials are a classic security flaw (`A02`/`API8`); `token_urlsafe(20)` ensures unique high-entropy local credentials in `0600` `data/demo-accounts.json`.
61. **Why is `scripts/retention_purge.py` dry-run by default?** Prevents accidental destruction of tenant artifacts or audit trails without explicit `--execute` authorization.
62. **How did you verify real offline tenant serving?** Loaded verified Colab T4 adapter `068f71ec...` alongside `shared_sft` on Apple MPS: `lora_B` norm differed (`0.153205` vs `0.017678`), outputs differed, warm switch took `0.77 s`, and eviction returned `['shared_sft']`.
63. **What is the illustrative serving cost model?** Planning estimate of **`USD 0.21 – 0.61 / 1,000 requests`** (L4-class GPUs, ~50% utilization, ~35–50% deterministic bypass). Training ran on free Colab T4 (`billing = free / unmeasured`).
64. **What OWASP checklists are covered?** Web Top 10 (2025), API Security Top 10 (2023 `API1–API10`), and LLM Top 10 (2025 `LLM01–LLM10`) in [SECURITY.md](../SECURITY.md).
65. **What still needs to happen before production?** Independent human grading (`0/100`, `0/36`), per-sentence citation SFT v2, ingestion-time lexical indexing, TLS/OIDC/MFA, Redis quotas, CI CVE scanning, antivirus/sandboxed parsers, physical blob purge/crypto-shredding, and batched multi-tenant GPU serving.
