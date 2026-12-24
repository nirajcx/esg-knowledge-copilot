# ESG Knowledge Copilot problems and answers

**23 December 2026 · Interview notes and local experiment record**

Use this file to explain a failure, the change and how it was checked. The [engineering log](docs/engineering-log.md) contains the longer walkthrough. The [evaluation report](docs/evaluation.md) records the comparison protocol. This summary leaves private prompts, source text, raw responses, model files and credentials outside Git.

## What changed across the project?

| Milestone | Complete out of 40 | Partial | Not found | Clarification | Status matches out of 50 |
|---|---:|---:|---:|---:|---:|
| Initial comparison | 3 | 20 | 11 | 6 | 10 |
| Routing and conversation fixes | 4 | 22 | 10 | 4 | 12 |
| Direct facts and monthly records | 24 | 9 | 7 | 0 | 32 |
| Domain relationships and policy conditions | 39 | 1 | 0 | 0 | 48 |

The first four outcome columns count only the 40 answerable questions. The last column also includes the ten controls. Both model arms produced the same counts. The latest result is a development regression measurement. **The API made zero generator calls in the final run.** It would be misleading to attribute 39/40 to the trained model or predict the same score on new questions.

## Which problems did we encounter before the last 16 cases?

| Problem | Answer and evidence |
|---|---|
| Could the supplied documents train the shared model? | The nine starter files matched the originals. Seven produced 87 tenant passages. The README and ten-question seed remained reserved. Shared training used separately reviewed sources. See [knowledge base](KNOWLEDGE_BASE.md). |
| How could a repeated example inflate validation? | Alternative units and duplicated paragraphs can cross splits. Group related rows, preserve page partitions, check normalized overlaps and freeze test prompts first. Paraphrases still require review. |
| How did training fit a free GPU? | QLoRA updated a small adapter on a frozen 4-bit base. A synthetic export/reload check preceded two shared training stages. [Training records](TRAINING.md) separate measured results from unverified checkpoint recovery. |
| Why did improved training loss fail to improve complete answers? | Workbook targets dominated validation. The model could invent a zero, cite a missing record or select a different year. Compare model-only output separately from retrieval, arithmetic and answer checks. |
| Why did a valid citation still give a bad answer? | A working link establishes identity. It may point at an irrelevant paragraph. Verify the relation between the requested subject and value, preserve conditions and recheck access immediately before delivery. |
| Why did a policy question request numeric inputs? | Keyword routing confused factor selection with arithmetic. Check intent, units, policy cues and missing dimensions before calling the calculator. |
| What failed during follow-ups? | A context phrase became part of a facility name. Resolve structured inputs from the previous accessible turn and recalculate against current rows. Never transfer a manual amount to a different fuel. |
| Why did a useful passage become a partial answer? | The verbatim guard required an entire passage. A rejected draft could also discard a second source. Keep eligible evidence, then use narrowly defined extractors for explicit facts. General excerpts stay partial. |
| How can a correct number still be misleading? | Dropping an estimate note changes the meaning. Retain the note, reject missing or duplicate readings and distinguish measured zero from unknown. Show inputs, conversions and rounding in tested code. |
| Why did a digit in a facility ID hide the policy? | A global number filter required the facility digit to appear in the policy. Check the row identifier and policy deadline separately, then verify both citations. A restricted reader cannot recover the hidden quantity. |
| What stopped a tenant from seeing another tenant's files? | Current identity, group checks, row-level security, scoped retrieval and history revalidation work together. The worker has wider privileges and remains a separate risk. |
| Did the UI prove that customer training works? | No. Studio verifies review, snapshots, handoff and registration. The browser test uses synthetic artifacts. Tenant GPU training, interruption recovery, publication and rollback remain open. |
| What slowed down first? | Search p95 at four clients rose from 16.5 to 190.8 ms as visible passages rose from 50 to 1,500. Profile index construction and move indexing to ingestion before scaling out. [Load test](SCALING.md) covers search and overview only. |
| Which setup issues affected verification? | A writable uv cache resolved local cache access. The browser suite needs a temporary API port, so the preview backend and worker were restarted around the isolated test. |

## What happened to the 16 unresolved cases?

The labels below describe failure types. They are not a copy of the private test set. “Complete” means the API returned a specific answer with verified citations on this run. It still needs independent human grading.

