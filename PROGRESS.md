# Project status · 24 December 2026

The local demo is working. The shared and tenant training experiments are complete for this submission. **No experimental adapter is approved for release.** The remaining work depends on whether the goal is a hiring-team handoff or a model release.

## What to do next

| Goal | Next decision | Evidence |
|---|---|---|
| Submit the prototype | Review AI-assisted changes, confirm redistribution rights and arrange private access. | [Submission checklist](docs/submission_checklist.md) |
| Assess candidate quality | The [developer review](docs/evaluation.md#developer-human-review) is complete. Use the frozen development cases for further tuning. Independent grading is deferred because no reviewer is available. | [Evaluation protocol](docs/evaluation.md#priority-5--offline-human-review) |
| Improve generation | Investigate missing evidence and incomplete two-record answers on development cases. | [Error analysis](docs/evaluation.md#guard-replay) |
| Verify recovery | Use a new synthetic shared-parent run long enough to resume after update ten. | [Notebook 04 checklist](docs/colab_tenant_checklist.md) |
| Assess deployment | Profile lexical indexing and test sustained mixed traffic in an authorized environment. | [Capacity plan](SCALING.md#capacity-plan) |

## Where to find the evidence

- [Final report](docs/final_project_report.md) explains the design and results.
- [Assignment matrix](docs/assignment_compliance_matrix.md) maps each requirement to code, tests and limits.
- [Verification audit](docs/final_submission_audit.md) records the latest checks, including a clean setup.
- [Engineering log](docs/engineering-log.md) traces the technical decisions from ingestion through the guard and search updates.
- [Case review](problems_and_ans.md) explains the sixteen cases that remained after the 24-answer milestone.

## Benchmark v2

The [60-case synthetic benchmark](docs/evaluation.md#benchmark-v2--fresh-60-case-synthetic-split--dev-baseline-24-december-2026) is complete. Both tracks used the holdout once. The application matched 11/30 expected statuses on that split. Five of seven multi-document statuses matched through extraction. No model draft was served. The V4 generator guard accepted one unsupported negative. Promotion remains blocked.

Use development cases for further fixes. Reserve a new, separate panel for the next blind comparison. See the [audit](docs/final_submission_audit.md) for checks and the [load measurements](SCALING.md) for local performance limits.

### Development progress after the holdout

The application still matched 23/30 statuses and served one model reply. On the V4 development panel, ordering evidence before generation restored reversed-input raw support from 5/16 to 13/16. Normal-order support remained 13/16. Seven of eight multi-document drafts passed verification. Two of five single-document questions received false abstentions.

See the [ordering experiment](docs/evaluation.md#h-canonical-evidence-ordering--order-invariance-controls-24-december-2026--holdout-not-accessed). Investigate false abstentions and tied evidence scores on development cases. Keep release blocked until a fresh comparison and independent review.
