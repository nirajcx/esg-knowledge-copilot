# Continuing ESG Knowledge Copilot

Read [AGENTS.md](AGENTS.md), [current status](PROGRESS.md), [requirements](docs/requirements.md) and [evaluation](docs/evaluation.md). Check Git status before editing. Preserve local changes and leave staging, commits and pushes to the developer. The original submission deadline was 24 December 2026 at 5 PM IST.

## Working boundaries

- Use English in the repository and explain decisions to the developer in Hinglish.
- Run training only in a manually authorized interactive free Colab or Kaggle GPU session. A second Colab account is available. Availability gives no permission to upload or train.
- Keep private inputs, weights, checkpoints, review packets and raw answers out of Git. Preserve frozen inputs and review keys. Never label AI-assisted decisions as independent human grades.
- Preserve authorization, source checks, deterministic arithmetic and honest partial responses. Do not change expected labels or train on reviewed evaluation cases.

## Verification

Follow the [README](README.md#verification) and AGENTS.md. Inspect notebook structure without executing training cells. Use isolated services for browser tests if the preview is running. Restore any preview stopped for verification. After changes to answer behavior, repeat the paired application run and compare against the [latest regression](docs/evaluation.md#priority-14-verification).

Record each material decision once in the [engineering log](docs/engineering-log.md). Put new measurements in the relevant evidence document and link them from the log. Update [current status](PROGRESS.md) when priorities change. Add to the [case review](problems_and_ans.md) only for a new, distinct failure pattern.
