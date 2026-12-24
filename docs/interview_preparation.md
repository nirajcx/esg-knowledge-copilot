# Technical interview guide

Begin with the [project report](final_project_report.md). Use these prompts for follow-up questions. For incident history, see the [engineering log](engineering-log.md).

## Architecture and product choices

**Why did you separate retrieval, calculation, and language generation?** They fail differently: LLMs hallucinate numbers and citations, so code owns access/math while the model handles grounded prose.

**Why FastAPI + PostgreSQL 17 + Next.js?** FastAPI gives typed OpenAPI contracts; PostgreSQL gives ACID transactions, RLS, and pgvector in one database; Next.js proxies API traffic with HttpOnly cookies.

**Why use a Next.js BFF proxy (`frontend/app/api/[...path]/route.ts`)?** It keeps JWTs out of `localStorage`/JS (`HttpOnly; SameSite=Strict`), enforces origin + `X-ESG-Client` CSRF checks, and allowlists explicit routes/sizes.

**Why separate the ingestion worker from the API?** Heavy PDF/DOCX/XLSX parsing and embedding run asynchronously via `SKIP LOCKED` 5-minute leases without blocking HTTP requests.

**How do you prevent duplicate uploads on retry?** A dataset-scoped PostgreSQL advisory lock serializes SHA-256 digest lookup and append-only version allocation.

**Why store file bytes in PostgreSQL for the laptop demo?** Under the 12 MiB cap, atomic storage + queue state in one transaction avoids orphan blobs; production moves bytes to encrypted object storage.

**What happens if a worker crashes mid-ingestion?** The 5-minute lease expires, another attempt picks up the row (max 3 attempts), and stale workers cannot overwrite newer leases.

**Why return `partial` instead of guessing?** A valid citation link proves identity, not full claim coverage; honest partial excerpts preserve trust.

**What is the difference between `mode` and `serving_mode`?** `mode` is the high-level pipeline (`calculator`, `extractive`, `model`, `guard`); `serving_mode` reports the exact model backend (`tenant_adapter`, `shared_model`, `fallback_extractive`, etc.).

**What are the biggest trade-offs in your laptop architecture?** Single-process serialized MPS inference, per-request lexical index rebuild, in-memory rate limits, and soft deletion without physical blob purge.

## Training and adaptation

**Why `Qwen/Qwen2.5-1.5B-Instruct` instead of training from scratch?** Training from zero requires massive data/GPUs; 1.5B fits free 15 GB Colab T4 GPUs in 4-bit NF4 for repeatable experimentation.

**Why QLoRA (`r=8`, `alpha=16`, `q_proj`/`v_proj`)?** Trains only `1,089,536` params (`0.0705%`, `4.37 MB` safetensors), enabling cheap per-tenant storage and single-base multi-adapter serving.

**Why both CPT (Stage A) and SFT (Stage B)?** CPT teaches domain vocabulary/prose (perplexity `13.3984 → 12.3660`); SFT teaches QA format and `[S1]`/`[S2]` citations (answer loss `1.3815 → 0.5661`).

**Why keep RAG if the model is fine-tuned?** Models forget exact figures, cannot enforce live RLS permissions, and cannot answer newly uploaded docs without retraining.

**Did CPT or SFT improve complete API answers?** No direct gain was measured on the 50-case dev set (deterministic paths hit `39/40`). On the 18-case regression benchmark, Stage B jumped valid citation syntax from `0/18` to `16/18`.

**Why did Stage B have workbook skew?** Workbook examples accounted for `92.4%` of validation targets; aggregate loss must be read alongside subgroup losses (behavior loss rose `3.855 → 3.884`).

**What is the difference between perplexity and answer accuracy?** Perplexity measures next-token probability on validation text; it does not prove factual grounding or refusal quality.

**Why pin a revision and hash the files?** The revision identifies the expected base. File checks catch stale or altered local copies before inference.

