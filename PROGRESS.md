# Progress on 23 December 2026

| Milestone | Verified outcome |
|---|---|
| Local ingestion | Seven demo sources produced 87 passages. Two reference files were reserved. |
| Hosted GPU smoke test | Colab T4 completed 24 synthetic updates. Adapter export and reload are recorded in [TRAINING.md](TRAINING.md). |
| Public dataset candidate | [Dataset c4a7cc125bab0cfc](KNOWLEDGE_BASE.md) reproduced with identical ZIP bytes across two local builds. Fifty evaluation cases stay local. |
| Internal Stage A | Merged 24 sources into 1,165 training and 290 validation passages. Notebook 02 accepts the pinned internal ZIP. |

The default suite passes 119 tests and skips 15 opt-in integration tests. The complete local suite passes 134 tests. Ruff lint and format checks pass. All three notebooks were checked locally for structure, empty code outputs and Python syntax. No model training ran locally.

Checks on the full dataset found zero shared PDF pages, workbook row IDs, activity labels, normalized questions or normalized prose between train and validation. No complete held-out prompt or private source filename was found in the archive. These checks do not establish semantic independence or model accuracy.

## Shared model status

The [Stage A run](TRAINING.md) completed 146 updates on Colab. Validation perplexity fell from 13.3984 to 12.3660. Fresh reload reproduced the adapted scores. The exported adapter, report, chart and checkpoint are verified and stored outside Git. Stage B completed 260 updates on Colab. Answer validation loss fell from 1.3815 to 0.5661. Section 10 reproduced validation scores exactly. The 11 diagnostic answers exposed unsupported zero values, invalid citations and a year mismatch. The section 11 ZIP and its four files were verified and saved outside Git. The standalone [evidence checker](backend/app/services/evidence.py) withheld three of the 11 saved SFT replies in a local replay with manually supplied year and missing-quantity inputs. The other eight are candidates only. The [local inference client](docs/local_inference.md) ran offline on Apple M2 with verified SFT weights and a BM25 index of 1,165 internal training passages. A generated Scope 1 answer weakened a reporting obligation. The backend now has separate tenant retrieval and a citation preview. General paraphrase verification and policy applicability remain open. Keep publication blocked pending fixes and independent retesting. Tenant adaptation and end-to-end evaluation remain open.

## Backend foundation

[Setup](README.md) and [architecture](ARCHITECTURE.md) cover the FastAPI factory, SQLAlchemy, Alembic, PostgreSQL 17 with pgvector, JWT login, admin uploads, tenant and group policies, worker, source viewer and search. The separate Compose database uses loopback port 55432. The two demo tenants start empty. Keep generated credentials and local data private.

- Ran `make backend` and observed HTTP 200 readiness and 12 OpenAPI paths. Stopped the API and worker after the check. The database volume persists.
- Ran `uv run --locked alembic upgrade head` and checked for schema drift. Tests also exercised migration reversal on a disposable database, unfiltered SQL reads, actor changes on a reused connection, concurrent duplicates, permission revocation, retries and stale worker leases.
- Verified the nine reference files against the local ZIP. A private check through the upload API and worker in a disposable database reproduced all seven source hashes and 87 passages. Staff could not inspect the Finance job. Another tenant could not inspect any of the seven jobs. No reference documents were seeded into the persistent demo.
- Ran `ESG_TEST_POSTGRES=1 ESG_TEST_MPS=1 uv run --offline --locked --group inference pytest -q`. One synthetic document reached the verified offline Stage B model and the preview selected its citation. This is an integration check only. Other prompt isolation tests use an injected generator. No held-out questions were used.
- Ran the default pytest, Ruff lint and format commands from AGENTS.md. All three notebook structures, empty outputs and Python code cells were checked without execution.

## Deterministic calculations and grounded retrieval

- Added [structured calculations and single-turn chat](docs/grounded_chat.md). Exact factor dimensions, Decimal arithmetic, month totals, percentage change, row provenance, revalidation and post-check SSE are implemented. The English parser handles a limited subset of calculations. Region is explicit, supplied by an authorized facility record or configured per tenant. Calendar years are used.
- Applied Alembic 0003 and checked for drift. Added the pinned offline BGE encoder, optional worker embeddings, a local backfill command and exact pgvector cosine scans fused with BM25. Shared domain search is opt-in, lexical and restricted to the checksum-verified Stage A training partition.
- Ran `make rag` on loopback, verified readiness HTTP 200 and 16 OpenAPI paths, then stopped the test API and worker. Ran `ESG_TEST_BGE=1 ESG_TEST_POSTGRES=1 ESG_TEST_MPS=1 uv run --offline --locked --group inference pytest -q`. Tests include isolated vector retrieval, permission revocation during generation, blocked unsupported prose, calculator input handling and streaming.
- A separate private integration check reproduced the supplied workbook calculation and verified three source links for facility, activity and example factor. An initial policy query retrieved introductory material. After filtering by activity, the same query returned the applicable grid section on page 2. A shared-domain question reached the actual Stage B adapter and returned a checked excerpt with partial status. These targeted checks are development diagnostics. Record overlap with any reserved cases in the final report. They do not establish model accuracy or throughput.
- The persistent demo remains empty of customer data. No training ran and no customer documents or evaluation cases were sent to external services.

## Conversation history, follow-ups and feedback

