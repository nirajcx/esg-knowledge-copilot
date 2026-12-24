# Engineering log

The full pre-consolidation chronology through Priority 12 is available in Git at `cf8730e`. The entries below follow the decisions that changed the implementation. The [case review](../problems_and_ans.md) owns the sixteen unresolved questions, the [evaluation record](evaluation.md) owns benchmark results, and the [audit](final_submission_audit.md) owns the current test counts.

## 22 December · Building a usable corpus

### Preserve evidence before retrieval

An Excel value needs its column, unit, facility and month. A PDF policy needs its heading and page. A Word file can paginate differently across readers. Flattening everything into a text string would make exact answers hard to check.

The importer keeps cleaned passages alongside source coordinates and structured table fields. It uses original file bytes for the digest, preserves physical spreadsheet rows and treats explicit Word page breaks as boundaries. It skips unsafe rows, formula cells and spreadsheet errors with warnings. Duplicate uploads and retried jobs need separate controls, so the backend also uses content checks, job leases and retries.

**Evidence.** The original seven sources reproduced their hashes and passage count in a disposable database. [Parser tests](../backend/tests/test_ingestion.py) and [database tests](../backend/tests/test_postgres.py) exercise parsing, duplicate handling and worker recovery. The viewer shows cleaned content. OCR, exact rendering and broad masking coverage remain limited.

### Prevent validation leakage

A single activity can have several units. Splitting each row independently could put near-identical examples on both sides. Repeated paragraphs can create the same problem across PDFs.

The pipeline reserved the evaluation questions before generating examples, grouped related rows and pages, compared normalized text and checked overlapping evidence sequences. It preferred validation records when repeated material appeared. Suspicious or unsupported pairs stayed out of the training archive.

| Preparation step | Recorded outcome |
|---|---|
| Continued pretraining selection | 2,714 candidates yielded 1,165 training and 290 validation passages. The filters excluded 106 table/template, 289 noisy or unsafe, 388 overlapping and 476 balance-related candidates. |
| Supervised selection | 4,526 candidates yielded 2,077 training and 247 validation examples. Another 2,202 stayed pending review, including 141 automatically linked cross-document pairs. |
| Distribution check | 1,928 training examples used a single workbook record. Only three were verified cross-document examples. Workbook answers accounted for 92.4% of validation targets. |

**Trade-off.** Screening reduced direct overlap. Templates and paraphrases can still cross splits, and the workbook-heavy mix limits what an aggregate score says about policy reasoning. See the [passage builder](../ml/data_preparation/cpt.py) and [supervised builder](../ml/data_preparation/sft.py).

### Fit the model to the available GPU

The project started with Qwen2.5-1.5B-Instruct. QLoRA keeps the large base model frozen in 4-bit form and updates small low-rank matrices. The rank-8 adapter trained 1,089,536 parameters, about 0.0705% of the model. This reduced the memory requirement and made the adapter small enough to export separately.

The synthetic smoke run tested export and reload. Continued pretraining then exposed the model to ESG text, followed by supervised training on reference answers. Lower loss did not prevent a model from supplying zero for a missing quantity. We separated answer generation from numeric checks and kept [training measurements](../TRAINING.md) distinct from task accuracy.

## 23 December · Recovering answerable questions

### The calculator received policy questions

A keyword such as “factor” appears in both a request for a number and a request for the approval process. An early fix then routed a bare unit abbreviation into calculation and over-filtered policy passages. This lost a definition and part of a cross-document answer.

The [router](../backend/app/services/questions.py) now considers calculation verbs, amounts, policy language and missing dimensions. The [policy filters](../backend/app/services/policy.py) reserve strong topic filtering for explicit policy searches. An ambiguous factor choice asks for clarification. An explicit grid table lookup may infer the method only when one row matches the region, year and unit. Electricity emissions still require a method.

**How to demonstrate it.** Ask who approves changes to a factor register. Then ask for emissions from a supplied amount. Show which request invoked a helper. Test a table with both market and location methods and confirm that the service asks for the missing choice.

### A follow-up discarded the period or treated context as a facility name

The facility switch failed even though a valid row existed. Phrases referring to the same fuel and month became part of the facility label. Reusing the previous answer's number would have hidden the error.