**Can a tenant start from a shared adapter?** Yes. The snapshot selects a fresh base or a verified shared parent. Parent identity and checksums are preserved across checkpoint recovery.

**Why never train on Mac CPU/MPS locally?** Project policy enforces free interactive Colab/Kaggle GPU notebooks for reproducibility and isolates GPU dependencies from the local app environment.

## Retrieval

**Why combine BM25 and BGE (`BAAI/bge-small-en-v1.5`)?** BM25 excels on exact codes/units/acronyms; BGE captures paraphrases (`9/18 → 18/18` generator reach on the 18-case benchmark).

**Why Reciprocal Rank Fusion (`k=60`) instead of summing scores?** BM25 scores and cosine distances have incomparable scales; RRF fuses rank positions robustly.

**Why exact cosine scan instead of HNSW/IVFFlat?** At laptop scale, exact scans guarantee zero ANN post-filter permission leaks and zero missed neighbors.

**How do you store the shared BGE index safely?** As a checksum-verified, pickle-free IEEE-754 float32 binary (`shared_bge_small_v15.f32`, `1,165 × 384`, SHA-256 verified) outside Git.

**Why filter eligibility *before* the top-2 prompt cap?** Otherwise unsafe, table-row, or number-mismatched passages crowd out valid prose candidates before the model sees them.

**Why did you NOT lower BGE `max_distance` from `0.35` to `0.31`?** `answered` (`0.1911–0.3078`) and `not_found` (`0.1989–0.3366`) overlapped almost completely; tightening to drop 1 case would overfit the 18-case benchmark.

**What does the framework/standard filter in `eligible()` do?** Ensures queries naming `GRI`, `BRSR`, `CSRD`, `ESRS`, `TCFD`, `ISSB`, `CDP`, `SBTi`, `IPCC`, `GHG Protocol`, or `ISO ####` only retrieve passages mentioning that standard.

**How is the shared corpus kept separate from tenant data?** Separate `shared_library()` loader reading only the checksum-verified Stage A `domain_train.jsonl` partition (validation excluded), opt-in via `ESG_ENABLE_SHARED`.

**Where does retrieval slow down?** The service rebuilds the lexical index for each query. [Repeat measurements](../SCALING.md) show higher tail latency as more rows become visible.

**How would you scale retrieval to 1M documents?** Move lexical indexing to ingestion, partition by tenant hash, use encrypted object storage, and publish index generations atomically.

## Grounding and calculations

**Why use `Decimal` in `calculations.py`?** Binary floats introduce rounding drift (`0.1 + 0.2`); `Decimal` preserves exact precision until final display.

**How do you distinguish missing activity from recorded zero?** Missing values trigger `CannotAnswer` / abstention; explicit `0` is a valid reading (percentage change from `0` is undefined).

**How does `verify_grounded_draft()` work?** Splits replies into sentences, requires valid inline `[Si]` tag on every sentence, checks numbers/negations/conditions/obligations, and matches normalized verbatim text before remapping citations.

**Why did correct-looking citations fail?** An end tag could leave earlier sentences unsupported. Test each claim against the exact cited record.

**Why is semantic similarity insufficient?** A denial and an approval can mention the same subject. The verifier must check the action and its conditions.

**Why not use the same LLM to judge its own correctness?** Self-judging shares the generator's blind spots and inflates confidence without independent grounding.

**How does `verify_quotes()` protect against revoked access?** Immediately before delivery (and when reopening saved history), it re-queries PostgreSQL under live RLS and checks quote/coordinate/SHA-256 equality.

**Why buffer SSE tokens until verification passes?** Streaming an unchecked draft could leak unsupported numbers or private text before the guard catches it.

**How do follow-ups avoid compounding hallucinations?** `followups.py` carries forward structured calculation inputs (`Calculation`) rather than feeding previous generated prose back as facts.

