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