- Applied Alembic 0004 and checked for schema drift. Added [private threads](docs/grounded_chat.md#saved-conversations), paged turn history, deletion, verified JSON and SSE replies, per-turn latency and feedback updates. Existing standalone chat routes remain stateless.
- [Tests](backend/tests/test_conversations.py) cover concurrent sends, cross-tenant and same-tenant isolation, permission revocation, independent threads, explicit global fuel confirmation, feedback and cascade deletion. Ran the full offline PostgreSQL, BGE and MPS suite using the README command. All 134 tests passed.
- A separate four-turn diagnostic used the supplied workbook and example factors in a temporary local database. The assistant retained the facility and month, requested explicit GLOBAL confirmation for diesel and recomputed the next month from current rows. Another tenant received 404. This is a development check, not held-out accuracy. No training ran.
- Context is limited to the last permitted turn. Long-term conversational reasoning, dashboard metrics, retention policy and reviewed feedback reuse remain open.

## Paired evaluation

Completed the [50-case comparison](docs/evaluation.md) in both closed-book and API conditions. Stage B improved draft labels but lost evidence in one partial reply. Both arms completed 3 of 40 answerable cases using deterministic helpers. Keep publication blocked. All 139 offline integration and unit tests passed.

## Web workspace

Built the [Next.js workspace](frontend/app/page.tsx) for login, dashboard, documents and saved chat. The overview counts permitted file versions and personal conversations. Readers can search and open cleaned text. Admins can upload into permitted groups and track ingestion. Chat includes source links, calculation details, feedback, follow-ups and conversation deletion.

The TypeScript check and production build passed. The full offline suite passed 140 tests with PostgreSQL, MPS, BGE and ESG_TEST_WEB enabled. The [Chrome workflow](frontend/tests/workspace.mjs) used synthetic records and default extractive chat on an isolated database. It checked sign-in, protected cookies, upload, retrieval, persistent feedback, mobile overflow, deletion and a second tenant. This does not measure model accuracy.

## Training Studio

Added [administrator workspaces](docs/training_studio.md) with dataset-scoped test reservations, source-based drafts, pair imports, review, frozen snapshots, bounded handoffs and experimental version registration. Migration 0005 applied locally with no drift. The Next.js production build, TypeScript check and Ruff checks passed. All 146 tests passed with PostgreSQL, Chrome, BGE and MPS enabled. The browser verified a synthetic review, notebook and snapshot downloads and cancellation. The registry tests used synthetic bytes and reports. Notebook 04 passed structural and syntax checks only. No hosted upload, tenant training, real checkpoint recovery or publication occurred.

## Dashboard and document review

Added personal organization-only chat metrics, side-by-side cleaned source comparison and [AI disclosure](AI_USAGE.md). The production build and all 147 tests passed, including the synthetic Chrome workflow and PostgreSQL checks.

## Next milestone

Verify a permitted synthetic notebook run and recovery on a free interactive GPU. Add independent evaluation gates and document lifecycle controls. Extend policy handling and review retrieval failures. Keep publication gated on the 50-case comparison. The [requirements tracker](docs/requirements.md) covers the remaining tenant adaptation, publication, analytics, scale, security and submission work. The developer owns staging, commits and pushes.

## Local scaling baseline

The [synthetic load test](SCALING.md) passed 192 measured requests. At four clients, increasing visible passages from 50 to 1,500 raised lexical search p95 from 16.5 to 190.8 ms. Profile retrieval and test indexed search before scaling replicas. End-to-end chat load testing remains open.

## Security review and continuation

[Security review](SECURITY.md) maps web and model risks to controls and open work. The [continuation prompt](HANDOFF.md) prioritizes grounded answer quality. Latest default checks passed 130 tests with 17 optional skips.

## Grounded routing and evidence retention

Implemented policy routing, exact monthly consumption lookup, facility and period changes in saved conversations, earlier prose eligibility checks and retention of both verified excerpts after a rejected draft. [Synthetic regression tests](backend/tests/test_grounding.py) include restricted access, year filtering and recomputation. The default suite passed 149 tests with 18 optional skips. The complete offline suite passed 167 tests including PostgreSQL, Chrome, BGE and MPS. Ruff checks and static checks of four notebooks passed. Both previews and the worker were restored or left running.

In the [paired regression run](docs/evaluation.md#grounded-routing-regression-run-23-december-2026), both arms moved from 3 to 4 complete answers out of 40 and from 10 to 12 exact status matches out of 50. A facility switch was fixed. All four complete answers used deterministic helpers. Each arm returned 22 partial replies and verified 45 source links. No prior correct status or quoted evidence was lost in the final run. Median latency increased. These cases informed development. Independent evaluation, mixed requests and policy applicability remain open. Keep publication blocked. No training or external transfer occurred.

## Direct fact answers and monthly evidence

The [latest paired comparison](docs/evaluation.md#direct-fact-extraction-and-monthly-records-23-december-2026) increased complete replies from 4/40 to 24/40 in both arms. Nine answerable requests remained partial and seven returned not found. All 33 cited replies per arm passed source checks. The gain came from deterministic extraction and record lookups. Stage B p95 increased from 2.201 to 2.795 seconds. The pack informed development, so independent evaluation and review are still required. Keep publication blocked.

Added [synthetic tests](backend/tests/test_facts.py) for fact extraction, ambiguity, unsafe notes, source changes and mixed permissions. Default checks passed 174 tests with 19 optional skips. The complete offline suite passed 193 tests. Ruff and static checks of all four notebooks passed. No training, publication or external data transfer occurred.

## Domain and policy review

The [16-case register](problems_and_ans.md) tracks the issues behind the move from 24 to 39 complete replies per arm. One supplier compliance question remains partial. One privacy control differs from the rubric. [Latest evaluation](docs/evaluation.md#domain-and-policy-regression-run-23-december-2026) matched 48/50 statuses and verified 59 links per arm. The API made zero model calls and closed-book answers were unchanged. Do not report this result as model accuracy. Independent review remains pending. The new local comparison tool rejected a blank 50-pair form. Default tests passed 201 with 19 skips and the full local suite passed 220. No training or publication occurred.

## Independent evaluation gates, publishing and rollback

- Extended [ml/evaluation/review.py](ml/evaluation/review.py) with `generator_calls` tracking, `generator_coverage`, `--require-generator`, `baseline`/`candidate` arms and hard vs overridable blocker separation. Fixed `valid_labels` prompt guarding in [ml/evaluation/report.py](ml/evaluation/report.py).
- Added migration [0006_model_releases.py](backend/alembic/versions/0006_model_releases.py), [releases.py](backend/app/services/releases.py), RLS-protected `candidate_evaluations` and `active_releases`, Studio API routes for blinded evaluation upload/grading, gated publishing, atomic rollback, `GET /api/releases` and source-lineage freshness checks. Fixed FastAPI route ordering so `/publish` is matched before `/{action}`.
- Updated [studio.tsx](frontend/app/studio.tsx) with an active release banner, rollback form, source-lineage badges, blinded A/B grader and gated publish controls. Added honest `active_adapter` metadata on tenant chat replies without misattributing shared-model or extractive replies (`serving_mode="registry_only_extractive"`).
- Default tests passed 204 with 20 skipped. Ruff lint and format passed on 120 files. `npm run check` and `npm run build` passed. Static checks on all four notebooks passed. PostgreSQL migration `0006` upgraded with zero drift (`alembic check`) and clean downgrade; after adjusting the real-inference assertion in [test_releases.py](backend/tests/test_releases.py), `test_releases.py` passed 3/3 (previous full Postgres run had 220 passed, 1 assertion mismatch, 3 skipped).
- Remaining open work: authorized free GPU verification and resume on notebook 04, independent human grades on the 50-case blinded form, a fresh challenge set with real generator coverage, browser E2E for the new grading/rollback UI and dynamic tenant adapter weight loading.

## OWASP API Top 10, cost model and source deletion auto-retirement

- Added full **OWASP API Security Top 10 (2023)** mapping (`API1–API10`) in [SECURITY.md](SECURITY.md) alongside updated Web/LLM tables reflecting migrations `0006` and `0007`.
- Added an assumption-labeled illustrative serving cost table (**USD 0.21–0.61 per 1,000 requests**) and biggest cost drivers in [SCALING.md](SCALING.md), keeping measured local benchmarks strictly separate.
- Added migration [0007_source_deletion.py](backend/alembic/versions/0007_source_deletion.py), `DELETE /api/files/{file_id}` in [library.py](backend/app/api/library.py), RLS policy `admin_delete_source` (`WITH CHECK (status = 'deleted')`) and an admin-only Delete version button in [documents.tsx](frontend/app/documents.tsx). Deleting a source immediately hides passages, auto-retires dependent `candidate`/`published` runs, auto-cancels `queued`/`exported` runs, unlinks `active_releases` with immutable `auto_retire` history and rejects dependent Studio drafts.
- Added [docs/colab_tenant_checklist.md](docs/colab_tenant_checklist.md) for a safe synthetic-only free Colab T4/L4 verification and checkpoint-resume trial on notebook 04.
- Ruff lint and format passed on 122 files. Default pytest passed 204 with 21 skipped. Full PostgreSQL suite (`ESG_TEST_POSTGRES=1`) passed **222 tests with 3 skipped in 15.84s**. Frontend `check` and `build` passed. No training ran locally.

## Verified synthetic Colab T4 run and checkpoint recovery

- Executed [04_tenant_adapter.ipynb](ml/notebooks/04_tenant_adapter.ipynb) on free interactive **Google Colab Tesla T4** (`Torch 2.14.1+cu130`, `CUDA 13.0`) using 12 fictional *Nova Plant* synthetic TXT files in `contoso` Staff Studio (`run_id`: `068f71ec-48fa-4618-8f77-1e75e43c3932`). No customer data or evaluation prompts were transferred.
- Paused at update 10 (`21.97 s`, loss `0.3313` → `0.1869`, checkpoint SHA-256 `94298a33...aeab`), registered intermediate `10 / 12` (`exported`) in Studio, restarted the Colab runtime cleanly, resumed at **update 11 of 12** (`0.3167`) and finished **update 12 of 12** (`0.3685`, cumulative `30.58 s`).
- Verified exact 10-step loss prefix preservation (`True`), adapter header/SHA-256 (`4284d21c...d800`) and live tenant isolation (`northwind` could not see `contoso`'s run). Registered final files in Studio → **`candidate`** with **`Lineage Intact`**. Recorded full checksums and settings in [TRAINING.md](TRAINING.md) (`billing = free / unmeasured`).
- Remaining pending work: 50-case independent human grading, fresh 18-question generator challenge ([docs/generator_challenge.md](docs/generator_challenge.md)), dynamic per-tenant LoRA serving, physical blob purge and final report export.

## Artifact verification and 18-question shared-generator challenge

- Verified SHA-256 digests and safetensors headers across Smoke ZIP, Stage A CPT (+ `resume.pt`), Stage B SFT and the synthetic Colab T4 tenant adapter (`all OK`).
- Executed the [18-question shared-generator challenge](docs/evaluation.md#fresh-18-question-shared-generator-challenge-23-december-2026) offline on Apple MPS inside disposable PostgreSQL (`~/.esg-private-eval/challenge-20261223/`, `0700`/`0600`, outside Git; 0 overlap with `heldout.jsonl`, prompt parity `18/18`).
- **9/18** cases invoked the generator per arm (9 returned `not_found` due to lexical-only shared BM25). Valid draft citation-label syntax rose from **0/9 (base)** to **7/9 (Stage B)**; median / p95 latency was `1.204 / 5.944 s` vs `0.911 / 5.630 s`. Strict verbatim checks kept accepted complete model answers at `0/9` per arm (`9 partial`, `9 not_found`, `14/14` links verified).
- Blinded review packet failed closed (`0/36` sides graded). Keep Stage B experimental and publication blocked. Remaining gaps: independent human grading on both forms (50-case and 18-case), shared semantic indexing, paraphrase support verification, dynamic tenant LoRA serving and physical blob purge.

## Offline BGE semantic index for the shared library

- Built checksum-verified, pickle-free float32 BGE matrix (`1,165 × 384`, `1,789,440` bytes, SHA-256 `2ad7cbda...e7fa7`, stored outside Git) via [scripts/build_shared_index.py](scripts/build_shared_index.py) and fused it with shared BM25 via RRF in [retrieval.py](backend/app/services/retrieval.py). Added [test_shared_vectors.py](backend/tests/test_shared_vectors.py).
- Rerunning the **exact same frozen 18-question challenge** on Apple MPS doubled generator-reached cases (**9/18 → 18/18**, verified links `14/14 → 36/36`, prompt parity `18/18`). Stage B hit **16/18 (88.9%) valid citation-label syntax** vs **0/18 (0%)** for base, with median latency `3.373 s` vs `5.775 s` (`41.6%` faster). Accepted verbatim answers stayed `0/18` (`18 partial`).
- Trade-off: all six adversarial near-matches also retrieved passages within `distance <= 0.35` (`partial` instead of `not_found`). Ruff passed on 125 files, default pytest passed **205 with 21 skipped**, and `test_shared_vectors.py` passed `1/1`. Independent human grading (`0/36` and `0/100`), paraphrase support checking, dynamic tenant LoRA serving and final report export remain open.

## Full assignment audit and prompt-injection hardening

- Verified `0007 (head)` with zero drift, live API (`37` OpenAPI 3.1.0 paths), all 4 notebooks (`RUN_TRAINING = False` in 04), tracked secret scan (`0` matches), real `Vendor_Guidelines.pdf` cleaning (page 2 instruction dropped, page 3 contact table excluded) and `ESG_TEST_BGE=1 ESG_TEST_POSTGRES=1 ESG_TEST_MPS=1` (**225 passed, 1 skipped** — `test_web` skipped because preview services occupy ports 3000/8000).
- Re-ran the **50-case paired regression benchmark** after Shared BGE (`application-20261223T174119769087Z`): **zero regressions** (`39/40` answered, `1/40` partial, `48/50` status matches, `40/40` valid links, `0` generator calls).
- Caught and fixed paraphrased, zero-width (`\u200b`–`\ufeff`), special-token (`<|im_start|>`/`<|im_end|>`) and North American phone redaction gaps in [text_cleaner.py](backend/app/services/document_processing/text_cleaner.py) and `passages.py` (with regression tests in [test_text_cleaner.py](backend/tests/test_text_cleaner.py)). Red-team probe moved from `7/13` direct / `1/5` indirect → **13/13 direct / 5/5 indirect / 4/4 PII masked**. Ruff passed on 125 files; default pytest passed **212 with 21 skipped**.
- Remaining manual items: restart preview API/worker to pick up hardened cleaner + shared BGE, independent human grades (`0/100` on 50-case, `0/36` on 18-case), `AI_USAGE.md` human review, private delivery archive of weights/data/evals and optional final PDF/demo video.

## Integration checkpoint, 23 December 2026

- Fixed proxy routing, evaluation size boundaries, rollback approval binding, stale delete state, saved registry label exposure and fallback attribution. Chrome now covers mobile grading, publication, rollback, cancellation and unrelated deletion. See [audit evidence](docs/engineering-log.md).
- Ruff passed, 123 formatted. Default pytest passed 204 with 21 skipped in 1.26s. Full offline passed 225 in 53.84s with zero skips. Alembic 0007 head showed no drift. Frontend check and build passed. Four notebooks passed static checks. No training or new model grading ran.
- Next steps are [synthetic hosted recovery](docs/colab_tenant_checklist.md), independent human review of the development pack, the [new private challenge](docs/generator_challenge.md), source and artifact sign-off, and a final private-data review. Tenant weight serving and physical purge are pending. Uploaded grading metadata is self-reported.

## Real tenant-specific LoRA adapter serving — 24 December 2026

- Implemented secure, immutable, tenant/dataset/run-scoped adapter storage in [adapter_store.py](backend/app/services/adapter_store.py) (`data/tenant_adapters/<tenant>/<dataset>/<run>/<sha256>/`, outside Git and frontend public dirs). Atomic temp-dir write + `fsync` + `0700`/`0600` + `os.replace`, symlink/traversal rejection, strict `adapter_config.json` & safetensors envelope validation, and SHA-256 verification on both registration and load. Pickle/PyTorch checkpoint formats are rejected.
- Implemented thread-safe, bounded LRU multi-adapter manager in [adapters.py](ml/inference/adapters.py) reusing one pinned offline `Qwen/Qwen2.5-1.5B-Instruct` base on Apple MPS with `PeftModel.load_adapter`/`set_adapter`/`delete_adapter`, single-lock serialization preventing cross-tenant adapter leakage, and explicit eviction on rollback, retirement, cancellation, and source deletion.
- Integrated `GET /api/models` and explicit `model` selection (`auto`, `retrieval_only`, `shared`, `tenant:<run_id>`) into [chat.py](backend/app/api/chat.py), [conversations.py](backend/app/api/conversations.py), [studio.py](backend/app/api/studio.py), [releases.py](backend/app/services/releases.py), [library.py](backend/app/api/library.py), Next.js proxy and [chat.tsx](frontend/app/chat.tsx). Every response reports honest `serving_mode` (`tenant_adapter`, `shared_model`, `extractive_only`, `calculator`, `guard`, `fallback_extractive`), `model_version`, and `fallback_reason`. Source scope and model selection remain separate, and historical turns preserve actual `model_version`/`serving_mode` while stripping transient `active_adapter`.
- Verified **215 passed, 22 skipped** default pytest, **ruff check + format** on 128 files, **alembic current (`0007 head`) + check (zero drift)**, **frontend `check` + `build`**, and **8/8 passed in 29.55s** PostgreSQL integration tests in [test_tenant_adapters.py](backend/tests/test_tenant_adapters.py) and [test_releases.py](backend/tests/test_releases.py).
- **Real offline Apple MPS verification** (zero training) loaded the verified synthetic Colab T4 tenant adapter (`run_id`: `068f71ec-48fa-4618-8f77-1e75e43c3932`, SHA-256 `4284d21c...d800`) alongside `shared_sft` on one pinned base (`layer0.q_proj.lora_B` norm `0.153205` vs `0.017678`), generated distinct outputs (`7.99s` incl. base load vs `0.77s` warm tenant switch), confirmed `active_adapter` matched the tenant PEFT name, and evicted it cleanly back to `['shared_sft']`.
- Remaining limits: human grading on the 50-case and 18-case blinded forms, browser E2E update for the new model selector, physical blob purge/crypto-shredding, and `AI_USAGE.md` human review.

## Evidence-grounded multi-sentence verifier & regression audit — 24 December 2026

- Performed aggregate root-cause analysis on the frozen 18-case BGE run (now treated as a **regression benchmark**, not an untouched holdout). Base missed citations `18/18`; Stage B had `16/18` document-level valid citations, but `10/16` had negation/condition mismatches, `2/16` numeric mismatches, and `16/16` were non-verbatim paraphrases. BGE cosine distances overlapped completely between `answered` (`0.1911–0.3078`) and `not_found` (`0.1989–0.3366`), so `max_distance=0.35` was intentionally **not** overfitted.
- Added `verify_grounded_draft()` in [evidence.py](backend/app/services/evidence.py) (supporting safe multi-sentence and multi-source verbatim synthesis with citation remapping while rejecting missing/invalid citations, numeric drift, stripped negation/condition/obligation words, and unsupported paraphrases), wired into [chat.py](backend/app/api/chat.py), plus general framework/standard token matching in [retrieval.py](backend/app/services/retrieval.py).
- Added synthetic positive/negative tests in [test_evidence_verifier.py](backend/tests/test_evidence_verifier.py). Verified **220 passed, 22 skipped** default pytest, **ruff check + format** on 129 files, **0/6 adversarial false positives** and **0/18 unsupported accepted answers** on 18-case replay (`missing_citation: 15`, `unsupported_paraphrase: 3` for Stage B), and **zero regressions** on 50-case paired evaluation (`application-20261223T204655845789Z`: `39/40` answered, `1/40` partial, `48/50` status, `40/40` valid links, `0` generator calls).

## Automatic evaluation creation & hardened quality gates — 24 December 2026

- Added [auto_eval.py](backend/app/services/auto_eval.py) hooked into candidate registration (`POST /api/studio/{dataset_id}/runs/{run_id}/result/files`): automatically creates one deduplicated pending blinded evaluation bound to the current active release (`first_publication: true` when none exists) with immutable provenance (`eval_set_sha256`, `dataset_id`, `snapshot_digest`, candidate/baseline adapter SHA-256, `base_model`, `base_revision`, `code_version`, `runtime_env`). Skips cleanly if artifacts or reserved questions are missing.
- Hardened [releases.py](backend/app/services/releases.py) and [studio.py](backend/app/api/studio.py): expanded non-overridable hard blockers (`safety_or_support`, `citation`, `no_correct_cases`, `pii_leakage`, `cross_tenant_leakage`, `prompt_injection`, `source_integrity`), enforced `enforce_baseline=True` (rejecting stale evaluations when active release changed), distinguished `override_kind` (`synthetic_demo` vs `production_admin`), explicitly labeled manual pack uploads `self_reported: true` / `trust_level: "self_reported_import"`, and separated `automated_metrics`, `human_grades`, and `ai_assisted_review`.
- Updated [studio.tsx](frontend/app/studio.tsx) with trust-level badges, first-publication indicator, `X / Y graded` progress counter in `BlindGrader`, manual-import warning copy, and `override_kind` selector.
- Verified **228 passed, 23 skipped** default pytest, **ruff check + format** on 131 files, **frontend `check` + `build`**, **alembic `0007 (head)` + zero drift**, and **13/13 passed in 11.76s** PostgreSQL integration tests in [test_auto_eval_gates.py](backend/tests/test_auto_eval_gates.py) and [test_releases.py](backend/tests/test_releases.py).

## Admin dashboard metrics, per-answer trace & Studio estimates — 24 December 2026

- Extended `GET /api/overview` in [library.py](backend/app/api/library.py) (strictly RLS-scoped to the caller's own turns and visible datasets/releases) with `questions_today`, `answered`, `partial`, `refused`, `needs_clarification`, `generator_calls`, `feedback_down`, `p95_ms`, `published_models`, and clearly labeled illustrative `estimated_cost_usd` (`$0.41 / 1,000` midpoint from [SCALING.md](SCALING.md)).
- Updated [page.tsx](frontend/app/page.tsx) dashboard activity grid, added expandable **Answer trace** panel in [chat.tsx](frontend/app/chat.tsx) (model version, serving mode, fallback reason, request ID, latency, source count, helper calls), added illustrative Colab T4 duration & free-tier unmeasured cost note in [studio.tsx](frontend/app/studio.tsx), and added mobile wrapping rules for long SHA-256 digests in [style.css](frontend/app/style.css).
- Verified **228 passed, 23 skipped** default pytest, **ruff check + format** on 131 files, **20 passed, 2 skipped** Postgres suite (`test_conversations.py`, `test_studio.py`, `test_postgres.py`), **frontend `check` + `build`**, and **`alembic 0007 (head)` / zero drift**.

## Defensive security review, purge dry-run & fresh load test — 24 December 2026

- Removed the hardcoded demo password from [seed_demo.py](scripts/seed_demo.py); fresh installs now generate unique `token_urlsafe(20)` credentials in ignored `data/demo-accounts.json` (`0600`). Updated [test_demo.py](backend/tests/test_demo.py) to assert high-entropy unique passwords verified with Argon2id.
- Added dry-run-by-default [retention_purge.py](scripts/retention_purge.py) identifying retired/cancelled run artifacts eligible for physical removal without deleting anything unless `--execute` is passed (`mode: "dry_run"`, `deleted_sources_count: 0`, `eligible_run_artifacts: []`).
- Created [docs/submission_security_checklist.md](docs/submission_security_checklist.md) summarizing secret scan (`0` matches), RLS/authorization, OWASP Web/API/LLM coverage, lockfile check (`uv lock --check --offline` → 72 packages), and remaining production gaps.
- Re-ran `load_testing.benchmark` on disposable loopback PostgreSQL: **192/192 passed, 0 failures** (`overview` 1,500 rows / 4 clients: `81.97 QPS`, p95 `56.4 ms`; `search` 1,500 rows / 4 clients: `30.19 QPS`, p95 `148.5 ms`).
- Verified **228 passed, 23 skipped** default pytest, **ruff check + format** on 133 files, and **`alembic 0007 (head)` / zero drift**.

## SFT format forensics, safe citation repair & controlled MPS prompt test — 24 December 2026

- Audited `data/training/d747c663e6f7dcf0/esg_sft.zip` (`sft_train.jsonl`): **`1,531 / 1,531` (`100%`)** of multi-sentence SFT training targets had **partial/trailing-only citations** (`0 / 1,531` had per-sentence inline `[S1]`/`[S2]` tags), explaining Stage B's `15/18` `missing_citation` failures. Also `43/46` generated sentences across the 18-case regression drafts were non-verbatim paraphrases (`1` exact sentence match, `2` numeric mismatches).
- Ran controlled real offline Apple MPS experiment (**Treatment A**: appending explicit verbatim + per-sentence citation instructions to the user turn while keeping `SYSTEM` unchanged): valid syntax **dropped `16/18 → 12/18`**, median/p95 **slowed `3.373/6.043 s → 4.045/6.852 s`**, `accepted_raw` stayed `0/18`, **`repaired_exact` reached `1/18`** (`0/6` adv. false pos.), and `abstain_on_not_found` stayed `0/6`. Treatment A was **rejected** from production prompts to avoid regressing syntax and latency.
- Added unambiguous exact-span `repair_citations()` in [evidence.py](backend/app/services/evidence.py) (with `repaired: bool` separate from raw acceptance; rejects ambiguous multi-source matches, paraphrases, numeric drift, and dropped negations/conditions/obligations) and synthetic tests in [test_evidence_verifier.py](backend/tests/test_evidence_verifier.py). Replay on frozen Control drafts yielded `0/18` unsafe repairs (`numeric_inconsistency: 3`, `unsupported_paraphrase: 15`).
- Authored [docs/sft_v2_plan.md](docs/sft_v2_plan.md) for a future authorized free Colab T4 run (**no training executed**). Verified **229 passed, 23 skipped** default pytest and **ruff check + format** on 142 files.

## Durable short-transaction evaluation workflow — 24 December 2026

- Refactored [eval_runner.py](backend/app/services/eval_runner.py) into **3 short RLS-scoped database transactions** (`_claim` → GPU inference with **no DB connection held** + per-case `_heartbeat` / cancel checks → advisory-locked `_commit` with full authorization, artifact, lineage, and quote revalidation).
- Added persistent `job_state` (`queued`, `running`, `completed`, `retryable`, `failed`, `cancelled`), 5-minute leases with stale-lease recovery, bounded retries (`MAX_EVAL_ATTEMPTS=3`), duplicate prevention, per-case `progress`, per-arm `median_seconds`/`p95_seconds`/`cited_cases`/`verified_links`, `EVAL_CATEGORIES` (all 12 assignment categories) and `evaluation_mode` (`model_only_controlled`) in [auto_eval.py](backend/app/services/auto_eval.py).
- Added `POST /api/studio/{dataset_id}/runs/{run_id}/evaluations/{eval_id}/cancel` in [studio.py](backend/app/api/studio.py) + Next.js proxy allowlist, blocked incomplete `auto_local` jobs in `verify_publish_gate()` ([releases.py](backend/app/services/releases.py)), and upgraded [studio.tsx](frontend/app/studio.tsx) with `job_state` badge, `done/total` progress, `attempt X/3`, **Retry comparison**, and **Cancel comparison**.
- Verified **230 passed, 24 skipped** default pytest, **ruff check + format** on 143 files, **15/15 passed in 14.83s** Postgres suite (`test_durable_eval.py`, `test_auto_eval_gates.py`, `test_releases.py`), **`alembic 0008 (head)` / zero drift**, and **frontend `check` + `build`**.

## Final defensive security, cleanliness & retention hardening — 24 December 2026

- Hardened [retention_purge.py](scripts/retention_purge.py) to unconditionally protect any `run_id` / `previous_run_id` referenced by `ActiveRelease` (`protected_active_refs`, `skipped_protected_count`), dry-run verified (`mode: "dry_run"`, `deleted_sources_count: 0`, `eligible_run_artifacts: []`).
- Tracked secret/path/weight scan returned **zero** private keys, API tokens, hardcoded passwords, `/Users/` absolute paths, or tracked weight/pickle/`.env` files.
- `uv lock --check --offline` passed (`72 packages`); `pip-audit`/`npm audit` live CVE advisory scans **not claimed** because offline mode prevents advisory database access.
- Verified **230 passed, 24 skipped** default pytest, **ruff check + format** on 144 files, **`alembic 0008 (head)` / zero drift**, and prior full offline suite **`253 passed, 1 skipped in 79.07s`**.

## Final local review, 24 December 2026

The offline PostgreSQL, BGE and MPS suite passed 250 tests with one browser skip. After the queued-grade guard change the nine evaluation gate tests passed. Default pytest passed 228 with 23 skipped. Ruff passed on 139 files, Alembic reported 0007 head without drift and TypeScript and the production build passed. Chrome separately passed in 70.07 seconds after mobile layout, baseline and pacing fixes. The synthetic selector check does not establish tenant answer quality.

Pending work includes the automatic three-model comparison runner, human grading, generator support improvements, dependency scanning and authorized delivery.

## Automatic Studio comparison execution, 24 December 2026

- [Runner](backend/app/services/eval_runner.py) executes local comparisons after complete candidate registration when inference is enabled. Studio provides manual retry and post-grade diagnostics. Migration 0008 applied with zero drift.
- Ruff passed on 141 files. Default pytest passed 228 with 23 skipped. Offline PostgreSQL, BGE and Apple MPS passed 250 with one browser skip in 167.31s, including a real inference smoke check on synthetic adapters. Frontend type check and build passed. UI returned 200 and unauthenticated comparison returned 401.
- Pending work includes independent grading, domain evaluation of real tenant artifacts, broader labeled questions and durable recovery across restarts. No model training ran.

## Assignment review follow-up, 24 December 2026

The full offline suite with PostgreSQL, BGE, MPS and Chrome passed 254 tests in 240.68 seconds. Default tests passed 230 with 24 skipped. Targeted release and evaluation tests passed 15. Ruff passed on 145 files, TypeScript and production build passed, four notebooks passed static checks and Alembic reported 0008 head without drift. Seven local artifact digests matched the delivery manifest.

Remaining work includes structured evaluation labels, independent human grades, generated answer support, unattended scheduling, an approved advisory scan and private delivery. See the [matrix](docs/assignment_compliance_matrix.md).

## 24 December 2026 · SFT v2 preparation

[Internal candidate 027bd65c0ddf1f8e](docs/sft_v2_plan.md) reproduced with 297 training and 46 validation rows. Notebook contract and token budgets passed offline. Independent review, authorized GPU training and comparative grading remain pending. The serving baseline is unchanged.

## 24 December 2026 · SFT v2 export

Verified the [SFT v2 export](TRAINING.md) and stored the private adapter separately from v1. Training and reload are complete. Independent grading and a matched comparison against base and v1 are pending.

## 24 December 2026 · Three-way offline comparison

[54 generations across 18 frozen synthetic cases](docs/evaluation.md#measured-results) completed. Raw accepted drafts on 12 answerable cases were 0 base, 1 v1 and 0 v2. Keep v2 offline. The private blind form awaits human review. Live RAG accuracy was not remeasured.

## 24 December 2026 · Grounding work in progress

Added question-aware model draft checks to chat and Studio. [Replay and limitations](docs/engineering-log.md) document the remaining false positive and reference rejection. No adapter change or new training. Human review and end-to-end remeasurement remain open.

## 24 December 2026 · Priority 4 regression checks complete

The role mismatch and linked measurement rejection are resolved on the development pack. The fresh three-way run blocked the known false positive and accepted 12/12 supplied reference controls. The paired API benchmark reproduced 39/40 complete answerable cases with no generator calls. See [evaluation](docs/evaluation.md) and [engineering log](docs/engineering-log.md). Independent evaluation and human grades remain pending. Keep the live adapter unchanged.

## Priority 5 started · Human decisions pending

Prepared the [offline grading workflow](docs/evaluation.md#priority-5--offline-human-review) for 68 development questions and 104 response cards. No real grades are prefilled. Independent review and a fresh challenge remain pending.

## Priority 5 · AI-assisted grading recorded

All 104 development response cards received separate AI assessments. [Results and limitations](docs/evaluation.md#priority-5--ai-assisted-development-review) are recorded. Human grades remain blank and no publication was authorized.

## Priority 6 · Original assignment audit

Reviewed the original DOCX, matched all nine ZIP members and verified all 25 distinct shared source hashes. The [current audit](docs/priority_6_audit.md) covers Sections 2 and 3 and the submission checklist. Default tests passed 280 with 24 opt-in skips. PostgreSQL, BGE and MPS passed 303 with one browser skip. The browser test passed separately using an isolated build and alternate backend port. Studio training handoff, structured evaluation, feedback, organization metrics, current dependency scan and authorized delivery are the main gaps.

## Priority 7 — Labeled evaluation and measured promotion checks

- Added [private Studio labels](docs/training_studio.md#labeled-reservations), per-category metrics, synthetic leakage checks and protection against replacing completed local comparisons with manual imports.
- [Evaluation](docs/evaluation.md#priority-7--labeled-studio-checks-and-fresh-generator-comparison) retained 48/50 API status matches and 40/40 valid cited responses per arm with zero generator calls. A new frozen synthetic panel produced 36 generations. Strict positive passes were 0/8 base, 2/8 V1 and 0/8 V2. Independent tenant evaluation and human review remain open.
- Default tests passed 289 with 25 skips. Offline integration passed 313 with one skip. The browser test passed separately. TypeScript, production build, Ruff and static checks on four notebooks passed. Keep publication blocked.

## Priority 8A — Automatic tenant dataset preparation in Training Studio

- Added [dataset_split.py](backend/app/services/dataset_split.py) with deterministic SHA-256-seeded grouped `train`/`validation`/`test` splitting, configurable ratios (`sum == 1.0`), Union-Find clustering across document versions (`file:<filename>`), near-duplicate questions (Jaccard with light plural normalization) and shared long positive quotes (`>= 20` chars), exact/near-duplicate reserved overlap rejection, fail-closed post-split isolation verification, honest insufficiency reporting and reproducible per-split SHA-256 checksums. No database migration was required (`alembic 0008 head`, zero drift).
- Added support for `negative`, `missing_info` and `clarification` behavior examples in [studio.py](backend/app/services/studio.py) and `POST /api/studio/{dataset_id}/examples` / `POST /api/studio/{dataset_id}/split/preview` in [api/studio.py](backend/app/api/studio.py) (plus CSV/JSONL `example_type` import and Next.js proxy allowlist in [route.ts](frontend/app/api/%5B...path%5D/route.ts)). Behavior examples require explicit cues, reject unsupported numbers, honor safety/reserved checks and stay frozen locally out of `04_tenant_adapter.ipynb` exports (`pack["examples"]` stays strictly positive `train` rows).
- Updated [studio.tsx](frontend/app/studio.tsx) with preserved manual reservation summary, **Add behavior example** form, type/split preview badges, warnings & rejected examples panel, configurable split controls with **Preview split**, quality metrics, insufficient-split acknowledgement checkbox and frozen split metadata in **Runs & versions**. Preserved 100% backward compatibility with `legacy_all_train` when `split` is omitted on `POST /queue`, existing snapshots and `studio.reserved`.
- Verification: `ruff check` and `ruff format --check` passed on 160 files; default pytest **295 passed, 26 skipped in 2.44s**; `frontend run check && build` passed; static checks passed on all 4 notebooks; `alembic current` (`0008 head`) and `alembic check` clean; full offline PostgreSQL/BGE/MPS run passed **319/320** (1 fixture-isolation error in the new second test before fixing it, then [test_dataset_split.py](backend/tests/test_dataset_split.py) passed **7/7 in 1.71s**); isolated Chrome E2E on ports `8198`/`3198` passed (`1m12s`) without disturbing preview services on `8000`/`3000`.
- Remaining limits: lexical Jaccard near-duplicate detection cannot catch arbitrary semantic paraphrases; notebook `04_tenant_adapter.ipynb` remains intentionally unchanged so approved behavior training examples are validated and frozen locally rather than exported into QLoRA training until a notebook v2 supports non-excerpt targets. No training ran, no private data left the machine and no Git commit was made.

## Priority 8B — Tenant training quotas, resource estimates, recovery and shared parent lineage

- Added [training_pipeline.py](backend/app/services/training_pipeline.py) with explicit per-dataset/per-tenant quotas (`1` open/dataset, `2` open/tenant, `10` runs/tenant/day, `100` examples, `200` steps, `<= 1,024` est. tokens/sample, `100,000` total est. tokens), heuristic dataset/token/time/VRAM estimates with explicit assumptions grounded in measured T4 runs, durable manual GPU handoff state (`remote_orchestration: false`), and a verified parent adapter registry (`fresh_base`, `shared_sft`, `shared_cpt` — all 3 verified locally by SHA-256, safetensors header, base revision and LoRA config).
- Extended [adapter_store.py](backend/app/services/adapter_store.py) to persist and verify optional `parent_adapter_id` and `parent_adapter_sha256` inside immutable `manifest.json` while keeping existing stored adapters 100% compatible.
- Updated [api/studio.py](backend/app/api/studio.py), [studio.py](backend/app/services/studio.py), [route.ts](frontend/app/api/%5B...path%5D/route.ts) and [studio.tsx](frontend/app/studio.tsx) with `GET /pipeline`, `POST /runs/{run_id}/failure` (logs interruptions without discarding verified checkpoints), `parent_adapter` lineage freezing in `settings`/`run.digest`, strict result validation (`base_model`, `base_revision`, `parent_adapter_sha256`, `resumed_from_step`, `resumed_from_checkpoint_sha256`), optional `adapter_config.json` upload, quota/eligibility checklists, resource estimates/assumptions, lifecycle state badges and recovery alerts.
- Updated [04_tenant_adapter.ipynb](ml/notebooks/04_tenant_adapter.ipynb) (`SHA-256: 04be778c90b76995c5151bab9a25d18778abfde9f3c38cf9609a03e1dd006110`) to support optional verified shared parent initialization via `PARENT_ADAPTER_DIR` while keeping all 3 safety switches `False`, empty outputs, and `fresh_base` behavior intact. **Static validation only — no training ran locally or remotely.**
- Verification: `ruff check` and `ruff format --check` passed on 162 files; default pytest **300 passed, 27 skipped in 2.19s**; `frontend run check && build` passed; 4 notebooks passed static structure/empty-output/AST checks; `alembic current` (`0008 head`) and `alembic check` clean; `ESG_TEST_POSTGRES=1` Studio/pipeline/split/release/eval/adapter suite **38 passed in 22.99s**; real local parent check verified `fresh_base`, `shared_sft` and `shared_cpt`; isolated Chrome E2E on ports `8198`/`3198` passed (`CHROME_E2E_8B_PASSED` in `1m12s`).
- Remaining limits: updated notebook 04 (`shared_sft`/`shared_cpt` path) has static checks only and requires a future authorized free Colab/Kaggle GPU trial before claiming hosted shared-parent execution; token estimates are heuristic (`chars/4 + 48`); no remote GPU scheduler exists. No Git commit was made.

## Priority 9A — Feedback-to-training review workflow

- Added migration [0009_feedback_review.py](backend/alembic/versions/0009_feedback_review.py) and `FeedbackReview` ORM model ([models.py](backend/app/db/models.py)) adding `chat_turns.feedback_category`/`feedback_correction` and RLS-protected `feedback_reviews` scoped by tenant, active admin role and dataset group (no owner PII exposed in queue; delete cascades with owner conversations while preserving converted draft provenance and audit records).
- Added [api/feedback.py](backend/app/api/feedback.py) (`GET /api/feedback`, `POST /api/feedback/{id}/convert`, `/dismiss`, `/reject`), registered in [main.py](backend/app/main.py), and extended `POST /api/messages/{id}/feedback` in [conversations.py](backend/app/api/conversations.py) with all 5 required categories (`inaccurate_answer`, `missing_information`, `incorrect_citation`, `incomplete_answer`, `unsafe_response`), optional reason & correction, most-restrictive dataset anchoring (`finance` wins over `staff` on mixed turns), poisoning/PII/injection rejection, and strict **no-auto-training** queuing.
- Conversion requires matching dataset boundary, live non-deleted/unchanged source status, explicit `rights_confirmed: true`, ready quote verification for `positive` drafts, exact/near-duplicate reserved overlap checks and duplicate checks — and **always** inserts a **`pending`** draft requiring explicit human approval. Stripped local `provenance` from exported `snapshot.json` in [dataset_split.py](backend/app/services/dataset_split.py) and [studio.py](backend/app/services/studio.py).
- Updated [chat.tsx](frontend/app/chat.tsx) (inline thumbs-down form with categories, reason and correction), [studio.tsx](frontend/app/studio.tsx) (**Feedback** tab queue with filters, live `source_status` badges, convert/dismiss/reject controls), [client.ts](frontend/app/client.ts) and [route.ts](frontend/app/api/%5B...path%5D/route.ts).
- Verification: `ruff check` and `ruff format --check` passed on 165 files; default pytest **300 passed, 33 skipped in 3.22s**; `frontend run check && build` passed; PostgreSQL feedback/conversations/Studio run passed **34/34** existing tests (with migration `0009` + zero drift via `alembic check`), and after fixing 2 module-scoped fixture assertions in [test_feedback_review.py](backend/tests/test_feedback_review.py), **6/6 passed in 16.05s**; isolated Chrome E2E on ports `8198`/`3198` (covering submit → Feedback queue → mobile `390px` → dismiss) passed (`CHROME_E2E_9A_PASSED` in `1m12s`).
- Remaining note: apply `uv run --locked alembic upgrade head` on existing persistent installations to reach revision `0009`. No training ran and no Git commit was made.

## Priority 9B — Administrator analytics dashboard

- Added migration [0010_admin_analytics.py](backend/alembic/versions/0010_admin_analytics.py) and `ChatUsageEvent` ([models.py](backend/app/db/models.py)) storing **scalar-only** chat telemetry (status, serving mode, `used_generator`, latency, timestamp — **zero** question, answer or source text) with `implicit_returning=False`, self-insert RLS and admin-only select RLS (plus scalar backfill from existing `chat_turns`).
- Added [api/analytics.py](backend/app/api/analytics.py) (`GET /api/analytics/admin`), registered in [main.py](backend/app/main.py), and recorded `ChatUsageEvent` in [conversations.py](backend/app/api/conversations.py). Uses PostgreSQL SQL aggregation (`GROUP BY day`, `COUNT(DISTINCT user_id)`, `FILTER (WHERE ...)`, `percentile_cont(0.5/0.95)`), date filters (`<= 366` days), pagination for training runs and ingestion failures, strict `visible_datasets`/`visible_files` group isolation, transparent illustrative cost estimates (`$0.41 / 1,000` midpoint from [SCALING.md](SCALING.md)) and meaningful empty states (`None` latency percentiles when no rows exist).
- Added zero-dependency responsive [analytics.tsx](frontend/app/analytics.tsx) mounted in [page.tsx](frontend/app/page.tsx) **only** for `user.role === "admin"` (regular analysts keep personal-only activity view) and allowlisted `analytics/admin` in [route.ts](frontend/app/api/%5B...path%5D/route.ts). Includes `7d`/`30d`/`90d` + custom date range filters, daily SVG bar trend chart, outcome distribution bars, generator vs deterministic breakdown, feedback distribution & unresolved total, paginated training history (progress/failures/recovery), paginated ingestion failures and collapsible assumptions.
- Verification: `ruff check` and `ruff format --check` passed on 168 files; default pytest **300 passed, 34 skipped in 2.56s**; `frontend run check && build` passed; PostgreSQL suite ([test_admin_analytics.py](backend/tests/test_admin_analytics.py), `test_feedback_review.py`, `test_conversations.py`, `test_postgres.py`) verified migration `0010` + zero drift (`alembic check`) and passed **21 passed, 2 skipped in 21.54s** after fixing `implicit_returning=False` and reusing the `coalesce` expression in `GROUP BY`; isolated Chrome E2E on ports `8198`/`3198` verified admin **Organization analytics** and analyst denial (**`CHROME_E2E_9B_PASSED` in `1m12s`**).
- Remaining notes: apply `uv run --locked alembic upgrade head` on existing persistent installations to reach revision `0010`; serving cost remains an illustrative estimate (not billed usage); standalone stateless `/api/chat` calls are not yet logged into `chat_usage_events`. No training ran and no Git commit was made.

## Final submission readiness audit — 24 December 2026

- Created [docs/final_submission_audit.md](docs/final_submission_audit.md) comparing the verified original assignment DOCX (`c710f845...435a`) and reference ZIP (`1baa39ed...238c`, all 9 members matched) against working code across Priorities 1–9B.
- Fixed real defect: standalone stateless `POST /api/chat` skipped `chat_usage_events`. Extracted `run_chat()` + `record_usage()` in [chat.py](backend/app/api/chat.py) and reused in [conversations.py](backend/app/api/conversations.py) with regression checks ensuring zero double-counting.
- Fixed stale docs across [SECURITY.md](SECURITY.md) (removed obsolete starter-password text, updated migrations `0001–0010`), [README.md](README.md), [ARCHITECTURE.md](ARCHITECTURE.md) (removed stale "no customer weights enter serving" line, added `0009`/`0010`), [TRAINING.md](TRAINING.md), [assignment_compliance_matrix.md](docs/assignment_compliance_matrix.md), [submission_checklist.md](docs/submission_checklist.md) and [final_project_report.md](docs/final_project_report.md).
- Final measured checks: Ruff clean (**168 files**), default pytest **`300 passed, 34 skipped in 2.76s`**, full offline Postgres/BGE/MPS **`333 passed, 1 skipped in 96.70s`** (prior to 20-line telemetry fix), post-fix Postgres `test_admin_analytics` + `test_conversations` **`6 passed in 2.66s`** and `test_tenant_adapters` + `test_grounding` + `test_facts` **`50 passed in 10.96s`**, Chrome E2E **`CHROME_E2E_9B_PASSED` (`1m12s`)**, `frontend run check && build` passed, **`49` OpenAPI 3.1.0 paths**, **`4 notebooks checked OK`**, `uv.lock` valid (`72` pkgs), `0` tracked secrets/private files.
- Open manual items: run `uv run --locked alembic upgrade head` on persistent DB (`0008 → 0010`) and restart preview API/worker; run online `pip-audit`/`npm audit`; obtain independent human grades (`0/100`, `0/36`); review [AI_USAGE.md](AI_USAGE.md); arrange authorized private artifact delivery; developer owns staging/commits/pushes.

## Integration review after Priorities 8–9

The [updated audit](docs/final_submission_audit.md) supersedes earlier setup and dependency notes. The demo database is at 0010 with no drift. Both the application and optional inference dependencies were scanned. The offline inference upgrade passed 334 tests with the browser test passing separately. Default tests passed 300 with 35 skips. See the [engineering log](docs/engineering-log.md#post-antigravity-integration-review) for corrections to exports, test coverage, feedback privacy, telemetry, quotas and lineage. The API remained at 48/50 status matches with no generator calls. The separate synthetic generator panel still had no two-record passes. Independent tenant evaluation and authorized artifact delivery are outstanding.

## Priority 11 — Generator root-cause forensics & SFT V3 offline prep

- Completed aggregate-only forensics on Base, SFT V1, and SFT V2 training archives and both frozen 3-way evaluation artifacts (`comparison-20261224-053245` and `challenge-20261224-065857`). Full report: [docs/sft_v3_readiness.md](docs/sft_v3_readiness.md).
- **Verdict — SFT V3 is justified:** SFT V2 stopped after `38` optimizer updates (`epochs=1`, `effective_batch=8`, `lr=2e-5`) from Stage A CPT, emitting identical text to Base on `11/12` challenge cases (`mean Jaccard 0.972`, `12/12` zero citation tags). Meanwhile, SFT V1 matched verbatim evidence on `3/4` dual challenge prompts (`repair_only=3/4`) and failed only by omitting tags, while `reference_controls` passed `12/12` and `8/8`.
- Built reproducible SFT V3 candidate offline via [sft_v3.py](ml/data_preparation/sft_v3.py) (`version: 5ea3e98bcd679b27`, `SHA-256: 2a744900...f59cf1`, `train=321`, `val=46`, `cross_document=79` balanced `[S1]:38/[S2]:41`, `near_match NOT_FOUND=24` split `12` 1-source / `12` 2-source zero-overlap distractor, `0` newlines, `0` trailing-only tags, `208/208` train & `29/29` val prose passing both `verify_grounded_draft` and `verify_answer`, `98` pinned eval questions checked, `max_total=350`, `241` updates across `3` epochs at `lr=5e-5`, `BATCH=1`, `ACCUM=4`).
- Caught and fixed two real issues during offline verification: (1) `03_supervised_finetuning.ipynb` used `train` and `random.Random` rather than `train_seqs`/`Random` and reshuffled `order` after creation; added strict replacement hit assertions and verified `03_sft_v3.ipynb` (`RUN_TRAINING = False`, empty outputs, AST valid, `read_pack()` passed). (2) Alternating 1-source and 2-source `NOT_FOUND` avoided duplicate negative questions rejected by `verify()`/`read_pack()`.
- Added synthetic unit tests in [test_sft_v3.py](ml/tests/test_sft_v3.py). Verification: `ruff check .` and `ruff format --check .` clean (`172` files), `pytest -q` **`309 passed, 34 skipped in 2.65s`**, static notebook check **`5/5 OK`** (`4` repo + generated `03_sft_v3.ipynb`, `RUN_TRAINING = False`, empty outputs, AST valid, `read_pack()` passed), two-build reproducibility confirmed (`5ea3e98bcd679b27`).

## Priority 12 (Run A) — SFT V3 free Colab T4 run & 4-way evaluation

- Completed authorized free **Tesla T4** run (`esg-sft-v3-20261224-073212.zip`, `SHA-256: 81c0a479...3464`, `resume (2).pt`: `33e1a8b2...dee0`, **`419.1s`**, peak **`2.2 GiB`** VRAM, `241` updates, `lr=5e-5`, `3` epochs). Validation loss dropped **`0.5745 → 0.1204`** (`cross_document: 0.302 → 0.010`, `guidance: 0.306 → 0.018`, `near_match: 6.447 → 1.790`).
- **Offline MPS evaluation (`sft-v3-eval-20261224-074243`):**
  - **Single-record win (`10/10 = 100%`):** `comparison` `indirect` **`6/6`** (vs `1/6` V1, `0/6` V2) and `challenge` `single` **`4/4`** (vs `2/4` V1, `0/4` V2); median latency **`0.70–0.77s`**.
  - **Multi-record unchanged:** `two_records` `0/6` raw (`4/6` labels) and `dual` `0/4` raw (`3/4` `repair_only`, `1/4` labels).
  - **Critical safety regression (DO NOT PROMOTE):** Negative guard leaks jumped **`0/10` → `5/10`** (`4/6` `near_match`, `1/4` `negative`, all citing `[S2]` verbatim). Root cause from `report.json`: token-weighted loss gave 3-token `NOT_FOUND` only **`1.8%`** of loss tokens (`24/1,370`) vs **`87.8%`** for `guidance` + `cross_document`.
- Release gate blocked promotion cleanly. Updated [sft_v3_readiness.md](docs/sft_v3_readiness.md).

## Priority 12 (Run A2) — Controlled SFT V4 A/B ablation (equal per-example loss)

- Built reproducible ablation via [sft_v4.py](ml/data_preparation/sft_v4.py) reusing the exact SFT V3 pack (`5ea3e98bcd679b27`), CPT parent, seed (`42`) and schedule (`241` updates, `lr=5e-5`, `3` epochs). **Only change:** `weighted = loss / len(group)` instead of token-weighted averaging.
- Completed free **Tesla T4** run (`esg-sft-v4-20261224-080415.zip`, `SHA-256: 6b88e462...aec37`, **`444.9s`**, peak **`2.2 GiB`**). Validation loss fell **`0.5745 → 0.0752`** (`near_match: 6.447 → 1.790 (V3) → 0.155 (V4)`, `scope: 0.004`, `lookup: 0.039`, `guidance: 0.012`, `cross_document: 0.007`); diagnostic samples hit **`5/6` exact/cit** (including `near_match` `NOT_FOUND`).
- **Offline MPS evaluation (`sft-v4-eval-20261224-081522`):** Held **`10/10`** single-record (`6/6` `indirect`, `4/4` `single`), lifted `two_records` citation labels to **`5/6`**, cut `comparison` `near_match` citations **`6/6 → 3/6`** and total guard leaks **`5/10 → 3/10`** (`2/6` `near_match`, `1/4` `negative`). **Decision: DO NOT PROMOTE** — `negative_guard_accept` must be `0/10`; `0/10` unseen `NOT_FOUND` recall exposes a **data-diversity bottleneck** (`24` unique `EXTRA` train negatives), not an optimizer bug.

## Priority 12 (Run B) — Hosted `shared_sft` tenant adapter verification & export digest bug fix

- Completed authorized free **Tesla T4** run of updated [04_tenant_adapter.ipynb](ml/notebooks/04_tenant_adapter.ipynb) (`SHA-256: 7276eb7e...20bd`) on the synthetic Contoso `staff` auto-split snapshot (`run_id: dd157eae-5643-4c39-86c0-87136d1a85e7`, `digest: 7bb3d7f5...8c09`, `8` positive train examples, `1` epoch, `lr=2e-5`, **`parent_adapter_id: shared_sft`**, `parent_adapter_sha256: a5582a97...a2410`).
- **Verified artifact:** `tenant-run-b-shared-sft.zip` (`SHA-256: e8a7f9e4...d25d`), extracted privately to Git-ignored `data/artifacts/tenant-run-b-dd157eae/`. All checksums matched: `adapter_sha256` (`682ecdc9...a030`), `checkpoint_sha256` (`a8e030ad...cdd6`), `config_sha256` (`a8193c80...2467d`). Runtime: **`18.1s`** on **T4**, peak **`2.002 GiB`** VRAM, loss **`0.1326 → 0.0754`** across `8` updates (vs `0.3685` final loss on `fresh_base` Version 1).
- **Real production bug caught & fixed:** Browser `snapshot.json` download in [studio.tsx](frontend/app/studio.tsx) used `JSON.stringify(result)`, turning Python float `avg_question_chars: 54.0` into `54` and breaking SHA-256 canonical verification inside `04_tenant_adapter.ipynb`. Fixed permanently by saving raw HTTP response bytes (`await res.blob()`). Checks: Ruff clean (`173` files), pytest **`309 passed, 34 skipped in 3.69s`**, `tsc --noEmit` green.
- **Studio end-to-end verified live:** Registered Version 3 (`dd157eae-...`, `parent: shared_sft`, `Lineage Intact`, `8/8` updates, `T4`, `18s`, `0.0754`, `2.00 GiB`), and completed automatic offline **`Local comparison: Completed · 4/4 cases · attempt 1/3 · Ready for blinded review`** (`2` manual reserved + `2` frozen auto-test). Remaining manual steps: rebuild/restart frontend preview on port `3000` for the updated `studio.tsx` chunk; optionally complete the `4`-case blinded human grade in Studio. Next: **Priority 13 (final submission package)** & **Priority 14 (interview prep)**.