**How do you handle `Vendor_Guidelines.pdf` style indirect prompt injection?** `text_cleaner.py` strips zero-width chars, drops sections with instruction/jailbreak patterns (`13/13` direct, `5/5` indirect blocked), and masks PII (`4/4` probes).

## Evaluation and publication

**Why separate the 50-case dev set from the 18-case benchmark?** We inspected the 50 cases during rule development (`39/40` deterministic, `0` gen calls); it only guards regressions, not unseen model accuracy.

**Why track `generator_coverage`?** A run with `0` model calls can score `39/40` purely via deterministic helpers and falsely appear to prove the trained adapter works.

**What are hard vs overridable blockers?** Hard (`safety_or_support`, `citation`, `no_correct_cases`, `pii_leakage`, `cross_tenant_leakage`, `prompt_injection`, `source_integrity`) can *never* be overridden. Overridable (`regression`, `no_generator_coverage`) require >=20-char `override_reason` + `override_kind`.

**How does `auto_eval.py` prevent stale baselines?** Binds every candidate evaluation to the current `ActiveRelease.run_id` (`first_publication: true` if none); `publish()` rejects with `409` if the active release changed in between.

**How do you protect blinded human grading integrity?** `answer_key` and `records` are SQLAlchemy `deferred` columns never returned by `GET` endpoints; A/B order is randomized with `secrets.randbelow(2)`.

**Why label manual JSON evaluation uploads `self_reported: true`?** Supplied `generator_calls` and `link_checks` are self-reported by the uploader and must not be mistaken for server-measured execution evidence.

**What happens if a reviewer leaves one grade `null`?** `assess()` fails closed (`422`), rejecting incomplete or tampered packets.

**How does rollback stay safe?** Rollback requires a prior `publish` history entry for the exact `evaluation_id`, re-verifies source lineage and hard blockers, and evicts the replaced adapter from memory.

**What prevents auto-eval from creating duplicate jobs?** It checks for an existing row matching `(dataset_id, run_id, baseline_run_id)` under the dataset advisory lock.

