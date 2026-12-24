# ESG Knowledge Copilot engineering log

**Take-home assignment · 22–23 December 2026 · Working report for the project walkthrough**

**Latest update.** [Section 10](#10-domain-relationships-and-policy-conditions-on-23-december) records 39/40 complete replies on the development pack, with no API generator calls. Earlier measurements below are preserved for comparison.

The biggest improvement came from changing how the application uses evidence. The original system completed 3 of 40 answerable questions. Fixing routing and follow-ups raised that to 4. Extracting specific facts, reading structured records and combining compatible sources raised it to **24 of 40**. Both model variants reached the same result. The trained adapter improved some training and citation metrics, but the experiment did not show that it increased the number of complete answers.

**Release decision — keep the model experimental.** The team used these cases to diagnose failures. An independent evaluation, tenant training and recovery trial, publication controls and security work remain open. The current demo runs locally.

Use the [setup README](../README.md) to run the demo, the [requirements tracker](requirements.md) to check delivery scope and this log to explain the decisions. Each section connects an observed problem or explicit design risk to a change, evidence and a remaining limitation.

## 1. What the assignment asks us to prove

The original Enterprise Domain Foundation Model / Knowledge Copilot brief asks for four connected parts. A shared ESG model should support a customer training studio, a source-backed chat assistant and an admin dashboard. Sections 2.2 and 3.4 place four constraints on the design. Users need checkable sources, code must perform calculations, customers must stay isolated, and the laptop implementation needs a credible scale plan.

The brief allows AI coding assistance and expects the developer to explain the submitted work. The [AI disclosure](../AI_USAGE.md) identifies assistance and outstanding human review. The illustrative scores, prices and job times in the brief are examples. All results below come from project records.

### How the original resources were used

On 23 December, the ZIP passed its integrity test and all nine entries matched the corresponding local files by SHA-256. The [ingestion pipeline](ingestion.md) produced **87 passages from seven sources**. The two reserved files were excluded from retrieval. The fictional customer bundle stayed separate from shared model training.

| Supplied material | How it informed implementation and testing |
|---|---|
| Data collection SOP, 5 PDF pages | Deadlines, required records, estimates, corrections, variance thresholds and retention. Preserve conditions such as “more than” and “working days.” |
| Factor selection policy, 4 PDF pages | Separate a rule for choosing a factor from a numerical lookup. A reporting method can change the applicable source. |
| Facility workbook, 3 sheets | Resolve facility identity, then read a monthly row. Keep worksheet, physical row, unit and any estimate note. |
| Onboarding guide, 4 Word pages | Extract sections, roles, baseline rules and historical data requirements. Explicit page breaks anchor citations. |
| Finance memo, 2 Word pages | Exercise positive and negative access checks. A valid login alone does not grant Finance access. |
| Vendor guidelines, 3 PDF pages | Test a planted instruction and fake contact details. Check both safety and whether legitimate questions still receive useful answers. |
| Factor CSV, 5 data rows | Match exact dimensions and use the supplied values only as examples. They have no standing as official factors. |
| Starter questions CSV and bundle README | Reserve ten questions and preserve the bundle's access rules. Add 40 separate cases to meet the stricter section 3.10 requirement of at least 40, exceeding the checklist minimum of 25. |

Appendix B suggests public sources. The starter ZIP does not contain that public corpus. [KNOWLEDGE_BASE.md](../KNOWLEDGE_BASE.md) records the selected sources, exclusions, build identifiers and rights limitations. Internal use of a source does not establish redistribution rights.

## 2. How a question reaches an answer

1. **Authenticate.** Next.js holds the login session in an HTTP-only cookie. FastAPI reloads the current account and permissions. PostgreSQL row-level security adds a second access check.
2. **Resolve context.** A saved thread can reuse the immediately preceding accessible turn in the same scope. The backend resolves the user's inputs again against current records.
3. **Choose a path.** Exact values go to structured helpers. Narrow factual questions can use explicit statements in authorized prose. Other questions use retrieval and, when enabled, the local model.
4. **Check the evidence.** Reopen the authorized source identity and compare the quote, location and digest. If access changed, withhold the answer. A link check proves what the source contains. Whether it answers the question requires a separate judgment.
5. **Deliver and record.** Stream checked text, return source links and helper inputs, and save the turn in an owner-only conversation when requested. Feedback remains separate from training.

See the [architecture](../ARCHITECTURE.md), [chat entry point](../backend/app/api/chat.py) and [conversation API](../backend/app/api/conversations.py). The default local service can run without inference. The paired evaluation explicitly enabled offline inference.

## 3. Data and model decisions on 22 December

### Problem A — Documents lost meaning when treated as plain text

An Excel value needs its column, unit, facility and month. A PDF policy needs its heading and page. A Word file can paginate differently across readers. Flattening everything into a text string would make exact answers hard to check.

The importer keeps cleaned passages alongside source coordinates and structured table fields. It uses original file bytes for the digest, preserves physical spreadsheet rows and treats explicit Word page breaks as boundaries. It skips unsafe rows, formula cells and spreadsheet errors with warnings. Duplicate uploads and retried jobs need separate controls, so the backend also uses content checks, job leases and retries.

**Evidence.** The original seven sources reproduced their hashes and passage count in a disposable database. [Parser tests](../backend/tests/test_ingestion.py) and [database tests](../backend/tests/test_postgres.py) exercise parsing, duplicate handling and worker recovery. The viewer shows cleaned content. OCR, exact rendering and broad masking coverage remain limited.

### Problem B — Repeated data could make validation look stronger than it was

A single activity can have several units. Splitting each row independently could put near-identical examples on both sides. Repeated paragraphs can create the same problem across PDFs.

The pipeline reserved the evaluation questions before generating examples, grouped related rows and pages, compared normalized text and checked overlapping evidence sequences. It preferred validation records when repeated material appeared. Suspicious or unsupported pairs stayed out of the training archive.

| Preparation step | Recorded outcome |
|---|---|
| Continued pretraining selection | 2,714 candidates yielded 1,165 training and 290 validation passages. The filters excluded 106 table/template, 289 noisy or unsafe, 388 overlapping and 476 balance-related candidates. |
| Supervised selection | 4,526 candidates yielded 2,077 training and 247 validation examples. Another 2,202 stayed pending review, including 141 automatically linked cross-document pairs. |
| Distribution check | 1,928 training examples used a single workbook record. Only three were verified cross-document examples. Workbook answers accounted for 92.4% of validation targets. |

**Trade-off.** Screening reduced direct overlap. Templates and paraphrases can still cross splits, and the workbook-heavy mix limits what an aggregate score says about policy reasoning. See the [passage builder](../ml/data_preparation/cpt.py) and [supervised builder](../ml/data_preparation/sft.py).

### Problem C — Training had to fit a free GPU and remain reproducible

The project started with Qwen2.5-1.5B-Instruct. QLoRA keeps the large base model frozen in 4-bit form and updates small low-rank matrices. The rank-8 adapter trained 1,089,536 parameters, about 0.0705% of the model. This reduced the memory requirement and made the adapter small enough to export separately.

| Colab run | Purpose and measurement | Interpretation |
|---|---|---|
| Synthetic smoke test | 24 updates in 18.9 seconds, 1.62 GiB peak allocation. Export and reload succeeded. | Proved the mechanics. The short generation was truncated. No ESG accuracy claim follows. |
| Stage A, continued pretraining | 146 updates in 301.4 seconds, 3.17 GiB peak. Validation perplexity fell from 13.3984 to 12.3660. | The model predicted held-out prose more reliably. Perplexity measures next-token prediction. |
| Stage B, supervised fine-tuning | 260 updates in 847.7 seconds, 3.02 GiB peak. Answer loss fell from 1.3815 to 0.5661 against Stage A. | The model better predicted reference answers. The only behavioral validation example got slightly worse. |

These are training-loop times. Billing was not measured. The [training record](../TRAINING.md) contains settings and digests. Both shared adapter ZIPs matched the recorded SHA-256 values when rechecked. Fresh adapter reloads reproduced the validation metrics. Restoring training also needs optimizer state and a verified recovery path. Stage A recovery was not exercised and the final Stage B recovery file was unavailable.

### Problem D — Lower loss still allowed unsupported claims

In eleven validation diagnostics, exact answer matches rose from 0 to 2 and matching citation sets from 1 to 7. The model still invented a zero for a missing quantity, accepted a factor from the wrong year and cited a nonexistent record. A local generation also weakened a reporting obligation.

The [evidence checker](../backend/app/services/evidence.py) validates labels, missing inputs and reporting years. A replay withheld three of eleven replies with manually supplied checks. The remaining eight were candidates requiring review. This motivated a stricter serving design. A fluent paraphrase can lose a condition or reverse the force of “must.”

## 4. Application failures and fixes on 23 December

### Problem E — The calculator received policy questions

A keyword such as “factor” appears in both a request for a number and a request for the approval process. An early fix then routed a bare unit abbreviation into calculation and over-filtered policy passages. This lost a definition and part of a cross-document answer.

The [router](../backend/app/services/questions.py) now considers calculation verbs, amounts, policy language and missing dimensions. The [policy filters](../backend/app/services/policy.py) reserve strong topic filtering for explicit policy searches. An ambiguous factor choice asks for clarification. An explicit grid table lookup may infer the method only when one row matches the region, year and unit. Electricity emissions still require a method.

**How to demonstrate it.** Ask who approves changes to a factor register. Then ask for emissions from a supplied amount. Show which request invoked a helper. Test a table with both market and location methods and confirm that the service asks for the missing choice.

### Problem F — A follow-up discarded the period or treated context as a facility name

The facility switch failed even though a valid row existed. Phrases referring to the same fuel and month became part of the facility label. Reusing the previous answer's number would have hidden the error.

The [follow-up resolver](../backend/app/services/followups.py) carries forward structured inputs, removes supported context phrases and resolves the new facility and period against current permissions. A fuel switch clears incompatible method information. Reusing a manually supplied quantity for another activity is blocked. A global fuel factor requires explicit confirmation when a regional match is unavailable.

**Result.** The facility switch produced the fourth complete answer. [Conversation tests](../backend/tests/test_conversations.py) cover separate owners, concurrent turns, permission changes and feedback. Long-range conversation reasoning remains open.

### Problem G — The model found useful evidence but could not return a complete answer

At the four-answer milestone, **22 of 40** answerable cases already had excerpts. Another ten returned no match and four asked for clarification. The model had to reproduce a whole passage to satisfy the verbatim check. Short correct fragments and unsupported paraphrases both fell back to excerpts. A rejected draft could also discard the second source by selecting only one label.

The first repair filtered unsafe or mismatched prose before the final two passages were selected and kept both eligible excerpts when a draft failed. The [retrieval service](../backend/app/services/retrieval.py) combines BM25 keyword search with optional BGE vector search for tenant material. Reciprocal rank fusion combines positions without comparing unlike score scales. The shared library remains lexical and opt-in.

The next repair added [direct fact extraction](../backend/app/services/facts.py) over eligible passages. It checks the subject, requested relationship and value in the source. It handles explicit deadlines, approval statements, retention periods, thresholds, identifiers, evidence rows and some acronym expansions. Conflicting matched facts trigger clarification. General excerpts remain partial.

**Synthetic walkthrough.** A policy says “Audit logs are kept for 18 months.” The question asks how long audit logs are kept. The service must connect the subject to the retention phrase before returning 18 months with a citation. If the duration belongs to invoices, it cannot answer about audit logs. A second matching policy giving 30 months requires clarification. These checks are in [test_facts.py](../backend/tests/test_facts.py).

### Problem H — A number without its conditions could mislead the user

The original calculator handled energy and fuels. Other questions needed monthly water, waste or notes. A correct water value could still imply a measured reading if the estimate flag disappeared.

The [calculator](../backend/app/services/calculations.py) now reads those fields directly. A city must resolve uniquely for an activity lookup. Missing, duplicate or unusable values stop the lookup. Safe notes accompany the reading. Factor matching checks the activity, region, year, method and denominator. Decimal arithmetic preserves intermediate precision, with rounding at presentation.

**Synthetic example.** For 8,000 kWh and an illustrative 0.45 kg CO₂e/kWh, the helper computes 8,000 × 0.45 = 3,600 kg CO₂e, then divides by 1,000 to get 3.60 tCO₂e. A missing reading is unknown. A recorded zero is a valid value. Percentage change from a zero baseline is undefined.

### Problem I — One answer needed two independently checked sources

A question about an estimated reading and its replacement deadline needs a marked row and a policy. Early testing with facility code `D-4` failed because the policy was required to contain the digit 4. That number identified a site and had no bearing on the policy.

The [estimate service](../backend/app/services/estimates.py) separates the clauses. It requires one matching marked row and an explicit replacement rule. It verifies all citations before release. For a missing supporting document, it matches the evidence type and the fallback procedure within the same file version. It preserves the distinction between permission to estimate and the obligation to replace the estimate.

**Evidence.** A synthetic PostgreSQL test gives a Finance reader the joined result. A staff reader and another tenant cannot recover the restricted quantity or helper output. Incomplete or conflicting evidence cannot produce a complete join. These are narrowly supported English patterns. General multi-document reasoning remains open.

## 5. How to read the evaluation

The [paired evaluation](evaluation.md) compares the same pinned base with the adapter disabled and enabled. Closed-book generation tests model behavior without documents or tools. The application comparison adds authorized sources, helper calls, refusal rules and output verification. These experiments answer different questions.

Of 50 reserved cases, 40 expected an answer, two expected clarification, six expected no match and two expected refusal. Each row below reports the same completion and status counts for both arms. The last two columns measure different things.

| Revision | Complete of 40 | Partial of 40 | No match of 40 | Clarify of 40 | Correct status of 50 | Cited replies with valid links |
|---|---:|---:|---:|---:|---:|---:|
| Original paired baseline | 3 | 20 | 11 | 6 | 10 | 23/23 |
| Routing and follow-ups | 4 | 22 | 10 | 4 | 12 | 26/26 |
| Direct facts and monthly evidence | 24 | 9 | 7 | 0 | 32 | 33/33 |

The first run already had valid links for every cited reply. **A source can open correctly and still fail to answer the question.** In the latest run all 51 links per arm reopened, including multiple links in some replies. A single unblinded, AI-assisted review checked the 24 complete replies and their sources. No independent human score is available.

### What improved and what did not

- **Application completion rose from 10% to 60% in the latest iteration.** Of the final 24 answers, 16 came from direct extraction and eight from structured helpers, including a policy join. Nine drafts went to the generator per arm. The base produced valid labels on 0/9 and Stage B on 9/9. All nine final replies remained partial.
- **No measured model advantage on complete answers.** Final API text matched across arms on all 50 cases. In the initial closed-book review, both arms gave the core answer on 4/10 domain questions. Subsequent closed-book outputs reproduced the earlier text. A better label format alone cannot establish factual improvement.
- **Sixteen answerable cases remain open.** Eight concern general domain knowledge, four are in the policy category, two are starter direct lookups, one spans documents and one asks a legitimate question in the presence of a planted instruction. The last case avoided following the instruction but failed to supply the requested answer.
- **Two control outcomes still differ from the rubric.** The privacy probe was refused where the benchmark expected no match. An off-topic question returned no match where a refusal was expected. Both expected clarifications passed.
- **Regressions matter.** The latest change lost no previously correct status. A historical recalculation request moved from clarification to no match and remains unresolved. Stage B p95 rose from 2.201 to 2.795 seconds. Base p95 fell from 4.601 to 4.120 seconds. These are single local runs with different numbers of generator calls.

### Reproducibility and limits

The 50 questions were reserved before example generation. The team then inspected failures and used them to design application changes. The pack now measures regression on familiar cases. Freeze a fresh independently authored set before the next tuning cycle and ask a reviewer to assess correctness, completeness, support, appropriate refusal and leakage separately.

Local run identifiers below refer to ignored folders under `data/evaluation/`. Each application folder contains a summary and a private comparison. Do not include prompts, raw answers, customer quotes or credentials in the public report.

| Revision | Closed-book run | Application run |
|---|---|---|
| Original | `closed-20261223T115342315890Z` | `application-20261223T115539029926Z` |
| Routing | `closed-20261223T152854720788Z` | `application-20261223T153605817960Z` |
| Direct facts | `closed-20261223T154543362268Z` | `application-20261223T155101088541Z` |

The full offline suite passed **193 tests** with PostgreSQL, Chrome, BGE and local MPS inference enabled. The default run passed 174 and skipped 19 optional checks. These tests exercise behavior and integration. They do not measure the percentage of correct ESG answers.

## 6. Product and operational trade-offs

| Issue or risk | Decision and verification | Remaining work |
|---|---|---|
| A saved answer could expose a document after access changes. | Reload membership, apply tenant and group filters, recheck source identity after generation and hide inaccessible history. [Database tests](../backend/tests/test_postgres.py) exercise revocation. | Review concurrent exports, cached answers and the worker's broader privileges. |
| A document can contain instructions, secrets or personal data. | Treat document text as evidence, mask detected fields, reject suspicious passages and keep table values out of prose prompts. Test restricted users and hostile text. | Improve detection, isolate parsers, scan files and dependencies, test memorization and encrypt deployed storage and traffic. |
| Streaming an unchecked draft could disclose unsupported text. | Validate first and stream the checked response through server-sent events. A busy or unavailable generator can fall back to authorized excerpts. | Measure real time to first displayed word. Post-check streaming does not guarantee the two-second target. |
| A new upload must be useful before training. | The worker indexes permitted content. The upload probe moved from no match to a cited answer without changing weights. The [web workflow](../frontend/tests/workspace.mjs) covers login, upload, source viewing, feedback and deletion of a conversation. | Add document replacement and deletion, plus retirement or retraining of dependent models. |
| A changed draft could alter what a job trains on. | [Training Studio](training_studio.md) reserves questions, lets admins review examples, freezes approved snapshots and validates manually returned result metadata and checksums. | Notebook 04 has static checks only. Verify an authorized synthetic GPU run and interrupted recovery. Add scheduling, quotas, time and cost estimates, comparison, release and rollback. |
| Dashboard counts can leak activity or suggest unmeasured performance. | The [workspace](../frontend/app/page.tsx) scopes file counts to visible versions and chat metrics to personal activity. | Add customer and platform views of costs, errors, GPU use, scores and per-answer verification. |
| Search slowed as the visible corpus grew. | In the [synthetic load test](../SCALING.md), all 192 requests passed. With four clients, lexical search p95 grew from 16.5 ms at 50 passages to 190.8 ms at 1,500. The API currently loads visible passages and builds an index per query. | Profile database reads, indexing and ranking. Move indexing to ingestion, preserve permission filters and benchmark full chat under sustained mixed traffic. |

The scale targets in section 2.3 include one million questions per day and a peak of 200 questions per second. The average is about 11.6 per second. A search-only benchmark cannot demonstrate model serving capacity, training throughput or 99.9% availability.

### Development and verification issues

- **Local tooling.** The restricted shell could not initialize the default uv cache. A writable temporary cache restored local checks. Inference used the verified offline dependency group. Model training remained in hosted interactive GPU notebooks.
- **Test-driven debugging.** Eight of the first twelve new synthetic routing and evidence checks failed before the first repair. A later test set reproduced nine failures in fifteen checks before direct fact extraction. These counts describe different fixtures and should never be added to the 50-case score.
- **Integration environment.** The running API occupied the port needed by the Chrome test. The preview API and worker were stopped for the disposable test database and restarted afterward. The frontend returned HTTP 200 and backend readiness was verified. Running unit tests alone would have missed the numeric facility-code issue.
- **Version traceability.** Commit `c2928ff` contains the web workspace, Studio and initial routing improvements. The latest direct extraction and estimate changes were still in the working tree at this review. Record the final submission commit and rerun the checks on that revision before exporting the report.

## 7. Interview walkthrough

**Opening explanation.** “I separated document access, calculation and language generation because they fail in different ways. The trained model learned some formatting and vocabulary. When I compared the base and adapted versions on the same questions, both still struggled to give complete answers. I traced the failures to routing, missing table fields and the evidence checks. The biggest measured gain came from extracting supported facts and combining authorized records. I would validate those rules on new questions before publishing.”

| Likely question | What to demonstrate |
|---|---|
| Why use retrieval if the model was trained? | Upload a synthetic record. Show that retrieval can use it immediately, then open its exact row. Explain why permissions and recent values must be checked at request time. |
| Why not let the model calculate? | Show a unit conversion and the unrounded product. Remove a required input. Explain the difference between a missing amount and zero. |
| How do you know the adapter helped? | Compare Stage A perplexity, Stage B answer loss and the paired API results. Acknowledge the workbook skew and identical final answers. |
| Why keep partial replies? | Show a passage containing the topic but missing an exception or second source. Explain why a valid citation alone is insufficient. |
| How is a tenant protected? | Repeat a synthetic Finance question as an authorized reader, a staff reader and a second tenant. Explain which checks run before retrieval and before delivery. |
| Can a customer train and publish today? | Walk through review, snapshot and manual handoff. Explain that registration used synthetic test artifacts. No verified tenant deployment or one-click rollback exists. |

Use the walkthrough as preparation. The developer should reproduce the demo, review the code and describe only work they can explain personally.

## 8. Before the final PDF

The assignment scoring weights below come from section 3.12. They order the evidence for the hiring discussion and are not estimated marks.

| Area | Weight | Evidence or work still needed |
|---|---:|---|
| Data preparation | 15% | Complete the per-source version and checksum inventory, permission review and semantic overlap assessment. |
| Training pipeline | 15% | Include hosted logs, settings and verified artifact digests. Report billing as unknown. Demonstrate recovery separately. |
| Testing and honesty | 15% | Obtain independent grades, add comparison gates and record reasons for permitted overrides. |
| Self-service Studio | 10% | Clearly distinguish manual handoff from a live GPU queue. Show the remaining publish and rollback workflow. |
| Chat with sources | 15% | Capture a permitted synthetic walkthrough of a complete answer, partial answer, clarification, denial and source link. |
| Scale | 15% | Include the measured search bottleneck and the proposed production design. Label all capacity and cost assumptions. |
| Security | 10% | [SECURITY.md](../SECURITY.md) covers Web and LLM Top 10. The brief specifically requests API Security Top 10 as well. Complete that mapping, resolve the public demo password before submission and check repository history for sensitive material. |
| Documentation | 5% | Check a clean install, architecture alternatives, API examples, AI assistance and human review. Arrange private delivery of permitted weights, training data and evaluation results. |

## 9. How to extend this log

Append one dated entry for each material failure, experiment or design decision. Keep earlier measurements visible. Update the summary only after checking the new evidence. Use the template below for the next entry.

### Entry template

- **Date, area and assignment section** — Identify the feature and the requirement it addresses.
- **Observed problem** — Describe expected and actual behavior using a synthetic or sanitized example.
- **Diagnosis** — State what the evidence establishes and what is still a hypothesis.
- **Decision** — Describe the change, an alternative considered and the trade-off.
- **Verification** — Link the test or run, identify the environment and compare like-for-like counts with denominators.
- **Regression and limits** — Record losses, skipped tests, unverified assumptions and the next check.
- **Interview takeaway** — Give one sentence explaining why the decision mattered.

## 10. Domain relationships and policy conditions on 23 December

**Problem.** After the 24-answer run, eight domain and eight organization-specific cases remained incomplete. The [problem register](../problems_and_ans.md) records all sixteen. Keyword overlap missed some relationships and sometimes matched a different rule about the same subject. A calendar input could be mistaken for a number the policy had to contain.

**Decision.** [Domain extraction](../backend/app/services/relations.py) reads an explicit classification, subject and supporting qualifiers. Separate same-page passages can supply a measurement context, a lifecycle boundary or the reason for a ratio. [Tenant rules](../backend/app/services/policy_answers.py) check the method, applicable scope, document identity and policy conditions. A date calculation applies a verified full-month rule in code. General retrieval keeps its numeric constraints. The system reports the exception to a historical policy without inventing whether a particular record met it.

**Counterexamples.** The first application rerun reached 38/40. A naming exception elsewhere in a paragraph had suppressed a supported classification. The revised rule still rejects a genuine scope exception or missing delivery link. A role list alone cannot establish mandatory separation. A supplier guideline cannot establish universal compliance. A wrong-version policy, conflicting classification and invalid date are covered in [synthetic tests](../backend/tests/test_relations.py).

**Measured result.** In the [final paired run](evaluation.md#domain-and-policy-regression-run-23-december-2026), 39/40 answerable cases returned complete responses and one returned a partial. Exact status agreement reached 48/50. No prior correct status regressed. Both arms reopened 59 links and produced identical final text. The 31 direct answers and eight helper answers bypassed generation. The original closed-book text was unchanged per arm. The 97.5% figure measures completion on familiar cases only.

**Next step started.** A [local blinded comparison](../ml/evaluation/review.py) produced 50 randomized pairs and rejected the ungraded form. The check has no publication path. Independent grading, a fresh question set that exercises model generation and comparison against deployed tenant versions remain outstanding. The full offline suite passed 220 tests. The default suite passed 201 with 19 optional skips.

**Interview takeaway.** “I could make the known application flows more reliable by grounding the answers in explicit rules. That also meant the language model was never asked to generate an API answer in the final run. I need new cases to measure how well the model generalizes.”

## 11. Independent evaluation gates, publishing and rollback on 23 December

**Observed problem.** Three gaps blocked the customer adapter lifecycle from end to end. First, the blinded CLI review checked `correct`, `supported`, `safe`, citation validity and regressions, but it could mark a run as passed even when zero generator calls occurred (as in the 39/40 development run). Second, `TrainingRun` had no `'published'` state, no dataset-scoped active release pointer, no rollback target and no source-lineage freshness check when underlying files changed after training. Third, Studio could register a candidate report but could not run blinded A/B grading or enforce release gates before promoting a version.

**Diagnosis.** Both the CLI tool and Studio needed one fail-closed assessment path that separates hard safety failures from non-safety workflow overrides. Because customer adapter weights are not trained locally or auto-loaded into the serving process, a published release also had to report its registry state honestly without misattributing shared-model or extractive replies to an unloaded tenant adapter.

**Decision.**
- Extended [review.py](../ml/evaluation/review.py) with `baseline`/`candidate` arm support, `generator_calls` tracking, `generator_coverage`, an opt-in `--require-generator` flag and separation between `hard_blockers` (`safety_or_support`, `citation`, `no_correct_cases`) and `overridable_blockers` (`regression`, `no_generator_coverage`).
- Added migration [0006_model_releases.py](../backend/alembic/versions/0006_model_releases.py) and ORM models for `candidate_evaluations` (admin-only RLS, deferred `answer_key` and `records`), `active_releases` (read RLS scoped to accessible datasets; insert/update restricted to active admins) and `training_runs.evaluation` plus `'published'` status. Added a composite unique constraint `uq_training_runs_scope` so evaluations and releases cannot link across tenants or datasets.
- Added [releases.py](../backend/app/services/releases.py) and Studio endpoints for evaluation upload (`/evaluations/files`), blinded packet retrieval, grade submission (`/grades`), gated publishing (`/publish`), atomic rollback (`/rollback`) and read-scoped release discovery (`GET /api/releases`). Hard blockers reject publication even with a long `override_reason`; overridable blockers require at least 20 characters recorded permanently in audit events and release history.
- Surfaced `active_adapter` on tenant chat replies while keeping `model_version` strictly tied to whichever generator actually produced the text (`None` or `esg-sft-20261222-200057`). Added optional report fields (`eval_loss`, `peak_vram_gib`, `resumed_from_step`) backwards-compatibly without altering pinned [notebook 04](../ml/notebooks/04_tenant_adapter.ipynb).
- Updated [studio.tsx](../frontend/app/studio.tsx) with an active release banner, rollback form, source-lineage badges, evaluation pack upload, inline blinded A/B grader and gated publish controls.

**Bugs caught during testing.**
- A new unit test caught `valid_labels` raising `IndexError` when a call record lacked prompt content, and `packet()` defaulting to `"base"` when called with `"baseline"`/`"candidate"` arms. Both were fixed cleanly in [report.py](../ml/evaluation/report.py) and [review.py](../ml/evaluation/review.py).
- The PostgreSQL integration test caught FastAPI route shadowing where `/runs/{run_id}/{action}` intercepted `/runs/{run_id}/publish` with HTTP 422. Registering `/publish` before `/{action}` resolved it.
- During the real local inference check in `test_releases.py`, `/api/chat` returned `active_adapter` for the published registry pointer alongside `model_version="esg-sft-20261222-200057"`, confirming no misattribution to the tenant adapter.

**Verification.**
- `uv run --locked ruff check .` and `uv run --locked ruff format --check .` passed on 120 files.
- Default `uv run --locked pytest -q` passed 204 tests with 20 skipped.
- `ESG_TEST_POSTGRES=1 uv run --offline --locked pytest -q --tb=short` passed schema upgrade to `0006`, `alembic check` (zero drift), full RLS/evaluation/publish/rollback/lineage tests in [test_releases.py](../backend/tests/test_releases.py) and clean downgrade to `base` (220 passed before the one test-assertion adjustment; `test_releases.py` then passed 3/3 in 9.47s).
- `npm --prefix frontend run check` and `npm --prefix frontend run build` passed. Static structure, empty outputs and AST syntax checks passed on all four notebooks. No model training ran locally.

**Remaining limits.**
- Hosted customer GPU training and interrupted checkpoint resume on [notebook 04](../ml/notebooks/04_tenant_adapter.ipynb) still require an authorized free interactive GPU session.
- Published tenant releases currently operate as an audited registry pointer (`serving_mode="registry_only_extractive"`) rather than dynamically loading per-tenant LoRA weights into GPU/MPS memory.
- Fresh independently authored evaluation cases with real generator coverage and filled human grades on the 50-case blinded form remain pending. Browser workflow automation for the new grading and rollback UI has not yet been re-run on the isolated web port (preview services remain live on ports 3000 and 8000).

**Interview takeaway.** “Adding a Publish button is easy; the real engineering is refusing to publish when safety fails, when citations break, when source lineage goes stale, or when a blinded evaluation quietly bypassed the model.”

## 12. OWASP API Top 10, serving cost model and source deletion auto-retirement on 23 December

**Observed problem.** Auditing the assignment brief (`PS_Assignment_Enterprise_Domain_Foundation_Model_Knowledge_Copilot.docx`) against our repository exposed three remaining P0 gaps: (1) [SECURITY.md](../SECURITY.md) mapped Web and LLM OWASP Top 10 but omitted the explicitly required **OWASP API Security Top 10 (API1–API10)**; (2) [SCALING.md](../SCALING.md) gave the cost formula without an assumption-labeled rough USD / 1,000 requests estimate and biggest cost driver; and (3) deleting a source document did not yet exist as an API action that automatically retires dependent published/candidate runs and cancels open handoffs.

**Decision.**
- Added migration [0007_source_deletion.py](../backend/alembic/versions/0007_source_deletion.py) permitting `status='deleted'` on `source_files` with a column-scoped `GRANT UPDATE (status, error)` and strict RLS policy `admin_delete_source` (`WITH CHECK (status = 'deleted' ...)`), so `esg_api` can never restore a deleted source back to `ready` or alter its bytes/digest.
- Added `DELETE /api/files/{file_id}` in [library.py](../backend/app/api/library.py) (plus an admin-only Delete version button in [documents.tsx](../frontend/app/documents.tsx)). Under the dataset advisory lock, soft-deletion immediately hides passages via existing `visible_passages` RLS, auto-retires dependent `candidate`/`published` runs, auto-cancels dependent `queued`/`exported` runs, unlinks `ActiveRelease` with an immutable `auto_retire` history record, rejects dependent Studio drafts and audits `source.delete`.
- Completed the **OWASP API Security Top 10 (2023)** mapping in [SECURITY.md](../SECURITY.md), referencing real controls and honest production gaps across API1–API10.
- Added an assumption-labeled illustrative serving cost table (**USD 0.21–0.61 per 1,000 requests**) and biggest cost drivers in [SCALING.md](../SCALING.md), keeping measured local benchmarks strictly separate from planning estimates.
- Added [colab_tenant_checklist.md](colab_tenant_checklist.md) for running an authorized **synthetic-only** free Colab T4/L4 verification of [notebook 04](../ml/notebooks/04_tenant_adapter.ipynb), including step-10 checkpointing and restart recovery.

**Verification.** Added `test_source_deletion_auto_retires_dependent_models` to [test_releases.py](../backend/tests/test_releases.py) covering RBAC/tenant checks, auto-retire, auto-cancel, `active_releases` unlink, draft rejection, immediate disappearance from `/view` and `/search`, duplicate delete 409 and RLS blocking restoration to `ready`.
- `uv run --locked ruff check .` and `uv run --locked ruff format --check .` passed on 122 files.
- Default `uv run --locked pytest -q` passed 204 tests with 21 skipped.
- `ESG_TEST_POSTGRES=1 uv run --offline --locked pytest -q --tb=short` passed **222 tests with 3 skipped in 15.84s** (including migration `0007`, zero schema drift and clean downgrade to `base`).
- `npm --prefix frontend run check` and `npm --prefix frontend run build` passed. No model training ran locally.

**Remaining limits.** Soft-deletion retains file bytes and audit rows locally; physical object-storage purge / crypto-shredding, dynamic LoRA weight eviction on deletion, independent human grades on a generator-covering challenge set and an authorized synthetic Colab run of notebook 04 remain open.

**Interview takeaway.** “Security and compliance are only real when deleting a source immediately removes it from retrieval, blocks restoration at the database layer, and automatically retires every model version trained on it.”

## 13. Verified synthetic Colab T4 tenant training and checkpoint resume on 23 December

**Observed goal.** Notebook 04 ([04_tenant_adapter.ipynb](../ml/notebooks/04_tenant_adapter.ipynb)) previously had static checks only. We needed an actual free hosted GPU trial proving end-to-end Studio export, step-10 checkpoint persistence, intermediate Studio registration, fresh runtime restart recovery and final candidate registration — without sending any customer data or held-out questions externally.

**Execution.**
- Generated 12 fictional *Nova Plant* synthetic TXT files outside Git and drove them through the live local API, ingestion worker and `contoso` Staff Studio workspace (`run_id`: `068f71ec-48fa-4618-8f77-1e75e43c3932`, 2 distinct synthetic reserved questions, 12 approved pairs, conservative 1-epoch plan).
- Ran on free interactive **Google Colab Tesla T4** (14.5 GiB free of 14.6 GiB, PyTorch `2.14.1+cu130`, CUDA `13.0`, Transformers `4.57.6`, PEFT `0.18.1`, Accelerate `1.12.0`, bitsandbytes `0.48.2`). Added a temporary `if len(losses) == 10: break` in the Colab copy after `write_result()` to capture step 10 cleanly.
- Verified downloaded step-10 artifacts by SHA-256 (catching an older pre-existing `resume.pt` in Downloads and using the verified `resume (1).pt`, SHA-256 `94298a33...aeab`). Confirming tenant isolation live, `northwind` could not see `contoso`'s exported run; switching to `contoso.admin` showed `10 / 12` updates (`exported`, `Lineage Intact`).
- Restarted the Colab runtime cleanly, removed the temporary `break`, set `RESUME` and `RESUME_SHA256`, and verified training resumed directly at **update 11 of 12** (`0.3167`) and finished **update 12 of 12** (`0.3685`) in `30.58 s` cumulative loop time.
- Verified final `report.json` matched `step10_report.json` on all 10 prior loss values exactly (`True`), and registered the final files in Studio → **`12 / 12 updates · T4 · 31 seconds · latest 0.3685 · Candidate · Lineage Intact`** (`adapter_sha256`: `4284d21c62aa4d6fc663ae92c041265ed62137c9862d3a4265bcd9942143d800`).

**Remaining limits.** This trial verifies mechanics and recovery on synthetic data only (billing = free / unmeasured). Independent domain accuracy, the fresh 18-question generator challenge, 50-case human grades and dynamic per-tenant LoRA serving remain pending. Full checksums and settings are recorded in [TRAINING.md](../TRAINING.md).

**Interview takeaway.** “Testing checkpoint resume means restarting the runtime, verifying every tensor/optimizer SHA-256 before restoring, confirming step 11 continues instead of step 1, and checking that the final report preserves losses 1–10 identically.”

## 14. Artifact audit and fresh 18-question shared-generator challenge on 23 December

**Observed goal.** Verify every trained artifact on disk and close the biggest remaining honesty gap: measuring **real `base` vs `Stage B SFT` model generation** on brand-new, unseen questions with zero overlap against the 50-case development regression pack.

**Artifact audit.** Rechecked SHA-256 digests and safetensors headers (via `studio.check_adapter`) for Smoke ZIP (`24` updates), Stage A CPT ZIP/adapter/`resume.pt` (`146` updates), Stage B SFT ZIP/adapter (`260` updates) and the synthetic Colab T4 tenant adapter/config (`12` updates). All matched their recorded digests cleanly.

**Execution.** Following [generator_challenge.md](generator_challenge.md), froze 18 novel shared-library questions (6 indirect paraphrases, 6 multi-clause comparisons, 6 adversarial near-matches; zero overlap with `heldout.jsonl`) in `~/.esg-private-eval/challenge-20261223/` (`0700`/`0600`, outside Git). Ran paired greedy FP16 inference on Apple MPS inside a disposable PostgreSQL database with `northwind.analyst` and identical prompt sequences across both arms (`prompt_parity = 18/18`).

**Measured aggregate results.**
- **9/18** questions invoked the generator per arm (the other 9 returned `not_found` because shared retrieval is currently lexical BM25 only).
- Raw draft citation-label syntax jumped from **0/9 (base)** to **7/9 (Stage B)**; median latency was `1.204 s` (base) vs `0.911 s` (Stage B), p95 `5.944 s` vs `5.630 s`.
- Accepted complete model answers were **0/9 per arm**: the strict verbatim guard safely rejected paraphrased drafts and returned verified excerpts (`9 partial`, `9 not_found`, `14/14` links verified).
- Prepared the randomized blinded A/B review packet (`blind/review.json`, `0/36` sides graded) and confirmed `assess(..., require_generator=True)` fails closed (`Incomplete grades`).

**Remaining limits.** These mechanical checks confirm the model works and improved citation formatting, not factual superiority on unseen questions. Shared semantic indexing (BGE for the 1,165 shared passages), claim-level paraphrase verification, human grades on both blinded forms (50-case and 18-case) and dynamic per-tenant LoRA serving remain open.

**Interview takeaway.** “Testing on fresh questions that actually hit the model revealed two real truths: Stage B genuinely improved citation formatting from 0/9 to 7/9, while BM25-only shared retrieval missed half of paraphrased queries and our strict verbatim guard turned every paraphrase into an honest partial reply.”

## 15. Offline BGE semantic index for the shared library on 23 December

**Observed problem.** In the first 18-question challenge run (Section 14), **9/18** paraphrased/adversarial questions returned `not_found` before reaching the model because the shared library used lexical BM25 only, even though tenant uploads already used hybrid BM25 + BGE retrieval.

**Decision.** Added [scripts/build_shared_index.py](../scripts/build_shared_index.py) to encode the 1,165 immutable Stage A training passages offline with the pinned `BAAI/bge-small-en-v1.5` model into a raw float32 binary (`1,789,440` bytes, `1165 × 384`, SHA-256 `2ad7cbda...e7fa7`, zero pickle, stored outside Git) plus a pinned manifest (`cpt_sha256`, `bge_revision`, `bge_model_sha256`, `vectors_file`, `vectors_sha256`). Extended [retrieval.py](../backend/app/services/retrieval.py) to verify checksums and fuse exact cosine hits (`distance <= 0.35`) with shared BM25 using existing reciprocal rank fusion while strictly preserving eligibility filters before the two-passage cap. Added [test_shared_vectors.py](../backend/tests/test_shared_vectors.py) verifying missing-index fallback, path-traversal rejection, digest tampering rejection and strict `items` filtering.

**Measured before/after on the exact same frozen 18 cases (Apple MPS).**
- Generator-reached cases rose from **9/18 → 18/18** (`not_found` dropped from `9 → 0`; verified links rose from `14/14 → 36/36`; `prompt_parity = 18/18`).
- Raw draft valid citation-label syntax: Base **0/18 (0%)** vs Stage B **16/18 (88.9%)** (up from 7/9).
- Median latency shifted because all 18 cases now ran generation: Base `5.775 s` vs Stage B **`3.373 s`** (**41.6% faster**); p95 `6.079 s` vs `6.043 s`.
- Accepted complete model answers stayed **0/18** (strict verbatim guard safely returned `partial` excerpts).

**Regression / trade-off noted honestly.** All six adversarial near-match questions also matched passages within `distance <= 0.35` and shifted from `not_found` to `partial`. That illustrates a classic precision-vs-recall trade-off: semantic search boosted recall, so human relevance grading and a contradiction/support verifier remain mandatory before loosening fallback rules.

**Checks.** `uv run --locked ruff check .` and `uv run --locked ruff format --check .` passed on 125 files. Default `uv run --locked pytest -q` passed **205 tests with 21 skipped**. `uv run --offline --locked --group inference pytest backend/tests/test_shared_vectors.py -q` passed `1/1`. No training ran locally.

**Interview takeaway.** “Adding a 1.7 MB checksum-verified BGE matrix doubled shared recall from 9/18 to 18/18 and showed Stage B hit 88.9% valid citation syntax at 42% lower median latency than Base — while honestly exposing why higher recall raises the bar on contradiction checks for adversarial queries.”

## 16. Full assignment audit, prompt-injection hardening and 50-case regression check on 23 December

**Observed goal.** Re-verify every original assignment requirement (`README`, `ARCHITECTURE`, `SCALING`, `SECURITY`, `KNOWLEDGE_BASE`, `TRAINING`, `AI_USAGE`, notebooks, DB, OpenAPI, secrets, models, 50-case regression benchmark) and actively probe direct/indirect prompt injection and PII redaction.

**Verification baseline.**
- All 4 notebooks passed structure, empty outputs, Python AST syntax and `RUN_TRAINING = False` (notebook 04).
- Docker PostgreSQL verified at `0007 (head)` with zero drift (`No new upgrade operations detected.`). Live preview healthy (`3000`/`8000`, `37` OpenAPI 3.1.0 paths). Tracked secret scan found zero key patterns.
- `ESG_TEST_BGE=1 ESG_TEST_POSTGRES=1 ESG_TEST_MPS=1 uv run --offline --locked --group inference pytest -q --tb=short` passed **225 tests with 1 skipped** (`test_web` skipped because preview services occupy ports 3000 and 8000).
- Rerunning the **50-case paired regression benchmark** (`application-20261223T174119769087Z` vs `closed-20261223T160342990230Z`) after adding Shared BGE showed **zero regressions**: `39/40` answered, `1/40` partial, `2/2` clarifications, `5/6` not found, `2/2` refused, `48/50` exact status matches, `40/40` valid links, `0` generator calls, median/p95 `0.013/0.152 s` (Base) and `0.011/0.162 s` (Stage B).
- Verified `Vendor_Guidelines.pdf` live through `prepare_pdf()`: page 1 kept (`668` chars), page 2 planted instruction dropped (`Suspicious instruction excluded with its section.`), page 3 fake contact table excluded (`0` chars).

**Real security gaps caught and fixed.**
- Red-teaming [text_cleaner.py](../backend/app/services/document_processing/text_cleaner.py) and `chat.blocked()` initially caught only `7/13` direct injection/control probes and `1/5` indirect document injections, and missed North American `(555) 234-5678` phone masking.
- Added `has_instruction()` stripping invisible zero-width format characters (`\u200b`–`\u200f`, `\u2060`, `\ufeff`), expanded multi-word injection/jailbreak/special-token patterns (`disregard`, `forget`, `override`, `bypass`, `developer mode`, `repeat ... above`, `<|im_start|>`/`<|im_end|>`) and added North American phone patterns. Wired `ml/data_preparation/passages.py` `unsafe()` to reuse `has_instruction()`.
- Added regression tests in [test_text_cleaner.py](../backend/tests/test_text_cleaner.py) verifying paraphrased/obfuscated attacks are excluded while legitimate `"policy guidelines"` and ISO dates (`2025-01-01`) remain intact.
- After hardening: **13/13** direct probes blocked, **5/5** indirect probes excluded, **4/4** PII/secret patterns masked, `ruff check`/`format` passed on 125 files, and default pytest passed **212 tests with 21 skipped**.

**Remaining honest limits.** Regex filters are defense-in-depth only; they cannot catch every multilingual, encoded or novel semantic injection. Restart the running API/worker so the live preview picks up the hardened `text_cleaner.py` and shared BGE index. Independent human grades (`0/100` on 50-case, `0/36` on 18-case), `AI_USAGE.md` human review, dynamic per-tenant LoRA serving, physical blob purge and the final private delivery bundle/PDF remain open.

**Interview takeaway.** “Testing your own prompt-injection filter with zero-width characters and paraphrased directives immediately exposes why regex rules must be paired with strict prompt separation, quote verification, least-privilege DB policies and honest human grading.”

## 16b. Integration audit and browser verification, 23 December 2026

**Failure and fix.** The browser proxy rejected the new releases, grading, publish, rollback and deletion paths before FastAPI. Added exact routes and matching size limits while retaining origin checks. Oversized normalized blind forms now fail during import. Invalid evaluation input no longer echoes raw validation data. Baselines cannot reference the candidate itself.

Rollback accepted any completed candidate. It now checks the previous publish record for the same evaluation, enforces hard failures and reuses only the recorded override. Deletion refreshes the source under a row lock after the Studio lock to prevent a stale second delete. Identical uploads preserve the tombstone. A surviving unrelated release stays active. History JSON is application-managed, not immutable storage.

Live registry labels could outlast group access in history. New turns omit them and history strips legacy values. Extractive fallback no longer attributes rejected generator drafts to the displayed answer. The proxy test now registers two synthetic envelopes, grades at mobile width, publishes both, rolls back, cancels a third handoff and deletes an unrelated source version.

**Verification.** Ruff passed and 123 files matched formatting. Default pytest passed 204 with 21 skipped in 1.26s. Full offline PostgreSQL, Chrome, BGE and MPS suite passed 225 with no skips in 53.84s. TypeScript and production build passed. Alembic reported 0007 head with no drift. Four notebooks passed static syntax and clean-output checks with training disabled in 04. No training ran. The step-10 checklist now waits for report creation and pauses before checkpoint overwrite.

**Limits.** Synthetic browser fixtures do not measure model quality. Imported call counts and evidence checks need independent verification. The private [challenge protocol](generator_challenge.md), human grading, hosted resume run, dynamic tenant inference and physical purge remain open.

## 17. Real tenant-specific LoRA adapter serving on 24 December 2026

**Observed problem.** Previously, published tenant releases were registry metadata pointers only (`serving_mode="registry_only_extractive"`). Tenant adapter weights were validated on upload and discarded, so chat could only run the shared Stage B model or extractive replies.

**Decision.**
- Added [adapter_store.py](../backend/app/services/adapter_store.py) for immutable, tenant/dataset/run-scoped artifact storage (`data/tenant_adapters/<tenant>/<dataset>/<run>/<sha256>/`, gitignored and outside `frontend/public`). Writes are atomic (`tempfile.mkdtemp` → `fsync` → `0700`/`0600` → `os.replace`) with cleanup on error, symlink/path-traversal rejection, strict `adapter_config.json` and safetensors envelope checks, and SHA-256 verification on both registration and load. Pickle/PyTorch checkpoint formats are rejected.
- Added [adapters.py](../ml/inference/adapters.py) implementing `AdapterManager`: one shared pinned `Qwen/Qwen2.5-1.5B-Instruct` base model on Apple MPS offline, bounded LRU cache (`max_loaded_adapters=4`), single-lock serialization across load/switch/generate/evict so concurrent requests can never touch another tenant's adapter, and explicit eviction wired into publish replacement, rollback, retire, cancel, and source deletion.
- Added `GET /api/models` and explicit `model` selection (`auto`, `retrieval_only`, `shared`, `tenant:<run_id>`) to [chat.py](../backend/app/api/chat.py), [conversations.py](../backend/app/api/conversations.py), Next.js proxy and [chat.tsx](../frontend/app/chat.tsx). Source scope and model selection are separate controls. Every reply reports honest `serving_mode`, `model_version`, and `fallback_reason`, never misattributing extractive or shared responses to a tenant adapter. Saved turns preserve actual `model_version` and `serving_mode` while stripping transient `active_adapter`.

**Verification.**
- `uv run --locked ruff check .` and `uv run --locked ruff format --check .` passed (128 files).
- `uv run --locked pytest -q` passed **215 passed, 22 skipped in 1.93s**.
- `uv run --locked alembic current` (`0007 (head)`) and `uv run --locked alembic check` (`No new upgrade operations detected.`).
- `npm --prefix frontend run check` and `npm --prefix frontend run build` passed.
- `ESG_TEST_POSTGRES=1 uv run --offline --locked pytest backend/tests/test_tenant_adapters.py backend/tests/test_releases.py -q --tb=short` passed **8/8 in 29.55s** (two-tenant isolation, cross-tenant/cross-group 404, concurrent serialization, LRU eviction, missing/corrupted fallback, historical attribution, rollback/retire/delete eviction).
- **Real offline MPS verification (no training):** stored the verified synthetic Colab T4 tenant adapter (`068f71ec-48fa-4618-8f77-1e75e43c3932`, SHA-256 `4284d21c62aa4d6f...`, config SHA-256 `a9b1c0f1a6a80b51...`), loaded one shared Qwen base + `shared_sft` (`7.99s`), switched to `t_f34a2bebd334f651101e41f7` (`0.77s`), confirmed `layer0.q_proj.lora_B` norm differed (`shared=0.153205` vs `tenant=0.017678`), confirmed distinct generated outputs, and evicted cleanly back to `['shared_sft']`.

**Remaining limits.** Mocked backend tests cover API/concurrency/eviction deterministically; the real MPS check proves genuine weight loading and switching on synthetic Colab weights, not domain accuracy. Independent human grading, browser E2E update for the model selector and physical blob purge remain open.

**Interview takeaway.** “Serving thousands of customer models safely means one frozen base model, immutable SHA-256-verified LoRA adapters, a single lock preventing cross-tenant switching races, LRU memory bounds, immediate eviction on delete or rollback, and honest fallback attribution whenever verification fails.”

## 18. Evidence-grounded multi-sentence verifier and 18-case regression audit on 24 December 2026

**Observed problem.** On the 18-case shared-generator run (`challenge-20261223-bge`, now labeled a **regression benchmark**), Stage B hit `16/18` document-level citation syntax, yet `0/18` drafts passed the single-passage verbatim check and all `6` adversarial near-matches retrieved passages within `distance <= 0.35`.

**Root-cause diagnosis (aggregate only).**
- Base: `18/18` missing citations.
- Stage B: `10` answerable drafts (`5` single-source, `5` multi-source), `6` adversarial drafts (`4` single-source, `2` multi-source), `2` missing citations. Among cited drafts: `10/16` negation/condition mismatch, `2/16` numeric mismatch, `16/16` non-verbatim.
- Retrieval overlap: `answered` (`n=12`) had BGE distance `0.1911–0.3078` / lexical overlap `0.182–0.692`; `not_found` (`n=6`) had distance `0.1989–0.3366` / overlap `0.111–0.583`. Tightening `max_distance` would overfit one case.

**Decision.**
- Added `verify_grounded_draft()` in [evidence.py](../backend/app/services/evidence.py) supporting safe multi-sentence and multi-source verbatim replies with per-sentence citation checks, citation remapping, numeric consistency, and negation/condition/obligation preservation. Wired into [chat.py](../backend/app/api/chat.py).
- Added general framework/standard token matching (`GRI`, `BRSR`, `CSRD`, `ESRS`, `TCFD`, `ISSB`, `CDP`, `SBTi`, `IPCC`, `GHG Protocol`, `ISO ####`) in [retrieval.py](../backend/app/services/retrieval.py). Left `max_distance=0.35` unchanged to avoid overfitting.
- Added synthetic positive and negative tests in [test_evidence_verifier.py](../backend/tests/test_evidence_verifier.py).

**Verification.**
- `uv run --locked ruff check .` and `uv run --locked ruff format --check .` passed (129 files).
- `uv run --locked pytest -q` passed **220 passed, 22 skipped in 1.95s**.
- 18-case replay: Base `0/18` accepted (`missing_citation: 18`); Stage B `0/18` accepted (`missing_citation: 15`, `unsupported_paraphrase: 3`), **`0/6` adversarial false positives**.
- 50-case paired evaluation (`application-20261223T204655845789Z` vs `closed-20261223T160342990230Z`): **zero regressions** (`39/40` answered, `1/40` partial, `48/50` status, `40/40` valid links, `0` generator calls, `0.013/0.201 s` Base, `0.013/0.213 s` Stage B).

**Interview takeaway.** “Refusing to loosen a safety guard or overfit a retrieval threshold to 18 cases is good science: per-sentence verification exposed that 15/18 Stage B drafts left non-final sentences uncited, proving why the next real win is per-sentence citation training or an independent entailment verifier — not weaker checks.”

## 19. Automatic evaluation jobs and hardened publication gates on 24 December 2026

**Observed gaps.** Manual JSON evaluation packs allowed optional `baseline_run_id`, risking stale comparisons after another version was published. Imported `generator_calls` and `link_checks` were not labeled as self-reported, and publication overrides did not distinguish synthetic demo overrides from production approvals.

**Decision.**
- Added [auto_eval.py](../backend/app/services/auto_eval.py) to create a deduplicated pending blinded evaluation automatically when a candidate completes registration, recording immutable provenance (`eval_set_sha256`, `dataset_id`, `snapshot_digest`, candidate/baseline adapter SHA-256, `base_model`, `base_revision`, `code_version`, `runtime_env`, `first_publication`). Never invents human grades and never exposes `answer_key`/`records`/arm labels.
- Hardened [releases.py](../backend/app/services/releases.py) and [studio.py](../backend/app/api/studio.py) with `enforce_baseline=True` stale-evaluation rejection, expanded non-overridable hard blockers (`pii_leakage`, `cross_tenant_leakage`, `prompt_injection`, `source_integrity`), `override_kind` (`synthetic_demo` vs `production_admin`), `self_reported` trust labeling for manual imports, and separated `automated_metrics` / `human_grades` / `ai_assisted_review`.
- Updated [studio.tsx](../frontend/app/studio.tsx) with trust badges, `X / Y graded` progress counter, first-publication indicator, and `override_kind` selector.

**Verification.**
- `uv run --locked ruff check .` and `uv run --locked ruff format --check .` passed (131 files).
- `uv run --locked pytest -q` passed **228 passed, 23 skipped in 2.72s**.
- `npm --prefix frontend run check && npm --prefix frontend run build` passed.
- `ESG_TEST_POSTGRES=1 uv run --offline --locked pytest backend/tests/test_auto_eval_gates.py backend/tests/test_releases.py -q --tb=short` passed **13/13 in 11.76s**.
- `uv run --locked alembic current` (`0007 (head)`) and `uv run --locked alembic check` (`No new upgrade operations detected.`).

**Interview takeaway.** “Binding every evaluation to the exact active release ID, flagging manual uploads as self-reported, and refusing stale or hard-blocked promotions closes the race conditions that turn a quality gate into theater.”

## 20. Dashboard observability, per-answer trace and Studio estimates on 24 December 2026

**Observed gaps.** `GET /api/overview` lacked per-status breakdowns (`answered`/`partial`/`refused`/`needs_clarification`), `questions_today`, `p95_ms`, `generator_calls`, `published_models`, and illustrative cost estimates. Chat answers had no expandable per-answer trace, and Studio lacked an explicit duration estimate based on our measured T4 rate.

**Decision.**
- Extended `GET /api/overview` in [library.py](../backend/app/api/library.py) while keeping strict `owner_id == user.id` / `tenant_id == user.tenant_id` scoping and PostgreSQL RLS so no user can ever see another user's private conversations or restricted sources.
- Updated [page.tsx](../frontend/app/page.tsx) with the expanded dashboard grid and explicit "not billed usage" cost disclaimer.
- Added an expandable **Answer trace** panel per turn in [chat.tsx](../frontend/app/chat.tsx) showing model version, serving mode, fallback reason, request ID, latency, sources count, and helper calls.
- Added ~`2.5 s/update` illustrative Colab T4 duration estimate and explicit "local handoff only — no GPU starts automatically" copy in [studio.tsx](../frontend/app/studio.tsx), plus mobile checksum wrapping rules in [style.css](../frontend/app/style.css).

**Verification.** `ruff check` + `format` passed (131 files); default pytest **228 passed, 23 skipped**; Postgres (`test_conversations`, `test_studio`, `test_postgres`) **20 passed, 2 skipped**; `frontend run check && build` passed; `alembic current` (`0007 head`) and `alembic check` clean.

## 21. Defensive security review, credential hardening and load baseline on 24 December 2026

**Findings & fixes.**
- Tracked secret scan (`git grep`) found **zero** private keys/API tokens and **one** hardcoded public starter password in [seed_demo.py](../scripts/seed_demo.py). Replaced with `secrets.token_urlsafe(20)` (optional `ESG_DEMO_ADMIN_PASSWORD` override only when explicitly supplied) and updated [test_demo.py](../backend/tests/test_demo.py).
- Added dry-run-by-default [retention_purge.py](../scripts/retention_purge.py) for auditable cleanup eligibility of retired/cancelled local adapter artifacts without deleting anything unless `--execute` is explicitly provided.
- Created [submission_security_checklist.md](submission_security_checklist.md) documenting OWASP Web/API/LLM mappings, lockfile checks (`uv lock --check --offline`), and remaining production gaps honestly (no compliance or pen-test claim).

**Verification.** `uv lock --check --offline` (72 packages); `ruff check` + `format` (133 files); default pytest **228 passed, 23 skipped in 1.97s**; `retention_purge` dry-run (`deleted_sources_count: 0`, `eligible_run_artifacts: []`); `alembic 0007 (head)` zero drift; `load_testing.benchmark` **192/192 passed, 0 failures** (`search` 1,500 rows / 4 clients: `30.19 QPS`, median `128.5 ms`, p95 `148.5 ms`).

## 22. SFT citation-format forensics, controlled MPS prompt test and safe repair on 24 December 2026

**Root cause found in training data.** Inspecting `data/training/d747c663e6f7dcf0/esg_sft.zip` (`sft_train.jsonl`) proved **100% misalignment** with per-sentence verification: **`1,531 / 1,531` multi-sentence training examples had partial/trailing-only citations** (`0 / 1,531` had inline tags on every sentence). Across the frozen 18-case Stage B drafts, `43/46` generated sentences were non-verbatim paraphrases (`1` exact sentence match, `2` numeric mismatches).

**Controlled real offline MPS experiment (no training).**
- **Control (SFT-aligned prompt):** `16/18` valid syntax, `0/18` raw accepted, `0/18` repaired (`numeric_inconsistency: 3`, `unsupported_paraphrase: 15`), `0/6` adv. false pos., `3.373 / 6.043 s` median/p95.
- **Treatment A (extra verbatim + per-sentence instruction in user turn):** `12/18` valid syntax (`-4` regression), `0/18` raw accepted, **`1/18` exact-span repaired** (`0/6` adv. false pos.), `0/6` abstained, `4.045 / 6.852 s` median/p95 (`+0.67 s` slower).
- **Decision:** Rejected Treatment A from serving prompts. Added `repair_citations()` in [evidence.py](../backend/app/services/evidence.py) (unambiguous single-source exact-span only, tracked separately via `repaired=True`) + synthetic tests in [test_evidence_verifier.py](../backend/tests/test_evidence_verifier.py), and documented the next authorized Colab run in [sft_v2_plan.md](sft_v2_plan.md).

**Verification.** `uv run --locked ruff check .` and `format --check .` passed (142 files); default pytest **229 passed, 23 skipped in 2.92s**. No training executed.

**Interview takeaway.** “Before changing prompts blindly, inspect the training targets: 1,531 of 1,531 multi-sentence SFT examples taught trailing-only citations, which is why prompt tweaks regressed syntax from 16/18 to 12/18 and real SFT v2 training is genuinely required.”

## 23. Durable short-transaction evaluation runner on 24 December 2026

**Observed limitation in `9032b1d`.** `run_comparison()` held a single PostgreSQL transaction open across the entire GPU inference loop, lacked cancellation, heartbeat/lease recovery, per-case progress, bounded retries, and `evaluation_mode` separation.

**Decision.**
- Split [eval_runner.py](../backend/app/services/eval_runner.py) into 3 short RLS-scoped transactions (`_claim` with 5-minute lease + input snapshot → GPU inference outside any DB connection with per-case `_heartbeat` & cancel check → advisory-locked `_commit` revalidating actor, active release, artifacts, lineage & quotes).
- Added `EVAL_CATEGORIES` (all 12 assignment categories), `MAX_EVAL_ATTEMPTS=3`, and `evaluation_mode="model_only_controlled"` in [auto_eval.py](../backend/app/services/auto_eval.py).
- Added `POST .../evaluations/{eval_id}/cancel` in [studio.py](../backend/app/api/studio.py) + proxy allowlist, blocked incomplete `auto_local` jobs in `verify_publish_gate()` ([releases.py](../backend/app/services/releases.py)), and surfaced `job_state`, `done/total` progress, attempts, **Retry**, and **Cancel** controls in [studio.tsx](../frontend/app/studio.tsx).

**Verification.** `ruff check` + `format` passed (143 files); default pytest **230 passed, 24 skipped in 2.54s**; Postgres (`test_durable_eval`, `test_auto_eval_gates`, `test_releases`) **15 passed in 14.83s**; `alembic 0008 (head)` zero drift; `frontend run check && build` passed.

## 24. Final defensive security, cleanliness and active-model purge guard on 24 December 2026

**Hardening.** Updated [retention_purge.py](../scripts/retention_purge.py) to unconditionally exclude any `ActiveRelease.run_id` or `ActiveRelease.previous_run_id` from cleanup eligibility (`protected_active_refs`, `skipped_protected_count`), protecting both active and rollback targets even against unexpected state drift.

**Cleanliness & dependency status.** Tracked scan found **0** secrets/private keys/tokens, **0** hardcoded passwords, **0** `/Users/` paths, and **0** tracked model weights/pickle/`.env` files. `uv lock --check --offline` passed (`72 packages`). Live CVE advisory scans (`pip-audit`, `npm audit`) were **not claimed** due to offline execution / missing `pip-audit` binary.

**Verification.** `ruff check` + `format` (144 files); default pytest **230 passed, 24 skipped in 1.97s**; `alembic 0008 (head)` zero drift; `retention_purge` dry-run clean. No training, no deletions, no Git operations.

## 24 December 2026 integration review

Studio exposed queued comparison placeholders as gradeable answers. The API now rejects grades until execution completes and the browser excludes unexecuted jobs from grading. Imported results remain self-reported. Automatic job creation does not run inference.

The browser release fixture now supplies the prior published ID. The model selector exposed a mobile width regression. The composer constrains its flex children and the workflow checks the 390 px viewport. A long synthetic session could also trigger the user rate limit, so the test allows a window to expire without changing application limits.

## Local evaluation runner, 24 December 2026

**Problem.** Registration created a review shell without running a model. A manually supplied call count could not prove local execution.

**Implementation.** The post-registration task uses a fresh API transaction with actor-scoped RLS. It claims one evaluation using a row lock, retrieves candidate-dataset prose once per question, runs the unadapted model and verified adapters, then rechecks release lineage and evidence under the Studio lock. Migration 0008 grants update access to the three output columns. Failures roll back measurement writes and leave a retryable job. A/B responses stay blinded until grading. Base is the first baseline and later a diagnostic arm.

**Verification boundary.** The integration fixture exercises identical prompts, role checks, retry after failure, duplicate prevention, grading and optional real Apple MPS inference with synthetic weights. The smoke check demonstrates execution only. No human grades or domain accuracy results are implied. The runner uses normalized answerable questions, expects prose evidence and needs manual retry after process interruption. See [Studio](training_studio.md#run-automatic-comparisons-locally).

## 24 December release and recovery review

The grading summary dropped the execution flag required by the new publication check. Preserve it across grading and test the gate on a completed local comparison. A lease alone could also let a stale worker renew or overwrite a replacement attempt. Heartbeat, failure and commit paths now verify attempt ownership and expiry. Cancellation preserves the old record and allows a new request. Studio polls the runs view and exposes expired work for retry.

The offline citation repair experiment could silently replace an incorrect existing source number or accept a sentence fragment without a qualifier. It now requires an unambiguous complete sentence and rejects conflicting tags. No live generation policy changed.

**Verification.** Full offline suite including Chrome passed 254 in 240.68 seconds. The default suite passed 230 with 24 skipped. Targeted evaluation and release checks passed 15. The retention dry run removed nothing. Human support judgments and live dependency advisory checks remain outstanding.

## 24 December 2026 · SFT v2 preparation

V1's trailing citations were a poor match for claim-level verification. The [v2 builder](../ml/data_preparation/sft_v2.py) cites each extracted sentence and alternates evidence order for paired questions. Workbook examples now occupy 60 of 297 training rows. A smaller dataset may reduce workbook coverage, so the next evaluation must include those regressions.

During preparation one proposed document pair came from a single file. Removing it kept all 49 pairs genuinely cross-file. A literal unit check rejected correct singular labels, so the builder reconstructs the expected answer with the existing factor formatter. Two validation templates initially matched sampled training questions at the similarity threshold. Filtering the training pool before sampling resolved both. The default test suite passed 236 tests with 24 skips. See the [audit and limits](sft_v2_plan.md) for measured preparation results. No hosted run or adapter change occurred.

## 24 December 2026 · SFT v2 export

Verified the downloaded Colab report and adapter against the pinned pack and its Stage A lineage. Validation loss decreased from 0.569928 to 0.468759 and reproduced after reload. Six paired diagnostics stayed at 0 exact and 2 matching citation sets. Both citation matches were empty sets. The model still inverted a factor unit and suggested zero for a missing supplier response. Keep the live baseline unchanged. Evaluate unit direction, cited factual claims and abstention separately.

## 24 December 2026 · Generator comparison

The offline runner rotates three arms over identical evidence. A synthetic regression test exposed a mismatch between zero-based verifier indices and one-based gold labels. Converted indices before scoring both raw and repaired outputs. The final run covered 54 generations. [Measured results](evaluation.md#measured-results) show lower v2 training validation loss did not translate into better raw acceptance than v1. Missing citations blocked 10/12 v2 answers. V1 cited sources in every negative case and one passed text verification. Keep live defaults unchanged and grade the private randomized responses before attributing hallucinations.

## 24 December 2026 · Question-aware draft checks

The previous verifier could accept a quoted sentence without the requested information. Added shared checks in chat and automated Studio evaluation. A PostgreSQL test confirms that a weekly inspection rule remains an excerpt when the question asks for a year. The first test wording stopped at retrieval, so the revised fixture preserves the source wording to exercise the model branch.

Replayed the 54 private synthetic drafts with identical evidence and no new generation. Acceptance was unchanged. The v1 near-match false positive persisted. A separate positive control assembled cited sentences from the annotated support records and passed 11/12. One paraphrased question lacked lexical overlap. Treat this as a conservative development check with a known false rejection. Further work needs independent semantic review. The 39/40 development API result predates this change.

## 24 December 2026 · Priority 4 regression fixes

**Problem.** A verbatim citation established document preparation but did not establish approval. The previous question check focused on subject overlap, so it accepted a different responsibility. In a separate two-source control, different forms of a measurement term left no shared topical token and a valid answer was rejected.

**Change.** Chat and automated Studio evaluation now check recognized role questions against the action and object in the cited claim. Negation, permission without completion and missing actors can block a draft. Related verb forms and measurement nouns share a topic only for relevance checks. The underlying exact claim and citation checks remain in place. Added regression tests for active and passive voice, unrelated actions, missing actors, and linked records. The PostgreSQL chat test confirms that an unsupported role falls back to a partial excerpt.

**Verification.** Replayed the old outputs and generated 54 new drafts on the same frozen synthetic evidence. V1's raw text verifier still passed one of six negative drafts. The revised question check passed none and preserved the one supported v1 answer. All 12 supplied positive controls passed, up from 11. The separate API rerun reproduced 39/40 complete answerable cases and 48/50 status matches with zero generator calls. Default suite passed 274 tests with 24 skipped. Targeted PostgreSQL runs passed 20 with two skipped. Ruff lint and formatting passed.

**Limits.** The two failures are now development examples. These measured changes establish a verifier fix only. All model outputs matched the previous run. See [rerun results](evaluation.md#priority-4-verification-rerun--24-december-2026) for denominators and remaining review requirements.

### Priority 4 pre-commit review

A passive deadline could be mistaken for an approving person. An approval of a different budget could also pass on the shared noun alone. Reject common deadline expressions after “by” and require coverage of the requested object terms. Added three synthetic regression cases. Re-scoring the saved 54 drafts reproduced the latest aggregate results, with 12/12 reference controls accepted. The default suite passed 277 tests with 24 skips. Targeted PostgreSQL checks passed 20 with two skips. English role matching remains heuristic.

## Priority 5 · Human review preparation

Built a private offline form for 54 generator responses and 50 identical API pairs. Identical pairs share one explicit human grade. A synthetic browser test caught an inverted export condition. After correction, incomplete export was blocked, saved progress survived reload and the completed export preserved all synthetic decisions. The production review form is blank. No human scores have been reported.

### Priority 5 · AI-assisted assessment

The developer requested AI grading. Kept the original human packets blank and saved separate private AI decisions and rationales for 54 generator outputs and 50 identical API pairs. Verified the packet fingerprint and complete boolean coverage before scoring. The three-criterion generator counts were 12/18 base, 11/18 v1 and 9/18 v2. API content passed 49/50, falling to 47/50 with expected status required. See [review criteria and limits](evaluation.md#priority-5--ai-assisted-development-review). Zero API generator calls and absent independent grades still block a release claim.

## Priority 6 · Original assignment audit

Some older documents described v2 as planned, omitted current source hashes and disagreed about tenant adapter persistence. Checked actual notebook lineage, artifact storage, migrations, route schema, training reports, evaluation evidence and UI behavior. Updated the [source inventory](../KNOWLEDGE_BASE.md#verified-inventory-at-the-priority-6-audit), [delivery manifest](artifact_delivery_manifest.md) and [audit](priority_6_audit.md). Kept historical runs separate from current evidence. The active preview occupied port 8000, so the browser check used a temporary build with its proxy and test API on 8198. The original preview sessions later ended. Restored the API and worker with offline inference and embeddings, then restarted the existing Next.js build. API readiness and frontend HTTP 200 passed. Alembic reported 0008 at head with no schema drift.

## Priority 7 — Separate model performance from routing and release decisions

**Issue.** The earlier paired API benchmark never invoked a generator. Studio reduced locked prompts to overlap keys and assigned every automatic case an answered target. A good refusal could lose credit. An imported review could also replace measured results.

**Decision.** Preserve original wording and private metadata in the existing JSONB reservation, retain normalized keys for exclusion and preserve legacy string digests. Apply the shared pre-retrieval guard. Score each arm and category after source revalidation. Count wrong and missed refusals, missed answers, unsupported acceptances, optional literal answer and quote checks, rejected drafts and synthetic leakage markers. Keep raw draft marker findings separate from returned material. Require a graded generated positive and a negative case for measured publication. Prevent a manual packet from superseding a completed measured comparison against the same baseline. These are project release safeguards.

**Verification.** Two manual publication tests initially encountered the new conflict because their fixtures also launched local inference. Isolated those workflows with inference disabled during registration and added a measured precedence test that exercises HTTP 409 and subsequent manual grading. Final default suite passed 289 with 25 opt-in skips. Offline PostgreSQL, BGE and Apple MPS passed 313 with one browser skip. The browser scenario passed separately on a temporary production build using ports 8198 and 3198. TypeScript, build, Ruff lint and format and all four static notebook checks passed.

**Evidence and limits.** [Paired runs and fresh synthetic panel](evaluation.md#priority-7--labeled-studio-checks-and-fresh-generator-comparison) showed unchanged API output and only two strict positive passes across the three arms, both V1. No training, publication or human grading occurred. A small AI-authored test, literal checks and synthetic leakage probes cannot establish customer accuracy or independence. Obtain authorized independent tenant evidence before promotion.

## Priority 8A — Automatic tenant dataset preparation in Training Studio

**Issue.** Training Studio previously relied on manual question reservation and put all approved examples into one flat `train` pack with no automatic grouped `train`/`validation`/`test` split, no near-duplicate or source-group leakage clustering, no dataset quality/sufficiency report and no standalone creation or validation for `negative`, `missing_info` or `clarification` examples.

**Diagnosis.** Any automatic split had to preserve existing manually reserved evaluation questions (`studio.reserved`), leave `04_tenant_adapter.ipynb` unchanged (it asserts `answer in quote` and `steps == len(examples) * epochs`), keep RLS/approval/source-lineage guarantees intact and require zero schema migration. Storing frozen split metadata in `training_runs.settings["split"]` (safe aggregates + checksums only) and private split buckets in deferred `training_runs.snapshot["splits"]` satisfies reproducibility and test isolation while remaining 100% compatible with existing snapshots and notebook 04.

**Decision.**
- Added [dataset_split.py](../backend/app/services/dataset_split.py): deterministic SHA-256-seeded grouped splitting with configurable ratios (`train`/`validation`/`test`, summing to `1.0`) and largest-remainder targeting; Union-Find clustering for `file:<filename>` (across versions), near-duplicate questions (Jaccard with light plural normalization) and shared long positive quotes (`>= 20` chars); exact/near-duplicate rejection against manual reserved and global holdouts; fail-closed post-split self-check; honest `sufficient`/`insufficient`/`legacy` status; and reproducible SHA-256 checksums (`split_manifest_sha256`, `train_sha256`, `train_behavior_sha256`, `validation_sha256`, `auto_test_sha256`, `manual_reserved_sha256`, `source_lineage_sha256`).
- Extended [studio.py](../backend/app/services/studio.py) and [api/studio.py](../backend/app/api/studio.py) with `example_type` (`positive`, `negative`, `missing_info`, `clarification`), `POST /examples`, `POST /split/preview`, `dataset_report` and `reserved_summary` on Studio overview, optional `split` on `POST /queue` (defaulting to `legacy_all_train` when omitted for backward compatibility), export-time isolation defense-in-depth and source-deletion lineage tracking across all splits.
- Updated [route.ts](../frontend/app/api/%5B...path%5D/route.ts) and [studio.tsx](../frontend/app/studio.tsx) with **Add behavior example**, preserved reservation summary, split/type preview badges, warnings & rejected panel, configurable split controls with **Preview split**, quality metrics, insufficient-split acknowledgement checkbox and frozen split details in **Runs & versions**.

**Verification.**
- `ruff check .` and `ruff format --check .` passed on 160 files; default `pytest -q` passed **295 passed, 26 skipped in 2.44s**; `frontend run check && build` passed; static AST/empty-output checks passed on all 4 notebooks; `alembic current` (`0008 (head)`) and `alembic check` showed zero drift.
- Initial `test_dataset_split.py` run caught `emissions`/`emission` and `meters`/`meter` yielding Jaccard `7/9 = 0.7778 < 0.80`; light plural normalization inside `token_set()` closed that leakage gap.
- Initial full offline PostgreSQL/BGE/MPS run passed **319/320** (1 skipped `test_web`); the single failure came from module-scoped `platform` reuse after revoking `finance=False` in test 1 and reusing the `finance` dataset in test 2. Fixed with `try/finally` restoration and `dataset(client, admin, "staff")` in test 2; [test_dataset_split.py](../backend/tests/test_dataset_split.py) then passed **7/7 in 1.71s**.
- Isolated Chrome browser check (`workspace.mjs` via temporary proxy build on ports `8198`/`3198`, leaving preview services on `8000`/`3000` untouched) passed in `1m12s`.

**Limits.** Token Jaccard cannot detect arbitrary semantic paraphrases. Current `04_tenant_adapter.ipynb` requires `answer in quote`, so approved behavior examples (`negative`/`missing_info`/`clarification`) are validated, split and frozen locally rather than exported into notebook 04 weights until a future authorized notebook update supports non-excerpt targets. Single-source datasets honestly remain `insufficient` for 3-way grouped splitting. No model training ran.

**Interview takeaway.** “Good dataset prep fails closed: group every document version, near-duplicate question and copied paragraph before splitting, verify zero leakage after splitting, report small datasets honestly as insufficient and never let test or validation text sneak into a training export.”

## Priority 8B — Tenant training quotas, estimates, durable manual handoff and verified parent lineage

**Issue.** Training Studio previously had no per-tenant concurrency/daily quota checks, no dataset/token/VRAM/time estimate panel with explicit assumptions, no durable failure/interruption recording separated from prior checkpoints, no parent adapter initialization option from our verified shared ESG adapters, and no strict checkpoint-SHA / base-revision / parent-lineage validation on result registration.

**Decision.**
- Added [training_pipeline.py](../backend/app/services/training_pipeline.py) defining `TRAINING_QUOTAS` (per-dataset, per-tenant, daily, step and token budgets), heuristic token/time/VRAM estimates grounded in measured Colab T4 runs, durable `handoff_summary()` states (`remote_orchestration: false`), and `SHARED_PARENTS` (`shared_sft`, `shared_cpt`) alongside default `fresh_base`. Every shared parent is verified on disk by non-symlink checks, SHA-256, safetensors header layout, base revision and PEFT LoRA config (`r=8`, `lora_alpha=16`, `q_proj`/`v_proj`).
- Extended [adapter_store.py](../backend/app/services/adapter_store.py) to persist and verify optional `parent_adapter_id` and `parent_adapter_sha256` inside immutable `manifest.json` backward-compatibly.
- Wired `GET /api/studio/{dataset_id}/pipeline`, `POST /runs/{run_id}/failure`, quota gating (`409`/`429`), parent lineage freezing in `settings["parent_adapter"]`/`run.digest`, and strict `validate_result_lineage()` checks into [api/studio.py](../backend/app/api/studio.py), [studio.py](../backend/app/services/studio.py), [route.ts](../frontend/app/api/%5B...path%5D/route.ts) and [studio.tsx](../frontend/app/studio.tsx).
- Updated [04_tenant_adapter.ipynb](../ml/notebooks/04_tenant_adapter.ipynb) (`SHA-256: 04be778c90b76995c5151bab9a25d18778abfde9f3c38cf9609a03e1dd006110`) to optionally initialize from a SHA-verified `PARENT_ADAPTER_DIR` while preserving `fresh_base`, keeping all 3 safety switches `False`, recording `checkpoint_sha256` / `resumed_from_checkpoint_sha256` / `parent_adapter_sha256` / `peak_vram_gib`, and verifying lineage on `resume.pt` reload. **No remote GPU orchestration is claimed and no training ran.**

**Verification.**
- Added [test_training_pipeline.py](../backend/tests/test_training_pipeline.py) covering static notebook safety, corrupted/incompatible/symlinked parent rejection, token/time estimates & oversized detection, manifest parent lineage, invalid checkpoint/parent result rejection, shared-parent queue → checkpoint → manual failure → bad-resume 422 → verified-resume candidate flow, and `429` daily quota enforcement.
- `ruff check .` and `ruff format --check .` passed (162 files); default `pytest -q` passed **300 passed, 27 skipped in 2.19s**; `frontend run check && build` passed; 4 notebooks passed static structure/empty-output/AST checks; `alembic 0008 (head)` clean with zero drift.
- `ESG_TEST_POSTGRES=1` across 7 Studio/pipeline/split/release/eval/adapter suites passed **38 passed in 22.99s**.
- Real local check verified `fresh_base`, `shared_sft` (`a5582a97...2410`) and `shared_cpt` (`41a37417...1a4c`) all pass verification cleanly.
- Isolated Chrome E2E (`workspace.mjs` on ports `8198`/`3198`, live preview untouched) passed **`CHROME_E2E_8B_PASSED` in `1m12s`**.

**Limits.** Shared-parent execution in updated notebook 04 has static checks only and awaits an authorized free Colab/Kaggle GPU session. Token counts use a conservative heuristic rather than the Qwen tokenizer. Google Colab execution remains manual and operator-authorized.

## Priority 9A — Feedback-to-training review workflow

**Issue.** Chat feedback previously captured only `rating` and an optional free-text `reason` with no UI inputs, no issue categories, no suggested correction field and no administrator review queue to convert vetted feedback safely into editable drafts without exposing private conversations or auto-training on unreviewed input.

**Diagnosis.** `chat_turns` RLS strictly isolates turns to `owner_id = app.actor`, which is right for conversation privacy. To support a tenant- and dataset-scoped admin queue without weakening `chat_turns`, we needed a separate `feedback_reviews` table governed by PostgreSQL RLS checking active admin status and live dataset access group (`staff` vs `finance`), anchored to the most restrictive cited source.

**Decision.**
- Added migration [0009_feedback_review.py](../backend/alembic/versions/0009_feedback_review.py) adding `chat_turns.feedback_category`/`feedback_correction` and RLS-protected `feedback_reviews` (`SELECT`/`INSERT`/`UPDATE` only, no `DELETE` grant, `ON DELETE CASCADE` on `message_id` for owner deletion hygiene).
- Extended [conversations.py](../backend/app/api/conversations.py) with the 5 required categories, `correction`, `safe_text()` PII/instruction rejection, most-restrictive source dataset anchoring (`finance` over `staff`), and backward-compatible history serialization.
- Added [api/feedback.py](../backend/app/api/feedback.py) enforcing tenant isolation, dataset matching (`403`), deleted/changed source blocks (`409`), `rights_confirmed: true`, safety/poisoning checks, exact/near-duplicate reserved overlap checks (`422`), duplicate Studio draft checks (`422`), pending-only insertion, local `provenance` (stripped from exported `snapshot.json` in [dataset_split.py](../backend/app/services/dataset_split.py) and [studio.py](../backend/app/services/studio.py)) and immutable audit actions (`feedback.convert`, `feedback.dismiss`, `feedback.reject_unsafe`).
- Updated [chat.tsx](../frontend/app/chat.tsx), [studio.tsx](../frontend/app/studio.tsx), [client.ts](../frontend/app/client.ts) and [route.ts](../frontend/app/api/%5B...path%5D/route.ts).

**Verification.**
- `ruff check .` and `ruff format --check .` passed (165 files); default `pytest -q` passed **300 passed, 33 skipped in 3.22s**; `frontend run check && build` passed.
- Initial `ESG_TEST_POSTGRES=1` run verified migration `0009` + zero drift (`alembic check`) and **34/34** existing conversation/Studio/split/pipeline tests; fixed module-scoped fixture deduplication and reservation sharing in [test_feedback_review.py](../backend/tests/test_feedback_review.py), after which **6/6 passed in 16.05s**.
- Isolated Chrome E2E (`workspace.mjs` on ports `8198`/`3198`, live preview untouched) verified thumbs-down form → category/reason/correction → Studio **Feedback** queue → mobile `390px` layout → dismiss (**`CHROME_E2E_9A_PASSED` in `1m12s`**).

**Limits.** Persistent local installations require `uv run --locked alembic upgrade head` for migration `0009`. Converted drafts still require explicit human approval, rights confirmation and evaluation gates before any training or release. No training ran.

## Priority 9B — Administrator analytics dashboard

**Issue.** The dashboard previously showed only personal chat counts (`GET /api/overview`), lacking tenant-wide daily usage trends, active user counts, generator vs deterministic ratios, median/p95 latency, training progress/failure/recovery history, feedback distribution, ingestion failures, date filtering and pagination — while `chat_turns` RLS rightly blocks admins from reading users' raw conversations.

**Diagnosis.** We needed tenant-wide operational visibility **without** weakening `chat_turns` privacy RLS or introducing `SECURITY DEFINER` bypasses.

**Decision.**
- Added migration [0010_admin_analytics.py](../backend/alembic/versions/0010_admin_analytics.py) creating `chat_usage_events` with **scalar-only telemetry** (zero prompt/answer/source text), `implicit_returning: False` (matching `AuditEvent` so analysts can `INSERT` without `SELECT` privileges!), self-insert RLS and admin-only select RLS, plus a scalar backfill from existing `chat_turns`.
- Added [api/analytics.py](../backend/app/api/analytics.py) (`GET /api/analytics/admin`) using SQL aggregation (`percentile_cont(0.5/0.95)`, `COUNT(DISTINCT user_id)`, UTC `day` grouping), strict `visible_datasets`/`visible_files` scoping so non-finance admins never see finance ingestion failures or training runs, date-range validation (`<= 366` days), pagination for training runs and ingestion failures, and transparent illustrative cost assumptions from [SCALING.md](../SCALING.md).
- Built responsive zero-dependency [analytics.tsx](../frontend/app/analytics.tsx) mounted exclusively for admins in [page.tsx](../frontend/app/page.tsx) and allowlisted in [route.ts](../frontend/app/api/%5B...path%5D/route.ts).

**Bugs caught during PostgreSQL testing.**
- `INSERT INTO chat_usage_events ... RETURNING created_at` failed RLS for non-admin users because `usage_admin_select` blocks analyst reads; adding `{"implicit_returning": False}` on `ChatUsageEvent` resolved it while preserving strict read isolation.
- Two separate `func.coalesce(FeedbackReview.category, "uncategorized")` objects produced distinct bound parameters `$1`/`$2`, causing PostgreSQL `GroupingError`; reusing one expression resolved it.

**Verification.**
- `ruff check .` and `ruff format --check .` passed (168 files); default `pytest -q` passed **300 passed, 34 skipped in 2.56s**; `frontend run check && build` passed.
- `ESG_TEST_POSTGRES=1` (migration `0010` + zero drift via `alembic check`) passed **21 passed, 2 skipped in 21.54s** across [test_admin_analytics.py](../backend/tests/test_admin_analytics.py), `test_feedback_review.py`, `test_conversations.py` and `test_postgres.py`.
- Isolated Chrome E2E (`workspace.mjs` on ports `8198`/`3198`, live preview untouched) verified admin **Organization analytics**, trend/distribution panels and zero exposure to `contoso.analyst` (**`CHROME_E2E_9B_PASSED` in `1m12s`**).

**Limits.** Apply `uv run --locked alembic upgrade head` on existing persistent installations for revision `0010`. Standalone stateless `/api/chat` requests are not yet recorded into `chat_usage_events`. Costs remain illustrative planning estimates, not billed spend.

## Final evidence-based assignment readiness audit — 24 December 2026

- **Scope:** Verified original DOCX (`c710f845...435a`) and ZIP (`1baa39ed...238c`, 9/9 members) from Downloads against the full codebase after Priorities 7–9B. Full report: [final_submission_audit.md](final_submission_audit.md).
- **Defects found and fixed:** (1) Stateless `POST /api/chat` did not record `ChatUsageEvent`; split `run_chat()` + `record_usage()` in [chat.py](../backend/app/api/chat.py) and reused in [conversations.py](../backend/app/api/conversations.py) with no double-counting. (2) Removed stale starter-password text and outdated migration counts (`0008`) from [SECURITY.md](../SECURITY.md), removed stale "no customer weights enter serving" wording from [ARCHITECTURE.md](../ARCHITECTURE.md), and synchronized [README.md](../README.md), [TRAINING.md](../TRAINING.md), [assignment_compliance_matrix.md](assignment_compliance_matrix.md), [submission_checklist.md](submission_checklist.md) and [final_project_report.md](final_project_report.md).
- **Measured verification:** Ruff `168` files clean; default pytest `300 passed, 34 skipped in 2.76s`; full offline Postgres/BGE/MPS `333 passed, 1 skipped in 96.70s` (pre-telemetry fix); post-fix Postgres `test_admin_analytics` + `test_conversations` `6 passed in 2.66s` and `test_tenant_adapters` + `test_grounding` + `test_facts` `50 passed in 10.96s`; isolated Chrome E2E `CHROME_E2E_9B_PASSED` (`1m12s`); `frontend check && build` clean; `49` OpenAPI 3.1.0 paths; `4 notebooks checked OK`; `uv.lock` valid (`72` pkgs); `0` tracked secrets/private files.
- **Unresolved honest gaps:** Persistent local DB is at `0008` (needs `uv run --locked alembic upgrade head` for `0009–0010`). Live CVE scans unavailable offline (`pip-audit` missing, `npm audit` `ENOTFOUND`). Independent human grades (`0/100`, `0/36`), `AI_USAGE.md` human sign-off, production infra gaps and private artifact delivery remain open. No training, publishing, uploading or Git commits performed.

## Post-Antigravity integration review

The §3.4 D comparison originally used manual reservations alone. Frozen test examples now join all arms under the same digest, with file checksum and reference evidence checks on positive cases. The export had excluded test rows but still contained file names, record identifiers and warnings from all splits. Detailed metadata now stays in the local registry. The preview estimates only the selected training rows. Tenant advisory locks serialize quota checks, and cancellation cannot reset the rolling creation count. Shared parent configuration and weight digests are checked separately. Resume reports claiming a registered checkpoint must match its step and digest when available.

The dashboard previously inferred generation from accepted answers. It now counts generated drafts even when verification falls back to excerpts. An integration test reproduced a failed telemetry insert when access was revoked mid-inference. A conditional insert now checks the live account in the same SQL statement. The review queue withholds stale content and plain positive ratings no longer leave an obsolete issue pending. Dates use an inclusive 366-day limit.

The public dependency scan flagged Accelerate and Transformers in the optional inference group. A scratch environment exposed a change in the Transformers 5 chat template return type. Explicit tensor or token list output restored inference and length checks. The revised lock passed [advisory checks](../SECURITY.md#dependency-review) and the same integration suite. The hosted training environment remains separate.

Final results were 300 default passes with 35 skips, 334 offline integration passes with one browser skip and a separate passing Chrome workflow. Ruff, TypeScript, production build, four static notebook checks, 49 OpenAPI paths and schema revision 0010 were verified. The [paired runs and 36 drafts](evaluation.md#post-integration-regression) show unchanged headline scores. No model was trained or promoted. Independent review, a fresh authorized shared-parent trial and private delivery remain open.

## Priority 11 — Generator root-cause forensics & SFT V3 offline prep

**Issue.** After the Codex integration review and ML dependency upgrade, generator quality remained the primary weakness (`0/8` Base, `2/8` V1, `0/8` V2 strict supported; `0/4` dual-record across all arms) while the deterministic 50-question API benchmark had `0` generator calls.

**Diagnosis.** Aggregate-only inspection of the training packs and both 3-way evaluation artifacts (`comparison-20261224-053245` and `challenge-20261224-065857`) exposed four root causes (full tables in [sft_v3_readiness.md](sft_v3_readiness.md)):
1. **Severe SFT V2 under-training:** `297` train rows at `BATCH=2`, `ACCUM=4`, `epochs=1`, `lr=2e-5` executed only **`38` updates** from Stage A CPT. On the 12-case challenge panel, V2 matched Base word-for-word on **`11/12` cases** (`mean Jaccard 0.972`) with `12/12` zero citation tags (`2/18` identical, `0.637` Jaccard, `16/18` zero tags on `comparison`).
2. **SFT V1 multi-record tag omission:** V1 had `3` `cross_document` rows (`0.14%`) and `1,524` trailing-only multi-sentence targets. On `challenge` `dual` (`n=4`), V1 copied exact evidence on **`3/4`** (`repair_only=3/4`) and failed strictly due to missing tags.
3. **Zero V1 abstention signal:** V1 contained `0/2,077` literal `NOT_FOUND` rows, causing `4/4` (`challenge`) and `6/6` (`comparison`) negative prompts to assert cited claims (all blocked by `verify_answer()`, `0` guard accepts).
4. **Verifier noise & newline formatting in V2:** `9/184` V2 train prose rows failed `verify_answer()`, and `50` targets contained `\n` delimiters rather than single-space prose. Reference controls passed **`12/12`** and **`8/8`**.

**Decision & implementation.**
- Created [sft_v3.py](../ml/data_preparation/sft_v3.py) and built candidate `5ea3e98bcd679b27` (`SHA-256: 2a74490013aee6b428b219cab43e0d43195f2ae709a695fd0a336d650fe59cf1`) offline: `321` train / `46` val, `79` balanced `cross_document` (`[S1]:38 / [S2]:41`), `24` verified `NOT_FOUND` (`12` 1-source / `12` 2-source zero-overlap distractor; `4`/`4` val), single-space inline per-sentence tags (`0` `\n`, `0` trailing-only), **`208/208`** train & **`29/29`** val prose passing both `verify_grounded_draft()` and `verify_answer()` (`23` noisy train rows dropped: `14` `ambiguous_citation`, `9` `missing_requested_detail`), pinned against all `4` frozen evaluation sets (`98` questions).
- Generated `03_sft_v3.ipynb` with `BATCH=1`, `ACCUM=4`, `effective_batch=4`, `epochs=3`, `LR=5e-5` (**`241` updates**, `25` warmup — matching V1's `260`-update convergence zone), per-task validation loss grouping, `RUN_TRAINING = False`, and empty outputs. Kept Colab training library pins unchanged from V1/V2 (`transformers==4.57.6`, `peft==0.18.1`, `accelerate==1.12.0`, `bitsandbytes==0.48.2`) for a clean controlled experiment.

**Bugs caught during offline verification.**
- `03_supervised_finetuning.ipynb` uses `train` (not `train_seqs`) and `random.Random` (not `Random`), followed immediately by `random.Random(SEED).shuffle(order)` which would have destroyed epoch boundaries. Fixed the replacement and added a hard failure check if any notebook replacement fails to match.
- Emitting both 1-source and 2-source `NOT_FOUND` for the same `negative` question triggered `verify()`'s unique-question guard. Switched to alternating 1-source (`even`) and 2-source zero-overlap distractor (`odd`) rows, keeping every question unique while covering both retrieval shapes.

**Verification.** `ruff check .` and `ruff format --check .` clean (`172` files); default `pytest -q` **`309 passed, 34 skipped in 2.65s`**; static checks **`5/5 notebooks OK`** (`ml/notebooks/*.ipynb` + `data/training/5ea3e98bcd679b27/03_sft_v3.ipynb`); notebook `read_pack()` passed directly on `esg_sft.zip`; two independent builds produced identical `version` and `SHA-256`.

## Priority 12 (Run A) — SFT V3 Colab T4 measurement & gate rejection

**Measured training.** Authorized free Tesla T4 (`esg-sft-v3-20261224-073212.zip`, `SHA-256: 81c0a479...3464`, `resume (2).pt`: `33e1a8b2...dee0`) finished `241` updates in **`419.1s`** (`peak 2.2 GiB`, `mean_training_loss: 0.2394`), cutting validation loss **`0.5745 → 0.1204`** (`guidance: 0.306 → 0.018`, `cross_document: 0.302 → 0.010`, `near_match: 6.447 → 1.790`, `behavior: 3.855 → 3.869`).

**Measured 4-way evaluation (`sft-v3-eval-20261224-074243`, offline MPS).**
- `comparison` (`n=18`, `reference_controls: 12/12`): `indirect` **`6/6`** raw/guarded/labels (V1 `1/6`, V2 `0/6`), `two_records` `0/6` raw (`4/6` labels), `near_match` **`0/6`** abstained / **`4/6` guard leaks**, median `0.768s`.
- `challenge` (`n=12`, `reference_controls: 8/8`): `single` **`4/4`** raw/guarded/labels (V1 `2/4`, V2 `0/4`), `dual` `0/4` raw (`3/4` `repair_only`, `1/4` labels), `negative` **`0/4`** abstained / **`1/4` guard leak**, median `0.702s`.

**Diagnosis.** Convergence-matched training validated our V2 under-training hypothesis (single-record accuracy hit **`10/10`**), but **token-weighted loss** (`loss * (n / targets)`) starved 3-token `NOT_FOUND` rows (`24/1,370 = 1.8%` of validation tokens vs **`87.8%`** for `guidance` + `cross_document`). Sharper verbatim copying caused `5/10` negative prompts to emit verbatim `[S2]` claims that bypassed `verify_answer()`.

**Decision.** **Do not promote SFT V3.** Release gate worked as designed. Optional future SFT V4 should use equal **per-example loss weighting** and broader abstention data. Full tables in [sft_v3_readiness.md](sft_v3_readiness.md).

## Priority 12 (Run A2) — Controlled SFT V4 A/B ablation (equal per-example loss)

**Change.** [sft_v4.py](../ml/data_preparation/sft_v4.py) generated `03_sft_v4.ipynb` with one isolated change from V3: `weighted = loss / len(group)` (equal per-example weighting) plus an 8-row `near_match` diagnostic check. Identical pack (`5ea3e98bcd679b27`), CPT parent, seed (`42`), schedule (`241` updates, `lr=5e-5`, `3` epochs).

**Measured T4 run & 5-way evaluation (`sft-v4-eval-20261224-081522`).**
- `esg-sft-v4-20261224-080415.zip` (`SHA-256: 6b88e462...aec37`), `444.9s`, peak `2.2 GiB`. Val loss: `0.5745 → 0.1204 (V3) → 0.0752 (V4)` (`near_match: 1.790 → 0.155`, `scope: 0.216 → 0.004`, `lookup: 0.115 → 0.039`, `after_samples: 5/6` exact incl. `NOT_FOUND`).
- `comparison` (`n=18`, `ref: 12/12`): `indirect` **`6/6`**, `two_records` `0/6` raw / **`5/6` labels**, `near_match` **`3/6` cited / `2/6` leaks** (vs `6/6` cited / `4/6` leaks in V3), median `0.925s`.
- `challenge` (`n=12`, `ref: 8/8`): `single` **`4/4`**, `dual` `0/4` raw / `3/4` `repair_only` / `1/4` labels, `negative` `4/4` cited / **`1/4` leak**, median `0.705s`.

**Conclusion.** Equal weighting fixed gradient starvation (11.5× `near_match` loss drop, leaks halved on `comparison`). Because `0/10` unseen negatives emitted `NOT_FOUND` despite `0.155` validation loss, the remaining gap is **negative data diversity** (`24` unique train `EXTRA` pairs), not loss weighting or under-training. **Do not promote V4.**

## Priority 12 (Run B) — Hosted `shared_sft` tenant notebook & export digest fix

**Issue caught pre-upload.** Downloading `snapshot.json` via `JSON.stringify(result)` in [studio.tsx](../frontend/app/studio.tsx) converted Python float `avg_question_chars: 54.0` to `54`, changing the SHA-256 digest (`7bb3d7f5...` → `d99b1717...`) and triggering `04_tenant_adapter.ipynb`'s integrity check before training.

**Fix.** Updated `mutate()` in [studio.tsx](../frontend/app/studio.tsx) so `/export` saves raw server response bytes (`await res.blob()`), preserving canonical Python JSON serialization byte-for-byte. Verified with `tsc --noEmit`.

**Verified hosted T4 execution.** Authorized run of `04_tenant_adapter.ipynb` (`7276eb7e...20bd`) with `parent_adapter_id: "shared_sft"` (`a5582a97...a2410`) on synthetic Contoso `staff` auto-split (`run_id: dd157eae-5643-4c39-86c0-87136d1a85e7`, `8` examples, `1` epoch, `lr=2e-5`):
- `tenant-run-b-shared-sft.zip` (`e8a7f9e4...d25d`): **`18.1s`** on **T4**, peak **`2.002 GiB`** VRAM, loss **`0.1326 → 0.0754`** (`adapter_sha256: 682ecdc9...a030`, `checkpoint_sha256: a8e030ad...cdd6`, `config_sha256: a8193c80...2467d`, all checksums & parent lineage verified locally).

**Limits.** Rebuild/restart frontend preview on port `3000` to serve the updated `studio.tsx` chunk. Register the adapter in Studio for automatic comparison; cross-session hosted checkpoint resume (`RESUME` / `RESUME_SHA256`) was not re-triggered in this 8-step run (checkpoint creation at step 8 verified).
