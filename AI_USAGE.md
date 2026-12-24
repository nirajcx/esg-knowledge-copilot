# AI usage and engineering decisions

I was the primary decision-maker for this project. I set the priorities, chose which experiments to run and decided what to keep, revise or defer for the submission. I used OpenAI Codex and Gemini in Antigravity to generate the implementation code across the application, training pipeline and evaluation tooling. I also delegated repetitive work such as writing test fixtures, comparing run outputs and drafting documentation.

## How I directed the work

I used the assignment and its reference files as acceptance criteria. For example, I wanted users to be able to trace an emissions figure back to its inputs. I tested the calculation in the browser, checked the result against the supplied records and asked for a correction when the live behavior differed from the evaluation. I also prioritized checkpoint recovery over further tuning once the remaining question was whether training could continue after a runtime restart.

| Contributor | Responsibilities |
|---|---|
| My role | Set scope and priorities, ran the interactive Colab sessions, collected logs and artifacts, tested the dashboard, uploads, Copilot and Studio handoff, graded responses and recorded the walkthrough. |
| OpenAI Codex | Generated and revised backend and frontend code, training notebooks, evaluation scripts, regression tests, API documentation and the report. Assisted with reviewing changes against the brief, debugging failures and checking artifacts. |
| Gemini in Antigravity | Generated changes for Training Studio, dataset splitting, adapter serving, evaluation jobs, releases, feedback, analytics, retrieval and answer checks. Assisted with prompt experiments and documentation. |

## Generated code reviewed or changed

I used the running application and training outputs for hands-on checks. I used AI-assisted code inspection and automated regression tests to investigate failures. The examples below identify the affected code and explain why the final behavior was retained.

- **A live calculation exposed a missing assumption.** I asked for Pune electricity emissions without a country. The UI requested a region even though the regression had passed. The [evaluation runner](ml/evaluation/application.py) supplied IN and the workbook lacked a region field. I requested a fix. After the records were checked, the local Contoso demo received a tenant-specific default through the existing [calculator](backend/app/services/calculations.py) configuration. The original request then returned 441.59 tCO2e with three citations. Other tenants still require their own region evidence. See [calculator behavior](docs/grounded_chat.md).
- **A higher score was rejected.** A proposed [chat fallback](backend/app/api/chat.py) change counted incomplete excerpts as full answers. The development score rose to 25/30, but two PostgreSQL regression checks failed. The change was reverted and the reported score remained 23/30. See [evaluation](docs/evaluation.md) and the [engineering log](docs/engineering-log.md).
- **Training was checked against its artifacts.** The first shared-parent run completed in eight updates, before the checkpoint boundary. I ran a longer synthetic test across two sessions. The [tenant notebook](ml/notebooks/04_tenant_adapter.ipynb) and [recovery record](TRAINING.md#shared-parent-recovery) document the checkpoint, parent identity and preserved losses.
- **The deployment decision used separate measurements.** I kept V4 experimental because its [evaluation](docs/evaluation.md) exposed failures on unseen questions despite lower validation loss. The paired application regression made zero generator calls and cannot be used to claim model accuracy.

## Evaluation and limits of review

Codex reviewed 104 development cards with prior project knowledge. I separately graded the same 104 cards with model labels hidden. The [developer grades](docs/evaluation.md#developer-human-review) and [AI-assisted grades](docs/evaluation.md#priority-5--ai-assisted-development-review) are distinct. Neither is independent human evaluation. The 60-case benchmark-v2 panel was AI-authored and synthetic. Browser fixtures test workflows using synthetic reports. Studio drafts use templates and source excerpts.

Automated coverage and my manual checks sample behavior. They do not establish a line-by-line human audit, production security or independent validation. I retain responsibility for explaining the submitted work and for reviewing which artifacts may be shared.