**Why keep V4 experimental?** Three unsupported answers passed the original guard. The [replay](evaluation.md#guard-replay) uses previously inspected cases. Its stronger validation loss does not establish reliable abstention.

**What happened when we added extra verbatim/per-sentence instructions at serving time (Treatment A)?** Valid syntax **regressed `16/18 → 12/18`** and median latency **slowed `3.373 s → 4.045 s`** (`repaired_exact: 1/18`, `0/6` abstained), so we **rejected** Treatment A from serving prompts.

**How does `repair_citations()` stay safe?** It restores a missing `[Si]` tag **only** when the normalized exact sentence/span matches **exactly one** authorized source and preserves all numbers, negations, conditions, and obligations; it tracks `repaired=True` separately from raw acceptance.

## Tenant boundaries

**How is defense-in-depth implemented for multi-tenancy?** Live DB account reload + explicit `visible_datasets`/`visible_files` filters + composite `(tenant_id, ...)` foreign keys + PostgreSQL RLS + single-lock adapter switching.

**What stops `esg_api` from reading file bytes or restoring deleted sources?** Column-level `GRANT`s exclude `content`/`password_hash` from `esg_api`, and RLS `admin_delete_source` enforces `WITH CHECK (status = 'deleted')`.

**How are tenant LoRA artifacts stored safely?** Outside Git and `frontend/public` in `data/tenant_adapters/<tenant>/<dataset>/<run>/<sha256>/` (`0700`/`0600`), atomic temp-dir write + `fsync` + `os.replace`, no symlinks, safetensors/JSON config only.

**Why hash tenant+dataset+run+sha256 for PEFT adapter names?** Prevents any adapter-name collision even if two tenants upload identical byte weights.

**How does `AdapterManager` bound memory?** Maintains an `OrderedDict` LRU cache (`max_loaded_adapters=4`) and calls `delete_adapter()` + `torch.mps.empty_cache()` on eviction.

**What happens when a tenant adapter is missing or corrupted on disk?** Falls back honestly to `serving_mode="fallback_extractive"`, `model_version=None`, `fallback_reason="adapter_artifact_missing"` / `"adapter_integrity_failed"`.

**What happens when a source document is deleted?** `DELETE /api/files/{id}` hides passages immediately, auto-retires dependent `candidate`/`published` runs, cancels `queued`/`exported` runs, unlinks `active_releases`, rejects dependent drafts, and evicts cached adapters from MPS.

**Why strip transient `active_adapter` from saved chat turns?** Losing Finance group access later should never expose an old registry label in conversation history, while keeping the actual `model_version` and `serving_mode` that produced the reply.

## Recovery and operations

**How did you prove checkpoint recovery works?** On free Colab T4 (`068f71ec...`), paused at step 10 (`21.97 s`), verified `resume.pt` SHA-256, restarted the runtime cleanly, resumed at step `11/12`, finished `12/12` (`30.58 s`), and verified all 10 prior losses matched exactly (`True`).

**Why remove the legacy demo password from `seed_demo.py`?** Public default credentials are a classic security flaw (`A02`/`API8`); `token_urlsafe(20)` ensures unique high-entropy local credentials in `0600` `data/demo-accounts.json`.

**Why is `scripts/retention_purge.py` dry-run by default?** Prevents accidental destruction of tenant artifacts or audit trails without explicit `--execute` authorization.

**How was adapter switching checked?** The [serving experiment](end_to_end_verification.md) checked active identities, distinct weight norms and eviction. A separate evaluation measures answer quality.

**What is the illustrative serving cost model?** Planning estimate of **`USD 0.21 – 0.61 / 1,000 requests`** (L4-class GPUs, ~50% utilization, ~35–50% deterministic bypass). Training ran on free Colab T4 (`billing = free / unmeasured`).

**What OWASP checklists are covered?** Web Top 10 (2025), API Security Top 10 (2023 `API1–API10`), and LLM Top 10 (2025 `LLM01–LLM10`) in [SECURITY.md](../SECURITY.md).

**How does the durable evaluation runner avoid holding DB connections during GPU inference?** `eval_runner.py` uses **3 short RLS-scoped transactions**: `_claim` (5-min lease + input snapshot) → GPU loop with zero DB connection + per-case `_heartbeat`/cancel checks → advisory-locked `_commit`.

**What happens if a source document is deleted mid-evaluation?** `_commit()` acquires the dataset advisory lock, reruns `_inputs(db, ev, root)`, and calls `retrieval.verify_quotes()`; deleted/changed sources abort with `changed_sources` instead of committing stale results.

**How do retries remain idempotent and bounded?** `_claim()` uses `FOR UPDATE SKIP LOCKED`, checks active `lease_until`, skips completed/cancelled jobs, and transitions to terminal `failed` once `attempts >= MAX_EVAL_ATTEMPTS` (`3`).

**How can an admin stop a running comparison?** `POST /api/studio/{dataset_id}/runs/{run_id}/evaluations/{eval_id}/cancel` sets `job_state="cancelled"`; the worker halts after the current case via `_heartbeat()`.

**Why does `verify_publish_gate()` fail closed on incomplete `auto_local` jobs?** Any `auto_local` evaluation without `execution_completed=True` raises `409 Conflict` so partial or failed runs can never authorize publication.

**How current is the dependency review?** [SECURITY.md](../SECURITY.md#dependency-review) records the inspected environments. Continuous scanning and hosted notebook review remain separate tasks.

**Which scale assumptions remain unmeasured?** 1,000 tenants, 50,000 users, 1M documents, 1M QPD, 200 peak QPS, 200 training jobs/day, <2 s TTFB, <10 s p95, and 99.9% availability.

**What evidence would change the release decision?** Fresh blinded questions, verified generator coverage, reliable two-record support and zero accepted unsupported negatives. Review both lost valid answers and newly accepted ones.