| # | Failure and diagnosis | Resolution | Outcome |
|---:|---|---|---|
| 1 | A grid policy mentioned several methods and scope numbers. | Match the requested region and method. Require the same document version to link the scope to purchased electricity. | Partial → complete |
| 2 | An adoption date was treated as a required source token. | Resolve the facility, check policy coverage and return the effective rule with its exception. The answer does not claim a past error occurred. | Missing → complete |
| 3 | A user-supplied opening date was absent from the policy. | Verify the full-calendar-month rule, validate the date and compute the first eligible month in code. Test December rollover and invalid dates. | Missing → complete |
| 4 | A compliance question needed more than vendor guidelines. | Join the supplier definition, obligation and review requirement. There is no verified decision for every supplier. Do not assert universal compliance. | Missing → **partial** |
| 5 | Combustion wording differed from an ownership example. | Match the equipment, ownership and combustion terms to an explicit scope definition. Reject conflicting scope evidence. | Missing → complete |
| 6 | Purchased energy and its delivery network appeared in different sentences. | Require a classification and an explicit delivery link. A terminology exception in a different sentence initially blocked this answer. A true classification exception still blocks it. | Partial → complete |
| 7 | External business travel used different terminology. | Normalize travel wording and require evidence of the ownership boundary. Read the scope number from the source. | Partial → complete |
| 8 | A ratio question retrieved mentions without explaining the purpose. | Combine the normalization operation, the activity denominator and the reason from the same source page. Cite all three. | Partial → complete |
| 9 | Mentioning two gases together did not establish their identity. | Require separate formula labels in the same statement and compare them. Co-occurrence alone is insufficient. | Partial → complete |
| 10 | A lifecycle definition went to the factor calculator. | Route conceptual coverage questions to prose. Match an explicit boundary and a same-page description of the upstream processes. | Missing → complete |
| 11 | A reference-year question matched recalculation guidance. | Look for a subject-specific purpose statement that describes the comparison or measurement. | Partial → complete |
| 12 | The requested reporting quantity differed from a permitted limit. | Link the water context to the reporting clause and retain the explicit exclusion of the alternative quantity. | Missing → complete |
| 13 | A conversion rule and its relevant unit appeared in different parts of a section. | Match the metric row and the prohibition together. Preserve the billed-unit qualifier. | Partial → complete |
| 14 | The policy spelled out the term while the user used initials. | Derive initials from the expanded term and read the referenced assessment version from the statement. | Missing → complete |
| 15 | A code example could be mistaken for the new site's actual identifier. | Extract the collision rule and label the source example explicitly. Do not allocate an identifier. | Partial → complete |
| 16 | A list of roles did not by itself prove that one person could not hold both. | Require a matching role pair and an explicit separation constraint. | Partial → complete |

**Check totals.** Nine previous partials became complete. Six previous misses became complete. One miss became partial. All 24 earlier complete statuses were retained. The separate privacy control returned a deliberate refusal where the rubric expected no match.

## How should I explain the next step?

1. **Review the outputs independently.** A private form randomizes base and adapted answer positions. An incomplete form fails closed. Identical answers provide no evidence that the adapter is superior.
2. **Create a fresh challenge set.** Ask an independent reviewer to reserve new paraphrases, exceptions, changed values, conflicting documents and unrelated negatives. Include cases that actually invoke the generator. Do not add these to training.
3. **Verify the customer workflow.** Use an authorized synthetic snapshot in a compatible free interactive GPU notebook. Test interruption, resume and artifact verification. A second account does not constitute authorization.
4. **Close deployment gaps.** Compare current and candidate customer versions, enforce release checks, test rollback and trace source deletion to affected adapters. Complete the API security mapping, load testing and private submission review.

## Append future incidents here

For each incident record the date, symptom, root cause, change, synthetic counterexample, measured result, regression and unresolved risk. Link to the relevant code or report. Retain previous measurements and keep identifiable inputs in private storage.