The [follow-up resolver](../backend/app/services/followups.py) carries forward structured inputs, removes supported context phrases and resolves the new facility and period against current permissions. A fuel switch clears incompatible method information. Reusing a manually supplied quantity for another activity is blocked. A global fuel factor requires explicit confirmation when a regional match is unavailable.

**Result.** The facility switch produced the fourth complete answer. [Conversation tests](../backend/tests/test_conversations.py) cover separate owners, concurrent turns, permission changes and feedback. Long-range conversation reasoning remains open.

### The model found useful evidence but could not return a complete answer

At the four-answer milestone, **22 of 40** answerable cases already had excerpts. Another ten returned no match and four asked for clarification. The model had to reproduce a whole passage to satisfy the verbatim check. Short correct fragments and unsupported paraphrases both fell back to excerpts. A rejected draft could also discard the second source by selecting only one label.

The first repair filtered unsafe or mismatched prose before the final two passages were selected and kept both eligible excerpts when a draft failed. The [retrieval service](../backend/app/services/retrieval.py) combines BM25 keyword search with optional BGE vector search for tenant material. Reciprocal rank fusion combines positions without comparing unlike score scales. The shared library remains lexical and opt-in.

The next repair added [direct fact extraction](../backend/app/services/facts.py) over eligible passages. It checks the subject, requested relationship and value in the source. It handles explicit deadlines, approval statements, retention periods, thresholds, identifiers, evidence rows and some acronym expansions. Conflicting matched facts trigger clarification. General excerpts remain partial.

**Synthetic walkthrough.** A policy says “Audit logs are kept for 18 months.” The question asks how long audit logs are kept. The service must connect the subject to the retention phrase before returning 18 months with a citation. If the duration belongs to invoices, it cannot answer about audit logs. A second matching policy giving 30 months requires clarification. These checks are in [test_facts.py](../backend/tests/test_facts.py).

### A number without its conditions could mislead the user

The original calculator handled energy and fuels. Other questions needed monthly water, waste or notes. A correct water value could still imply a measured reading if the estimate flag disappeared.

The [calculator](../backend/app/services/calculations.py) now reads those fields directly. A city must resolve uniquely for an activity lookup. Missing, duplicate or unusable values stop the lookup. Safe notes accompany the reading. Factor matching checks the activity, region, year, method and denominator. Decimal arithmetic preserves intermediate precision, with rounding at presentation.

**Synthetic example.** For 8,000 kWh and an illustrative 0.45 kg CO₂e/kWh, the helper computes 8,000 × 0.45 = 3,600 kg CO₂e, then divides by 1,000 to get 3.60 tCO₂e. A missing reading is unknown. A recorded zero is a valid value. Percentage change from a zero baseline is undefined.

### One answer needed two independently checked sources

A question about an estimated reading and its replacement deadline needs a marked row and a policy. Early testing with facility code `D-4` failed because the policy was required to contain the digit 4. That number identified a site and had no bearing on the policy.

The [estimate service](../backend/app/services/estimates.py) separates the clauses. It requires one matching marked row and an explicit replacement rule. It verifies all citations before release. For a missing supporting document, it matches the evidence type and the fallback procedure within the same file version. It preserves the distinction between permission to estimate and the obligation to replace the estimate.

**Evidence.** A synthetic PostgreSQL test gives a Finance reader the joined result. A staff reader and another tenant cannot recover the restricted quantity or helper output. Incomplete or conflicting evidence cannot produce a complete join. These are narrowly supported English patterns. General multi-document reasoning remains open.

### A related passage could still answer the wrong question

**Problem.** After the 24-answer run, eight domain and eight organization-specific cases remained incomplete. The [problem register](../problems_and_ans.md) records all sixteen. Keyword overlap missed some relationships and sometimes matched a different rule about the same subject. A calendar input could be mistaken for a number the policy had to contain.

**Decision.** [Domain extraction](../backend/app/services/relations.py) reads an explicit classification, subject and supporting qualifiers. Separate same-page passages can supply a measurement context, a lifecycle boundary or the reason for a ratio. [Tenant rules](../backend/app/services/policy_answers.py) check the method, applicable scope, document identity and policy conditions. A date calculation applies a verified full-month rule in code. General retrieval keeps its numeric constraints. The system reports the exception to a historical policy without inventing whether a particular record met it.

