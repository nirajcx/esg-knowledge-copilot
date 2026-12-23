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