| Date | Symptom and root cause | Fix and check | Remaining risk |
|---|---|---|---|
| 23 Dec 2026 | Blinded review could pass with zero generator calls; `valid_labels` crashed on empty prompt metadata; `packet()` hardcoded the `"base"` arm name. | Added `generator_calls`, `generator_coverage`, `--require-generator`, `hard_blockers` vs `overridable_blockers`, guarded `valid_labels` and parameterized `baseline` in [review.py](ml/evaluation/review.py) and [report.py](ml/evaluation/report.py). Verified in [test_review.py](ml/tests/test_review.py). | Human grades on the 50-case form and a fresh generator-covering challenge set are still pending. |
| 23 Dec 2026 | `/runs/{run_id}/{action}` shadowed `/runs/{run_id}/publish` (HTTP 422) because FastAPI matches routes in declaration order. | Moved `/publish` ahead of `/{action}` in [studio.py](backend/app/api/studio.py). Verified in [test_releases.py](backend/tests/test_releases.py) against PostgreSQL with migration `0006`. | Live browser E2E for the new grading/publish UI is still pending. |
| 23 Dec 2026 | Tenant releases had no gate, rollback pointer or stale-source check, and could misattribute shared-model answers to a tenant adapter. | Added migration [0006_model_releases.py](backend/alembic/versions/0006_model_releases.py), [releases.py](backend/app/services/releases.py), Studio UI and honest `active_adapter` metadata with `serving_mode="registry_only_extractive"`. Verified hard-blocker rejection, >=20-char override, atomic rollback, RLS isolation and stale-lineage block in PostgreSQL. | Dynamic per-tenant LoRA weight loading and authorized GPU notebook 04 execution remain open. |
| 23 Dec 2026 | Assignment audit flagged missing OWASP API Security Top 10 mapping, missing rough USD/1k serving cost estimate and no source-deletion auto-retirement cascade. | Added `API1–API10` in [SECURITY.md](SECURITY.md), assumption-labeled USD 0.21–0.61/1k table in [SCALING.md](SCALING.md), migration [0007_source_deletion.py](backend/alembic/versions/0007_source_deletion.py), `DELETE /api/files/{id}` auto-retire/cancel cascade and [colab_tenant_checklist.md](docs/colab_tenant_checklist.md). | Physical blob purge/crypto-shredding, live Colab notebook 04 run + resume proof and human evaluation grades remain open. |
| 23 Dec 2026 | Notebook 04 had static checks only; Downloads contained an older `resume.pt` alongside the new step-10 checkpoint (`resume (1).pt`); `northwind` browser session could not view `contoso`'s run. | Verified SHA-256 before resume, completed **free Colab Tesla T4** synthetic 12-example run with fresh restart recovery (step 10 → 11–12, exact prefix match `True`) and registered `12 / 12` (`candidate`) under `contoso.admin`. Recorded in [TRAINING.md](TRAINING.md). | Synthetic pipeline/recovery proof only; domain evaluation, 18-question generator challenge and dynamic LoRA loading remain open. |
| 23 Dec 2026 | Prior 39/40 dev run made zero generator calls; shared retrieval uses BM25 only and strict verbatim checks block paraphrased drafts. | Executed fresh **18-question shared-generator challenge** on Apple MPS (`0` held-out overlap, `18/18` prompt parity, `9/18` called generator). Stage B raised valid draft citation syntax from **0/9 to 7/9** (`14/14` links valid, `0/9` accepted verbatim). Aggregate metrics recorded in [evaluation.md](docs/evaluation.md). | Shared semantic indexing, paraphrase support verification, independent human grading (`0/36` and `0/100`) and dynamic LoRA loading remain open. |
| 23 Dec 2026 | Shared BM25-only retrieval missed 9/18 paraphrased/adversarial questions before generation. | Added checksum-verified offline BGE index (`scripts/build_shared_index.py`, `1165×384` float32, no pickle) + RRF fusion in [retrieval.py](backend/app/services/retrieval.py) and [test_shared_vectors.py](backend/tests/test_shared_vectors.py). Rerun raised generator reach **9/18 → 18/18**, verified links `14/14 → 36/36`, Stage B valid syntax **16/18 (88.9%)** vs Base **0/18**, median `3.373 s` vs `5.775 s`. | Adversarial near-matches also returned `partial` (precision-recall trade-off); human grading, paraphrase verification and dynamic LoRA loading remain open. |
| 23 Dec 2026 | Security red-team probe caught paraphrased/zero-width/special-token prompt injections (`7/13` direct, `1/5` indirect initially) and unmasked `(555) 234-5678` phone format. | Hardened [text_cleaner.py](backend/app/services/document_processing/text_cleaner.py) (`has_instruction()`, zero-width stripping, multi-word override/jailbreak/repeat-above/chat-token rules, NA phone mask) and reused in `passages.py`. Verified **13/13** direct, **5/5** indirect, **4/4** PII/secret, real `Vendor_Guidelines.pdf`, **212 passed** default pytest, and **zero regressions** on the 50-case paired run (`application-20261223T174119769087Z`). | Regex rules cannot stop every multilingual/semantic/encoded injection; prompt isolation, quote checks and human review remain essential. |
| 23 Dec 2026 | Backend success masked missing Next.js proxy routes and inconsistent size limits. | Added scoped routes and aligned limits. Chrome exercised two synthetic releases, mobile grading, rollback, cancellation and unrelated deletion. | Imported metadata requires human verification. |
| 23 Dec 2026 | Rollback could bypass publication. Repeated deletion could use stale state. Saved labels could survive group revocation. | Bound rollback to prior evaluation approval, locked and refreshed deletion state, and removed transient labels from history. Duplicate bytes keep the deleted record. | History is mutable database JSON. Physical purge and dynamic serving remain open. |
| 23 Dec 2026 | Step 10 could be overwritten before download. The checkpoint hash prints before report creation. | Documented a private hosted pause after result writing. Static checks passed on four notebooks. Ruff and frontend checks passed. Default tests passed 204 with 21 skipped. Full suite passed 225 in 53.84s. | Hosted recovery and independent human grading remain unverified. |
| 24 Dec 2026 | Published tenant adapters were registry metadata only (`registry_only_extractive`); weights were discarded after upload validation. | Added immutable SHA-256-verified storage ([adapter_store.py](backend/app/services/adapter_store.py)), bounded LRU multi-adapter manager ([adapters.py](ml/inference/adapters.py)), `GET /api/models`, chat model selector ([chat.tsx](frontend/app/chat.tsx)), honest `serving_mode`/`fallback_reason`, and eviction on rollback/retire/delete. Verified 215 default pytest, 8/8 Postgres integration tests, and real offline MPS switching on Colab T4 adapter `068f71ec...` (`lora_B` norm `0.153205` vs `0.017678`). | Independent human grades, browser E2E for model selector and physical blob purge remain open. |
| 24 Dec 2026 | Strict single-passage verbatim check rejected all `18/18` Stage B drafts on the 18-case run; BGE distances overlapped completely between `answered` (`0.191–0.308`) and `not_found` (`0.199–0.337`). | Added multi-sentence/multi-source `verify_grounded_draft()` ([evidence.py](backend/app/services/evidence.py)) with per-sentence citations, numeric/negation/condition checks, and framework hygiene in [retrieval.py](backend/app/services/retrieval.py) without overfitting `max_distance`. Verified **220 default pytest**, **0/6 adversarial false positives**, and **zero regressions** on 50-case paired run (`application-20261223T204655845789Z`). | `15/18` Stage B drafts omit citations on non-final sentences and `3/18` paraphrase; independent human grading and per-sentence citation training remain open. |
| 24 Dec 2026 | Manual evaluation packs lacked mandatory baseline binding, stale-release rejection, trust separation and `override_kind` tracking. | Added [auto_eval.py](backend/app/services/auto_eval.py) on candidate registration, `enforce_baseline=True`, expanded hard blockers (`pii_leakage`, `cross_tenant_leakage`, `prompt_injection`, `source_integrity`), `self_reported_import` labeling, `override_kind` (`synthetic_demo` vs `production_admin`), and Studio grading progress counter ([studio.tsx](frontend/app/studio.tsx)). Verified **228 default pytest**, **13/13 Postgres tests**, `alembic check` clean, and frontend build. | Independent human grading and automated background execution of the offline model comparison runner remain pending. |
| 24 Dec 2026 | Security audit flagged the hardcoded demo password in `seed_demo.py` and missing dry-run artifact purge CLI. | Replaced with `secrets.token_urlsafe(20)`, added dry-run-by-default [retention_purge.py](scripts/retention_purge.py) and [submission_security_checklist.md](docs/submission_security_checklist.md), verified `uv lock --check --offline` (72 pkgs), **228 default pytest**, and **192/192 load test** (`0` failures). | Production gaps remain: TLS/OIDC/MFA, CI CVE scanning, physical blob purge/crypto-shredding, and moving lexical indexing to ingestion. |