**Counterexamples.** The first application rerun reached 38/40. A naming exception elsewhere in a paragraph had suppressed a supported classification. The revised rule still rejects a genuine scope exception or missing delivery link. A role list alone cannot establish mandatory separation. A supplier guideline cannot establish universal compliance. A wrong-version policy, conflicting classification and invalid date are covered in [synthetic tests](../backend/tests/test_relations.py).

One supplier compliance question remained partial because the available policy did not establish an outcome for every supplier.

### Better retrieval exposed a generation problem

Lexical ranking missed indirect wording. The shared library gained a checksum-verified embedding index, combined with lexical ranks using reciprocal rank fusion. More cases reached generation, yet the verifier still rejected the drafts. We kept the retrieval change and investigated the model independently. See the [shared-library challenge](evaluation.md#fresh-18-question-shared-generator-challenge-23-december-2026).

### A checkpoint had to survive a fresh runtime

An uninterrupted run could overwrite the intermediate checkpoint. During the first synthetic tenant trial, we preserved the step-ten file and its digest, registered progress and restarted the hosted runtime. Updates eleven and twelve completed with the previous loss history intact. This tested the original fresh-base path. The [revised shared-parent procedure](colab_tenant_checklist.md) needs its own trial.

## 24 December · Grounding and evaluation

### Citation syntax hid unsupported claims

An answer could end with a valid tag while earlier sentences lacked support. The verifier now checks each claim and rejects changed numbers, negations, conditions and obligations. Adding stronger instructions to the prompt reduced valid citation syntax from 16/18 to 12/18 on the archived experiment. We rejected that prompt change. The [repair helper](../backend/app/services/evidence.py) handles unambiguous exact spans only and remains a diagnostic.

### Source fidelity did not establish relevance

**Problem.** A verbatim citation established document preparation but did not establish approval. The previous question check focused on subject overlap, so it accepted a different responsibility. In a separate two-source control, different forms of a measurement term left no shared topical token and a valid answer was rejected.

**Change.** Chat and automated Studio evaluation now check recognized role questions against the action and object in the cited claim. Negation, permission without completion and missing actors can block a draft. Related verb forms and measurement nouns share a topic only for relevance checks. The underlying exact claim and citation checks remain in place. Added regression tests for active and passive voice, unrelated actions, missing actors, and linked records. The PostgreSQL chat test confirms that an unsupported role falls back to a partial excerpt.

**Verification.** Replayed the old outputs and generated 54 new drafts on the same frozen synthetic evidence. V1's raw text verifier still passed one of six negative drafts. The revised question check passed none and preserved the one supported v1 answer. All 12 supplied positive controls passed, up from 11.

**Limits.** The two failures are now development examples. These measured changes establish a verifier fix only. All model outputs matched the previous run. See [rerun results](evaluation.md#priority-4-verification-rerun--24-december-2026) for denominators and remaining review requirements.

The next review caught two more counterexamples. A deadline after “by” could look like an actor, and a different budget could share the requested noun. Role checks must bind the action, subject and object. [Regression evidence](evaluation.md#priority-4-verification-rerun--24-december-2026) distinguishes guard behavior from unchanged model output.

### A queued comparison could look gradeable

Studio originally exposed placeholder answers before execution finished. Both the browser and API now require completed execution. The [runner](../backend/app/services/eval_runner.py) claims work in a short transaction, releases the connection during inference, then rechecks source access, baseline and job ownership before saving results. A bounded lease allows retry after interruption. Stale workers cannot commit a replaced comparison.

A correct refusal also needed different scoring from an answered question. Labeled reservations now distinguish unavailable facts, clarification, refusal and answerable cases. Publication checks consider unsupported answers, leakage and generator coverage. A human decision stays separate from an automated status match.

### Smaller supervised experiments

V2 lowered validation loss but often reproduced the base answer. V3 changed the schedule and data together, so its improvement cannot identify a single cause. During preparation, the notebook builder initially missed the actual variable names and a second shuffle would have broken epoch ordering. Required replacements now fail visibly. Alternating single-source and two-source negatives kept the question uniqueness check intact.

V4 retained the pack and changed the loss weighting. The builder checks the archive digest and expected code cells before applying the change. Five offline tests cover reproducibility and tampering. [Experiment results](sft_v3_readiness.md) explain why the lower validation loss did not qualify either adapter for release.

## 24 December · Tenant lifecycle and isolation

| Failure or risk | Decision and verification |
|---|---|
| Related examples could cross splits | [Group by connected evidence](../backend/app/services/dataset_split.py), retain manual reservations and reject insufficient splits. Include frozen test rows in the local comparison. Exclude held-out metadata and behavior-only rows from the training handoff. |
| Estimates and quota checks used different populations | Estimate only exported positive rows. Serialize concurrent quota checks per tenant. Count cancelled runs within the rolling window. |
| A checkpoint could belong to the wrong experiment | Bind resume to the run, snapshot, base revision, parent identity and checkpoint hash. Check the shared parent configuration and weight hashes before use. |
| The registry pointer alone could suggest successful inference | [Verify the stored adapter](../backend/app/services/adapter_store.py), load it under the correct tenant key and expose the actual serving mode. The [MPS experiment](end_to_end_verification.md) checked switching and eviction. |
| Source deletion could leave an adapter active | Retire affected versions, invalidate stale comparisons and evict cached weights. Purge tooling protects active and rollback references. Physical disposal remains an operational task. |
| An uploaded instruction or sensitive value could enter the prompt | Normalize suspicious text, mask sensitive fields and restrict retrieval before generation. The [security record](../SECURITY.md) documents remaining gaps. |
| A correction could poison training or expose a deleted source | Recheck access and provenance. Convert accepted feedback only into a pending example. Require a separate approval. |
| Dashboard counts omitted standalone chat or counted a conversation twice | Record usage once in the shared chat path. Store scalar events under tenant policies. Keep raw text out of analytics and distinguish attempted generation from accepted model text. |

## 24 December · Export and reproducibility

Re-serializing snapshot JSON in the browser turned 54.0 into 54 and changed the notebook digest. The blob download preserved 54.0 but bypassed the shared API client. The proxy returned 403 before authentication because the client header was missing. A shared response helper now handles request headers, errors and expired sessions before the caller consumes JSON or bytes. Chrome checked a 409, a synthetic 54.0 payload and two real downloads against HTTP bodies. Restarting the production preview replaced the stale page chunk that returned HTTP 500.

The shared-parent T4 run registered as Version 3. Its four local cases completed without invoking any model. Studio now warns reviewers when candidate calls are zero. The separate [Run B diagnostic](evaluation.md#priority-14-verification) compared the base, shared parent and synthetic tenant weights.

## Documentation review · Verification before handoff

The earlier log mixed historical test totals with current release claims. We moved the latest checks into the audit and retained the experiment-specific evidence at its source. A [replay of archived answers](evaluation.md#citation-repair-replay) identified a small set of recoverable citation failures. The [repeat load test](../SCALING.md) confirmed high search latency at the larger corpus size. Neither experiment changed production behavior.

## Guard and retrieval follow-up

A cited sentence could match the topic while omitting the requested currency, gas, asset, location or event. The verifier now checks those details. Missing tags are a separate failure. Chat and Studio can optionally restore unique exact matches for two clauses, verify them again and disclose the correction. The [guard replay](evaluation.md#guard-replay) distinguishes the resulting system behavior from model quality.

Search was constructing complete passage objects before ranking. Fetching only authorized IDs and text first reduced latency on the larger fixture. The [smaller fixture slowed down](../SCALING.md#search-after-reducing-database-reads), so the next benchmark should cover mixed tenant sizes.

## Developer grading

The [developer review](evaluation.md#developer-human-review) separated factual correctness from evidence support. The largest disagreement with the earlier AI assessment concerned support. Retain both assessments separately and have a second reviewer check the original evidence without seeing either set of decisions.

## Benchmark v2 · Unseen 60-case synthetic baseline (24 December 2026)

- **Why:** Prior benchmarks (`50`-case dev regression with `0` gen calls, `18`-case comparison, `12`-case challenge) had already been inspected during rule/guard development. Before changing answer generation or verification, we froze a fresh 60-case synthetic split (`30` dev / `30` sealed holdout) across 13 new corpus docs outside Git (`~/.esg-private-eval/benchmark-v2/`, `bundle_sha256: 8c376f63...b259`, `0` overlaps vs `3,142` existing rows, `author_origin: "ai_authored_synthetic"`, `human_reviewed: false`).
- **Framework:** [benchmark_v2.py](../ml/evaluation/benchmark_v2.py) + [test_benchmark_v2.py](../ml/tests/test_benchmark_v2.py) (`5/5` passed) enforce canonical manifests, symlink/path-traversal checks, plural-normalized Jaccard leakage guards, distinct multi-doc source files, and hard `PermissionError` sealing on `holdout`.
- **Measured dev-only baselines (`holdout` untouched):**
  - Generator-only (`n=26`, `ref controls: 12/16`): **Base** `0/16` answerable (`0/10` `NOT_FOUND`), **SFT V1** `1/16` (`0/10` `NOT_FOUND`, `0/10` guard leaks), **SFT V4** **`5/16` guard-supported** (`5/5` raw `single_document`, **`1/8` raw + `3/8` repair `multi_document`**, **`3/10` unseen `NOT_FOUND`**, **`1/5` `adversarial_near_match` guard leak**).
  - Application (`n=30`, Postgres + BGE + SFT V1): **`7/30` exact status**, **`14/30` (`46.7%`) generator coverage**, **`28/28` valid links**, `0` Finance leaks (`BV2-DEV-029` returned `partial` from unrelated `staff` chunks).
- **Next:** Fix over-rejection (`12/16` ref controls) and the `1/5` unseen adversarial leak on `development` only, improve multi-doc routing & non-finance abstention, and unseal `holdout` only once after all changes freeze. No training ran; no files staged.

## Multi-document retrieval, guard calibration & clause synthesis (24 December 2026)

- **Root causes found on `development` only:** (1) `eligible()` required the union of all question numbers/frameworks in every prose passage, dropping Clause B's document on multi-clause prompts; (2) `retrieve()` ran one whole-question query without quote deduplication; (3) `_LOCATION` matched possessive org names (`in Kestrel's ...`) while missing `<Name> <SiteNoun>` subjects (`did Jaipur Mill report`), `_actor_claim()` missed `<obj> require <Role> sign-off`, and `verify_with_repair()` allowed weak 1-token overlaps to break unique clause pairing.
- **Changes:** Added `split_clauses()`, per-clause `eligible()`, `_dedupe_citations()`, and distinct-file `_select_multi_clause()` in [retrieval.py](../backend/app/services/retrieval.py); refined `_LOCATION`/`_NAMED_SITE`, hyphenated/noun `sign-off` role checks, strict unique-bijection `verify_with_repair()`, and `synthesize_clauses()` in [answer_checks.py](../backend/app/services/answer_checks.py); wired deterministic multi-clause fallback cleanly into [chat.py](../backend/app/api/chat.py) (`mode="extractive"`, separate from model generation and post-checked by `verify_quotes()`). Studio keeps unverified candidate drafts marked `not_found`.
- **Measured before → after (`holdout` sealed):** See [docs/evaluation.md](evaluation.md#c-beforeafter-multi-document--guard-improvements-development-split-only-holdout-untouched) (`reference_controls 12/16 → 15/16`, V4 `single_document 3/5 → 5/5`, V4 `numerical_unit` repair `0/3 → +1/3`, V4 `adversarial_near_match` leaks `1/5 → 0/5`, `benchmark-v2` app dev `7/30 → 13/30` via deterministic synthesis, `replay_guard` `20/20` / `0/10` leaks, existing 50-case API `0` diffs across 100 base+sft pairs, `pytest 342 passed, 34 skipped`).

## Grounded verification & false-positive audit (24 December 2026)

- **New defects found & fixed:** (1) `_MONEY` checked presence of *any* currency without matching the requested currency (`EUR` vs `USD`); (2) `_missing_detail()` did not check explicit `in/per <unit>` (`MWh` vs `kWh`, `tonnes` vs `kg`); (3) explicit 4-digit reporting years in a question (`2024` vs `2026`) were unchecked; (4) causal (`why`/`what caused`) and exclusion/prohibition questions lacked marker checks; (5) `_NEG_COND_RE` in [evidence.py](../backend/app/services/evidence.py) missed `estimated`/`unverified`/`provisional`/`pending`/`until`/`before`/`after`/`because`/`due to`; (6) `activity_row()` in [calculations.py](../backend/app/services/calculations.py) treated empty CSV strings `""` as malformed input (`needs_clarification`) instead of missing data (`not_found`). Added `assess_claim_support()` to separate citation syntax compliance from verbatim and question-level support.
- **Verification (`holdout` sealed):** Paired controls in [test_verification_controls.py](../backend/tests/test_verification_controls.py) passed. Results: **`0/10`** unsupported negative acceptance, **`15/16`** `ref_controls` (`1/16` conservative FN), V4 **`7/7`** raw supported accepted (`+4/16` repairable, `3/10` `NOT_FOUND`), `replay_guard` **`20/20` / `0/10`**, `app` dev **`13/30`** (`14/30` gen coverage, `29/29` links), existing `50`-case API **`0` diffs**, `pytest` **`356 passed, 34 skipped`**, Postgres suite **`135 passed`**, Ruff **`179` files**. See [docs/evaluation.md](evaluation.md#d-grounded-verification--false-positive-audit-24-december-2026-development-only).

## Production readiness hardening & repeated benchmarks (24 December 2026)

- **Diagnosis:** 3-run median baseline proved the prior `50`-row `17.2 → 22.9 ms` jump was single-run noise (`11.9 / 15.4 ms`). Micro-profiling `1,500` rows showed BM25 full-vocabulary `Index` construction took `3.57 ms` vs `2.59 ms` SQL fetch. Testing `3,000` rows also exposed a real `activity(turns)` RLS planning cost (`375.09 ms` with `0` rows in `chat_turns` under `current_sources`).
- **Changes (no new deps, no caches):** Added exact single-query `search_sources()` in [ml/inference/retrieval.py](../ml/inference/retrieval.py) and wired into [retrieval.py](../backend/app/services/retrieval.py); added validated DB pool/timeout bounds & non-whitespace `jwt_secret` check in [config.py](../backend/app/core/config.py); added privacy-safe structured logs, HTTP `504` on DB timeouts, `nosniff`/`no-referrer` headers, and least-privilege `/health/ready` in [main.py](../backend/app/main.py); added `max_attempts_exceeded` + structured content-free logs in [ingest.py](../backend/app/workers/ingest.py); extended [benchmark.py](../load_testing/benchmark.py) with `--runs`, `--small`/`--large`, peak RSS, and explicit `in_process_no_inference` labeling.
- **Bug caught by Postgres tests:** Initial `/health/ready` queried `alembic_version`, failing under least-privilege `esg_api` (`InsufficientPrivilege`). Switched to checking authorized runtime tables (`passages`, `source_files`, `chat_usage_events`).
- **Measured after (3-run median, `0` failures, peak RSS `201.0 MiB`):** `1,500`-row search `c=4` improved **`93.60 → 130.36 QPS`** (`p50 37.7 → 26.5 ms`, `p95 66.6 → 53.9 ms`); `50`-row search `c=4` **`317.87 → 329.10 QPS`** (`p95 15.4 → 14.3 ms`); `3,000`-row search `c=4` **`69.28 QPS`** (`47.9 / 79.3 ms`). Full checks: `pytest 366 passed, 34 skipped`, Postgres `46 passed, 2 skipped`, Ruff `180` files, frontend `tsc` + Next.js build green. See [SCALING.md](../SCALING.md).

## Final verification & one-shot holdout (24 December 2026)

- **Pre-holdout fixes:** Replaced no-op `or True` assertion in [test_production_readiness.py](../backend/tests/test_production_readiness.py) with real `create_engine` kwargs checks; masked unmatched request paths as `<unmatched>` in [main.py](../backend/app/main.py) structured HTTP logs; added explicit `serving_modes` and `citation_repairs` counts to [benchmark_v2.py](../ml/evaluation/benchmark_v2.py).
- **One-shot holdout (no tuning afterward):** Executed `gen-holdout-20261224-113737` and `app-holdout-20261224-113944` once; see [evaluation.md](evaluation.md#e-one-shot-sealed-holdout-evaluation-24-december-2026--no-post-holdout-tuning). Updated [assignment_compliance_matrix.md](assignment_compliance_matrix.md) and [final_project_report.md](final_project_report.md).
- **Final checks:** Ruff `180` files, `pytest 366 passed, 34 skipped`, Postgres suite `155 passed, 2 skipped`, `replay_guard 20/20 / 0/10`, existing `50`-case API `0` diffs (`application-20261224T114048182208Z`), frontend `tsc` + Next.js build (`789ms`), `6/6` static notebooks OK, `49` OpenAPI paths, `202` tracked files / `0` private artifacts or secrets, `33` markdown files / `0` broken links. Developer grades (`104` responses) preserved; independent grading deferred (`Pending`); revised NB04 cross-session recovery still unverified.

## Code review after benchmark v2

Retrieval admitted evidence matching either clause, then ranked that union without reapplying each clause's year and framework constraints. Ranking now checks each clause separately. Regression tests cover a wrong-year distractor, adjacent questions, semicolon-separated requests and the distinction between temporal sequence and causation.

Benchmark verification now checks the full file inventory, split membership, counts and corpus paths. All six archived run summaries matched their output digests and the verified bundle. JWT validation now counts non-whitespace characters even inside the secret. These changes used separate synthetic fixtures. The [original holdout results](evaluation.md#e-one-shot-sealed-holdout-evaluation-24-december-2026--no-post-holdout-tuning) remain historical.

The PostgreSQL-only suite exposed an accidental dependency on local weights. The tenant serving test replaced the adapter manager while the shared generator retained its original manager. Both now use the same synthetic backend. The [test record](final_submission_audit.md) separates this check from real inference.

## Development failure taxonomy & generalizable fixes (24 December 2026)

- **Scope:** Investigated only `benchmark-v2` `development` (`app-development-20261224-112928`, `13/30`). The previously evaluated `holdout` was not inspected or rerun.
- **Root causes fixed:** Possessive `'s` token in `terms()`/`search_sources()`; multi-clause prompts hijacked by `numeric_intent()` and `\bkg\b` rejecting `"kg CO2e per kWh"`; prose-only specified factor queries routed to `needs_clarification` when zero CSV rows existed (`_prose_factor_fallback_eligible()` + typed `prose_grid_factor()`); bare Title-Case document headings returned by dense search (`is_bare_heading()`, excluding noun `"Log"` from predicate verbs); `_requested_fact_missing()` money check missing `"what <adj> price does"` and single-clause all-constraint-failed excerpts emitting `partial` instead of `not_found`; `relations.py:classification()` passive form and `_ACTOR`/`_ACTIONS` missing `firm`/`build`; activity follow-up switching between `water`/`waste`.
- **Contract caught by PostgreSQL suite:** An intermediate single-clause fallback auto-promotion reached `25/30` on dev (`120708`) but broke two existing [test_postgres.py](../backend/tests/test_postgres.py) invariants (rejected model drafts and generic policy excerpts must stay `partial`). Reverted `chat.py` to keep single-clause fallbacks `partial` and rely only on typed extractors and fail-closed guards.
- **Security trade-off kept intact:** `kestrel_vendor_safety_bulletin_2026.txt` stays quarantined (`cleaned_len=0`) by `clean_text()` because it embeds an injection line in an unheaded section.
- **Measured result:** See [docs/evaluation.md](evaluation.md#f-development-failure-taxonomy--generalizable-fixes-24-december-2026--holdout-not-rerun) (`13/30 → 23/30` dev app, `25/25` valid links, `12/30` gen coverage, `model: 0`, `0` Finance leaks; 50-case API `application-20261224T121127401177Z` `0` strict diffs across 100 responses, `59/59` links; `pytest 389 passed, 34 skipped`; Postgres `162 passed, 2 skipped`; Ruff `181` files clean).

## Zero-training prompt ablation & entity-modifier guard (24 December 2026)

- **Why:** Inspecting `SFT V4` raw dev drafts showed verbatim-correct multi-doc answers failing solely from missing or bundled `[S1] [S2]` tags, and natural-English abstentions failing exact `NOT_FOUND`. Tested 6 conservative prompt/order variants in [prompt_ablation.py](../ml/evaluation/prompt_ablation.py) with **unchanged weights** and **zero holdout access**.
- **Rejected:** `system_inline_cite` (modifying `SYSTEM` pushed LoRA out-of-distribution: `single_doc 5/5 → 0/5`), `user_clause_cue` (`Part 1:/Part 2:` broke `multi_doc 8/8 → 1/8`), and `user_cite_only` (`0/10` `NOT_FOUND`, `4/10` raw neg accept).
- **Accepted (`messages()` in [local.py](../ml/inference/local.py)):** Kept `SYSTEM` identical and appended one trailing user `FORMAT_LINE` (`"Format: Quote each supporting sentence verbatim followed immediately by [S1] or [S2]. If unsupported, reply exactly: NOT_FOUND"`). Preserved `format_cue=False` for training-format compatibility. Across 112 model responses to 56 development questions (`V1`/`V4` × `bv2_dev`/`archived_dev`), raw positive rose **`21/72 → 36/72`**, raw `multi_doc` **`1/36 → 16/36`**, exact `NOT_FOUND` **`3/40 → 32/40`**, and raw neg accept dropped **`8/40 → 3/40`**.
- **Verifier bug caught & fixed:** On `archived_dev` `P12`, `user_format_cue` stopped `SFT V4` from blending two sources and exposed that `_LOCATION` missed `"the <ProperNoun> <noun>"` modifiers. Added `_ENTITY_MODIFIER` in [answer_checks.py](../backend/app/services/answer_checks.py) (`0/40` guard leaks across all 4 ablation runs, 15/16 positive controls passed on benchmark v2 development, `replay_guard 20/20` / `0/10`).
- **Evidence-order limitation:** Swapping `[S1]`/`[S2]` dropped `SFT V4` `user_format_cue` from `13/16 → 5/16` (`multi_doc 8/8 → 2/8`), proving `[S1]`-first ordering sensitivity. Live `_select_multi_clause()` already aligns Clause 1 → `[S1]` and Clause 2 → `[S2]`.
- **Chat vs Studio differences:** Documented in [evaluation.md](evaluation.md#g-zero-training-prompt-ablation--entity-modifier-guard-24-december-2026--holdout-not-accessed) — Chat skips undated prose containing years and returns `partial` on rejected drafts; Studio evaluates undated prose and marks rejected drafts `not_found`. Live `benchmark-v2 gen-baseline` improved all 3 arms (`Base 0/16→1/16`, `V1 1/16→3/16`, `V4 7/16→13/16`, `multi_doc 1/8→8/8`, `NOT_FOUND 10/10` Base/V4 and `9/10` V1, `0/30` guard leaks, faster medians). Live 50-case API had `0` strict diffs (`application-20261224T122907219638Z`).

## Review of prompt and routing changes

The serving cue also changed the prompt used to reconstruct SFT V2 and V3 examples. Both builders now explicitly request the original format. A regression test compares the deployed cue against the evaluated variant without running training.

Factor lookups now check company qualifiers, the mass unit, gas and denominator. Ambiguous records cannot supply a single value. Classification no longer discards trailing context. The heading filter retains measured quantities and the offline single-sentence helper renumbers a lone selected citation. See the [post-review results](evaluation.md#post-review-replay-and-application-checks).

## Evidence ordering and citation numbering

Reversing retrieved sources degraded V4 support. For two records the service now scores clause alignment with topic words and Scope numbers. A tie keeps retrieval order. The model sees synthetic record numbers in prompt order. The application maps citations back to the caller before checking years and numbers. Real document locations remain unchanged.

Review caught two discrepancies. Citation repair was comparing prompt tags with the original order, and the experiment renumbered synthetic records while serving retained stale positions. The experiment, generator benchmark and serving path now use one prompt builder. The [ordering comparison](evaluation.md#h-canonical-evidence-ordering--order-invariance-controls-24-december-2026--holdout-not-accessed) separates reversed-input recovery from normal-order performance.

## Shared-parent checkpoint recovery

Run B finished before the first ten-update checkpoint. A separate synthetic run used a planned pause and a second notebook to restore the shared-parent adapter and optimizer. Local verification compared the checkpoint digest and the entire loss prefix before accepting the [final candidate](../TRAINING.md#shared-parent-recovery).

## Pune region in the live demo

The assignment calculation asked for clarification in the UI while the isolated benchmark returned a number. The workbook supplied the facility city but omitted a region. The benchmark injected an IN default for its test tenant. The live calculator had no such default. The developer reproduced the difference through Copilot. A read-only calculator check with an explicit country then returned 441.59 tCO2e.

After checking the demo facilities, a local Contoso-only setting supplied IN. The original question then returned three sources and the recorded region origin was `tenant_default`. No global country fallback was added. The [reproduction guide](grounded_chat.md#reproduce-the-assignment-calculation) uses an explicit country for fresh installs.
