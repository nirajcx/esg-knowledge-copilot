# Submission evidence and delivery checklist

The [public repository](https://github.com/nirajcx/esg-knowledge-copilot) returned main revision `2f043ee` on an anonymous read during the review. That check predates this documentation update. Send the final revision and the restricted file links to the reviewers. Repository access alone does not provide private data or model weights.

## Appendix D and section 2.5

| Deliverable | Evidence | Status at review |
|---|---|---|
| Repository and history | [Source tree](https://github.com/nirajcx/esg-knowledge-copilot) | Public read verified. Confirm the delivered revision after publishing the documentation. |
| Setup | [README](../README.md#first-time-setup), [Makefile](../Makefile) | One setup command, then two service commands. |
| Architecture | [Architecture](../ARCHITECTURE.md) | Diagram, trust boundaries, alternatives and trade-offs. |
| Data model and API | [Entity diagram, requests and responses](data_model_and_api.md), [OpenAPI](openapi.json) | 49 paths. Live Swagger is available at /docs. |
| Scaling | [Benchmark driver](../load_testing/benchmark.py), [results](../SCALING.md) | Local measurements. Production targets remain unverified. |
| Security | [OWASP mappings](../SECURITY.md), [review record](submission_security_checklist.md) | Ten API and ten LLM risk entries with gaps. No certification claim. |
| Evaluation | [Results](evaluation.md), reviewer ZIP under data/evaluation | 50 questions, including the ten starter questions, exceed both thresholds of 25 and 40. Base and SFT outputs cover both application and closed-book runs. |
| Sources | [Inventory](../KNOWLEDGE_BASE.md) | Nine assignment members and 25 distinct shared source files. |
| Training | [Training](../TRAINING.md) | Before and after results, adapter configuration, time, memory and recovery. |
| Trained files and training inputs | [Manifest](artifact_delivery_manifest.md), private archive | Shared adapters and training packs plus synthetic recovery example. Base model fetched separately. Confirm rights and delivery. |
| AI assistance | [Disclosure](../AI_USAGE.md) | Developer to confirm wording and responsibility before submission. |
| Limitations and plan | [Project report](final_project_report.md), [capacity plan](../SCALING.md#capacity-plan) | Local demo scope, measured gaps and next steps. |
| Optional recording | Developer reports recording complete | Attach separately and verify playback and visibility. |

## Final handoff

- [ ] Confirm the AI disclosure and third-party redistribution permissions for data and adapters.
- [ ] Publish the reviewed documentation and check links in the revision actually sent.
- [ ] Share the report, recorded walkthrough and approved reviewer archive. Grant access to intended reviewers only for artifacts. Test downloads and the archive checksums from a receiving account.
- [ ] Inspect the recording for credentials, private tabs and confidential material. Keep raw grades, customer uploads, evaluation packs, weights and the video out of the public tree.

## Separate production decision

A wider model release needs a fresh independently graded panel, review of the remaining Studio cases and a validated operational environment. The [verification record](final_submission_audit.md) and [coverage matrix](assignment_compliance_matrix.md) distinguish these tasks from assignment delivery.