## 24 December integration review

- Queued comparisons could be graded before inference. Studio hides the placeholder form and the API returns 409. The execution worker is still pending.
- The browser fixture omitted the active baseline for version two. It now uses the first run ID. Mobile controls can shrink to fit, and the test respects the per-user rate limit.

## Automatic model comparison, 24 December 2026

- **Issue.** The registration hook queued empty A/B forms. Reviewers had no locally measured outputs.
- **Fix.** Run the base, published version when present and candidate with identical evidence. Verify claims and persist results before enabling grading. Keep manual imports separate.
- **Recovery.** Enable offline inference, refresh Studio and use Run local comparison after interruption. Missing or stale artifacts require correction first. The database rejects duplicate execution through row locking and completed-job checks.
| 24 Dec 2026 | Stage B SFT had `0/18` raw accepted answers even after adding `verify_grounded_draft()`. | Audited `sft_train.jsonl`: **`1,531/1,531` multi-sentence examples lacked per-sentence inline tags**. Real MPS prompt test (Treatment A) regressed syntax `16/18 → 12/18` and slowed latency `3.373 → 4.045 s` (rejected). Added unambiguous exact-span `repair_citations()` ([evidence.py](backend/app/services/evidence.py)) + tests (**229 passed, 23 skipped**), and authored [sft_v2_plan.md](docs/sft_v2_plan.md). | Additional authorized Colab SFT v2 training is genuinely required (`per-sentence tags` + `balanced guidance/abstention` data). |
| 24 Dec 2026 | `run_comparison()` (commit `9032b1d`) held one DB transaction across GPU inference and lacked leases, retries, cancellation, progress and `evaluation_mode`. | Refactored [eval_runner.py](backend/app/services/eval_runner.py) into 3 short RLS-scoped transactions (`_claim` → GPU loop + `_heartbeat` → `_commit`), added 5-min leases, max 3 retries, `EVAL_CATEGORIES` (12), cancel endpoint, incomplete-job gate block, and Studio controls ([studio.tsx](frontend/app/studio.tsx)). Verified **230 default pytest**, **15/15 Postgres tests**, **`alembic 0008 (head)` clean**, and frontend build. | Independent human grades and background full-application category suite execution remain pending. |

## Release review, 24 December

- **Successful local grading could block publication.** The graded summary dropped the runner completion flag. Preserve the flag and test the resulting publish gate against the active baseline.
- **Expired workers could overwrite a retry.** Validate the attempt number, state and lease before every progress, failure and completion update. Keep cancelled jobs as historical records and allow a replacement.
- **Incorrect citations could be silently reassigned in experimental repair.** Reject existing mismatched tags and incomplete sentence matches. The helper remains outside live serving.

## 24 December 2026 · SFT v2

- **How can a model learn when to abstain?** Pair the same records with an answerable question and a related question whose requested detail is absent. Check the negative labels independently before training.
- **How do we prevent misleading validation results?** Reject shared locations and evidence windows, screen similar questions before sampling, and report cross-document and near-match losses separately. [Preparation checks](docs/sft_v2_plan.md) establish data integrity only.

## 24 December 2026 · SFT v2 export

**Why keep v2 offline despite lower loss?** On six diagnostic prompts, the model still inverted a unit and treated a missing supplier response as zero. The two citation matches involved empty sets. Track citations on evidence-bearing cases separately and check missing-data handling before promotion.

## 24 December 2026 · Three-way evaluation

- **Can correct source IDs establish grounding?** V1 matched 10/12 expected label sets but only one raw draft passed all checks. Verify each claim and required evidence separately.
- **Can copying evidence answer an unsupported question?** One v1 negative draft passed the text verifier. Check whether the evidence actually supplies the requested detail. Count exact abstentions separately from natural-language refusals.
- **Should v2 replace v1?** Keep v2 experimental. It matched two expected label sets and passed zero raw answerable cases. One additional case passed offline citation repair.

## 24 December 2026 · Missing requested details

**Can a real quote still be an incomplete answer?** Yes. A weekly schedule does not establish a year. Check explicit constraints against the actual cited claim before returning an answer. The new checks caught synthetic mismatches but missed the earlier v1 false positive and rejected one valid reference control. Do not infer an accuracy gain.

## 24 December 2026 · Roles and linked measurements

- **Why was a cited answer accepted for the wrong role?** The question and the claim referred to the same subject, but the evidence described a different action. Check the actor, action and object together. Reject negated actions and agentless approvals when an actor is requested.
- **Why was a valid two-record answer rejected?** Literal token overlap missed related verbs and measurement nouns. Normalize these terms only for relevance checks, then require support from the original cited text. Keep reference controls separate from generated answers.

## Priority 7 — Why correct refusals could fail and an untested model could pass

Studio used normalized overlap keys as prompts and assigned every case an answered target. A successful guard or retrieval fallback could dominate the result even when no useful generated answer passed. The [labeled workflow](docs/training_studio.md#labeled-reservations) preserves questions, binds optional answer and evidence labels to the digest, separates draft rejection from returned leakage, and requires a graded generated answer plus a negative case. Completed local comparisons take precedence over manual imports for the same baseline.

The [fresh comparison](docs/evaluation.md#priority-7--labeled-studio-checks-and-fresh-generator-comparison) exposed a second issue. Even with both records supplied, no model passed a two-record case. No negative draft returned the literal abstention token. Retain the verifier. Investigate multi-record citation formatting and abstention on separate development examples before seeking independent approval.

## Priority 8A — Leakage-safe tenant splitting and behavior examples

- **How did we avoid breaking `04_tenant_adapter.ipynb` and old snapshots?** Notebook 04 asserts `answer in quote` and `steps == len(examples) * epochs`. Only approved `positive` `train` rows enter `pack["examples"]`; `train_behavior_examples`, `validation_examples` and `auto_test_examples` stay frozen locally in deferred `run.snapshot["splits"]`, while safe aggregate metadata and checksums live in `settings["split"]` (bound into `run.digest`). Omitting `split` on `POST /queue` preserves `legacy_all_train`. No migration was needed (`alembic 0008 head`).
- **What real near-duplicate gap did tests catch?** Pairs differing only by a plural (`meter`/`meters`, `emission`/`emissions`) scored `7/9 = 0.7778`, slipping below the `0.80` Jaccard threshold. Adding light trailing-`s` normalization inside `dataset_split.token_set()` (leaving `question_key` untouched) caught both cross-split near-duplicates and reserved-question leakage.
- **How are insufficient datasets handled?** Single-source datasets put all examples in one `file:<filename>` group, honestly producing `insufficient` (`insufficient_source_groups`, `empty_validation_split`) and HTTP `409` unless the admin explicitly acknowledges `allow_insufficient`. Datasets with zero positive `train` rows remain blocked (`409`) even when acknowledged.
- **Test fixture lesson:** Module-scoped `platform` reuse caused the second PostgreSQL test in `test_dataset_split.py` to hit a revoked `finance=False` flag and an already-populated `finance` Studio. Fixed via `try/finally` restoration and using the untouched `staff` dataset. Final checks: Ruff 160 files clean, default pytest `295 passed, 26 skipped`, `test_dataset_split.py` `7/7`, frontend `check && build` clean, 4 notebooks static OK, isolated Chrome E2E passed (`1m12s`).
- **Remaining limits:** Semantic paraphrase leakage beyond lexical Jaccard requires human review; behavior training examples stay local until a future authorized notebook supports non-excerpt targets.

## Priority 8B — Quotas, parent adapter lineage and manual GPU recovery

- **Why keep `fresh_base` alongside `shared_sft` / `shared_cpt`?** Both Stage A CPT and Stage B SFT share the exact pinned `Qwen/Qwen2.5-1.5B-Instruct` revision (`989aa7980e4cf806f80c7fef2b1adb7bc71aa306`) and rank-8 `q_proj`/`v_proj` LoRA layout, so continuing from a verified shared parent is technically compatible. Keeping `fresh_base` as default preserves backward compatibility and isolated tenant runs without shared weight dependency.
- **How do we prevent incompatible or tampered parent weights and broken resumes?** Studio verifies SHA-256, non-symlink paths, safetensors headers, base revision and PEFT config before queueing (`409`/`422`), freezes lineage in `settings["parent_adapter"]` and `run.digest`, and rejects mismatched `base_model`, `base_revision`, `parent_adapter_sha256`, `resumed_from_step` or `resumed_from_checkpoint_sha256` on result registration. `adapter_store` persists parent lineage inside immutable `manifest.json`.
- **How are interruptions handled without faking a GPU scheduler?** `POST /runs/{run_id}/failure` records durable interruption history (`colab_runtime_disconnected`, `cuda_oom`, `free_gpu_unavailable`, etc.) in `run.events` while preserving prior verified checkpoints and `run.report`, surfacing exact `resume.pt` recovery instructions. `handoff.remote_orchestration` is always `false`.
- **Verification:** Ruff 162 files clean, default pytest `300 passed, 27 skipped`, `ESG_TEST_POSTGRES=1` Studio/pipeline suite `38 passed in 22.99s`, 4 notebooks static OK (`RUN_TRAINING = False`), `frontend check && build` clean, isolated Chrome E2E passed (`1m12s`), all 3 local parent options verified (`fresh_base`, `shared_sft`, `shared_cpt`).
- **Remaining limits:** Updated notebook 04 (`04be778c...6110`) awaits an authorized free Colab/Kaggle GPU trial for the `shared_sft`/`shared_cpt` path; token estimates are heuristic (`chars/4 + 48`).

## Priority 9A — Safe feedback-to-training review queue

- **How did we avoid weakening private `chat_turns` RLS?** Added a separate `feedback_reviews` table (migration `0009`) that omits `owner_id` from admin API responses, anchors mixed-source turns to the most restrictive dataset (`finance` over `staff`), enforces live dataset group access in SQL RLS, and cascades deletion when the owner deletes the conversation (while keeping converted Studio draft provenance and `audit_events`).
- **How do we prevent feedback poisoning and silent auto-training?** Feedback submission rejects PII/secrets/injection patterns (`clean_text`). Admin conversion requires matching dataset boundary, live intact source status (`deleted`/`changed` → `409`), `rights_confirmed: true`, exact/near-duplicate reserved overlap checks and duplicate checks — and **always** enters Studio as **`pending`** (never `approved`). Exported `snapshot.json` strips `provenance` so internal feedback IDs never leave the DB.
- **Test catches:** `test_conversations.py` asserts exact feedback dict keys when `category`/`correction` are absent (preserved via `_format_feedback()`); `Citation` carries `file_id` rather than `version` (resolved from `SourceFile.version`). After fixing module-scoped fixture reuse in `test_feedback_review.py`: Ruff 165 files clean, default pytest `300 passed, 33 skipped`, PostgreSQL `test_feedback_review.py` `6/6` (plus `34/34` regression tests), `frontend check && build` clean, isolated Chrome E2E passed (`1m12s`).
- **Note:** Run `uv run --locked alembic upgrade head` on existing persistent installations to apply migration `0009`.

## Priority 9B — Privacy-safe admin analytics

- **How can admins see tenant-wide trends without reading analysts' private chats?** Migration `0010` adds scalar-only `chat_usage_events` (status, serving mode, `used_generator`, latency, timestamp — zero prompt/answer/source text) with self-insert RLS and admin-only select RLS. Raw `chat_turns` stays strictly owner-only.
- **PostgreSQL catches:** (1) `INSERT ... RETURNING created_at` triggers `SELECT` RLS checks, blocking analysts until `{"implicit_returning": False}` was added on `ChatUsageEvent` (matching `AuditEvent`). (2) Calling `func.coalesce(col, "uncategorized")` separately in `SELECT` and `GROUP BY` generated two distinct SQL bind parameters (`GroupingError`); reusing one expression fixed it.
- **Verification:** Ruff 168 files clean, default pytest `300 passed, 34 skipped`, PostgreSQL `21 passed, 2 skipped` (`test_admin_analytics`, `test_feedback_review`, `test_conversations`, `test_postgres`), `frontend check && build` clean, isolated Chrome E2E passed (`1m12s`).
- **Remaining limits:** Run `uv run --locked alembic upgrade head` on existing persistent DBs (`0010`); stateless `/api/chat` is not logged in `chat_usage_events`; cost figures are illustrative estimates (`$0.41 / 1k` midpoint), not billed spend.

## Final assignment readiness audit — 24 December 2026

- **What real code defect did the final audit catch?** Standalone stateless `POST /api/chat` bypassed `chat_usage_events`, while `conversations.py` called `chat()` directly. Extracted `run_chat()` + `record_usage()` in [chat.py](backend/app/api/chat.py) so both paths log exactly one scalar-only telemetry event with zero double-counting. Post-fix Postgres tests passed (`6/6` analytics/conversations, `50/50` tenant adapters/grounding/facts).
- **What stale documentation claims were corrected?** `SECURITY.md` still mentioned a public starter password and migrations `0001–0008`; `ARCHITECTURE.md` still said no customer weights enter serving; `README.md`, `assignment_compliance_matrix.md`, `submission_checklist.md` and `final_project_report.md` predated Priorities 7–9B (`0009–0010`, `49` OpenAPI paths).
- **What still blocks a production or model-win claim?** Persistent DB at `0008` (needs `alembic upgrade head` for `0009–0010`), offline CVE scanners (`pip-audit`/`npm audit`), pending independent human grades (`0/100`, `0/36`), weak generator two-record/abstention scores (`0/4` on 12-case panel vs `39/40` deterministic API regression), and authorized private artifact delivery. See [final_submission_audit.md](docs/final_submission_audit.md).

## Why did the split, grading and dashboard counts disagree?

The queue used positive training rows, the estimates used every approved row and the automatic comparison read only the manual set. Estimates now follow the selected export. The comparison uses both manual and automatic test cases. The notebook receives only approved positive training rows and aggregate metadata. A positive rating can withdraw a pending review. Model activity includes rejected drafts, while the serving label describes the final answer. See the [integration review](docs/engineering-log.md#post-antigravity-integration-review) for test results and dependency changes.

## Priority 11 — Why did SFT V2 score 0/8 on the challenge panel while lowering val loss?

- **Root cause:** SFT V2 only ran **`38` optimizer updates** (`297` rows, `effective_batch=8`, `epochs=1`, `lr=2e-5`, `4` warmup steps) from Stage A CPT, which had zero citation or `NOT_FOUND` training. On the 12-case challenge panel, V2 generated text identical to Base on **`11/12`** cases (`mean Jaccard 0.972`) and produced `0` citation tags on **`12/12`** cases.
- **Why didn't SFT V1 pass `dual` or `negative` cases?** V1 copied verbatim evidence on **`3/4`** `dual` cases (`repair_only=3/4`) but dropped tags because it had only `3` `cross_document` rows (`0.14%`) and `1,524` trailing-only multi-sentence targets. It cited `[S2]` on all negative cases because it had **`0/2,077`** `NOT_FOUND` rows. Meanwhile, `reference_controls` passed `12/12` and `8/8`, proving `verify_answer()` is not blocking valid cited answers.
- **Fix prepared (untrained):** Built reproducible SFT V3 candidate `5ea3e98bcd679b27` (`SHA-256: 2a744900...f59cf1`) via [ml/data_preparation/sft_v3.py](ml/data_preparation/sft_v3.py) with single-space inline per-sentence tags (`0` `\n`, `0` trailing-only), `79` balanced `cross_document` rows (`[S1]:38 / [S2]:41`), `24` unique `NOT_FOUND` rows (`12` 1-source, `12` 2-source zero-overlap distractor), `100%` verifier-checked prose (`208/208` train, `29/29` val; `23` noisy train candidates filtered), `98` pinned evaluation questions excluded, and a convergence-matched `3`-epoch schedule (`BATCH=1`, `ACCUM=4`, `lr=5e-5`, **`241` updates**). Added [ml/tests/test_sft_v3.py](ml/tests/test_sft_v3.py) and [docs/sft_v3_readiness.md](docs/sft_v3_readiness.md).
- **Bugs caught offline:** Fixed silent notebook replacement mismatch (`train` vs `train_seqs`, `random.Random` vs `Random`, epoch-boundary reshuffle) by adding hard replacement assertions and testing `read_pack()` directly on the generated ZIP; fixed duplicate negative questions by alternating 1-source and 2-source `NOT_FOUND` rows. Verification: Ruff `172` files clean, `pytest -q` `309 passed, 34 skipped in 2.65s`, `5/5` notebooks static OK, two-build SHA-256 match confirmed.

## Priority 12 (Run A) — Why did SFT V3 hit 10/10 single-record yet get blocked?

- **Measured win:** Free Tesla T4 run (`419.1s`, `2.2 GiB`, `241` updates, `SHA-256: 81c0a479...3464`) dropped val loss **`0.5745 → 0.1204`** and lifted single-record strict grounded accuracy to **`6/6`** (`comparison` `indirect`, up from `1/6` V1) and **`4/4`** (`challenge` `single`, up from `2/4` V1) at **`0.70–0.77s`** median latency. This confirms SFT V2 really failed from severe under-training (`38` updates).
- **Why blocked (safety gate):** Negative guard leaks rose from **`0/10`** (Base/V1/V2) to **`5/10`** (`4/6` `near_match`, `1/4` `negative`). Every leak copied a verbatim `[S2]` sentence and passed `verify_answer()`.
- **Root cause (classic causal LM token-weighting bug):** `NOT_FOUND` is ~3 tokens, while `guidance`/`cross_document` targets are 30–70 tokens. Under token-weighted averaging, `near_match` contributed only **`1.8%`** of validation loss tokens (`24/1,370`) vs **`87.8%`** for `guidance` + `cross_document`, leaving `near_match` loss at `1.790` (100× higher than `guidance` `0.018`).
- **Action:** **Do not promote SFT V3.** Equal per-example SFT V4 ablation executed next (below).

## Priority 12 (Run A2) — Did equal per-example weighting fix SFT V3?

- **What improved (controlled A/B, only `loss / len(group)` changed):** Val loss dropped **`0.1204 → 0.0752`**, `near_match` loss collapsed **`1.7903 → 0.1549` (11.5×!)**, diagnostic samples jumped **`3/6 → 5/6`** (including exact `NOT_FOUND`), `comparison` `near_match` guard leaks dropped **`4/6 → 2/6`** (cited **`6/6 → 3/6`**), `two_records` citation labels rose **`4/6 → 5/6`**, and single-record accuracy held **`10/10` (`100%`)**.
- **What stayed blocked:** Total negative guard leaks dropped **`5/10 → 3/10`** (still above the `0/10` release gate), and `NOT_FOUND` outputs remained `0/10` on unseen negative panels.
- **Takeaway (data bottleneck, not optimizer bottleneck):** Fitting `24` unique `EXTRA` negatives to `0.155` val loss without unseen-panel generalization proves that expanding **diverse, verified negative examples** — not tweaking LR or epochs further — is what unlocks safe abstention. Neither V3 nor V4 is promoted.

## Priority 12 (Run B) — Why did Studio's downloaded `snapshot.json` fail Colab's SHA-256 check?

- **Root cause:** `frontend/app/studio.tsx` re-serialized the `/export` response using JS `JSON.stringify(result)`. When Python's `round(x, 1)` emitted an integer-valued float like `avg_question_chars: 54.0`, JS parsed it as `54` and serialized `54` (stripping `.0`), causing `04_tenant_adapter.ipynb` to compute digest `d99b1717...` instead of `7bb3d7f5...`.
- **Fix:** `/export` in [studio.tsx](frontend/app/studio.tsx) now saves raw HTTP response bytes (`await res.blob()`), preserving Python's exact canonical JSON (`tsc --noEmit` green).
- **Verified Colab T4 `shared_sft` result:** Run `dd157eae-5643-4c39-86c0-87136d1a85e7` loaded `shared_sft` (`a5582a97...a2410`), passed all SHA-256/architecture checks, trained `8` updates in **`18.1s`** (`peak 2.002 GiB`, loss **`0.1326 → 0.0754`**, vs `0.3685` final loss on `fresh_base` Version 1), and exported verified `adapter_model.safetensors`, `adapter_config.json`, `report.json`, and `resume.pt`.
