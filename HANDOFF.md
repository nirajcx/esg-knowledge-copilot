# New chat prompt

Continue the existing ESG Knowledge Copilot in the current repository. Read AGENTS.md first, then PROGRESS.md, docs/requirements.md and docs/evaluation.md. Check git status and current files before editing. The original assignment deadline is 24 December 2026 at 5 PM IST. Prioritize by remaining time. Explain decisions to me in Hinglish. Keep repository code and docs in English.

Start with independent evaluation and release gates. The local blinded comparison tool exists, but human grades and a fresh challenge set with generator coverage are still pending. See problems_and_ans.md and docs/engineering-log.md. Keep exact arithmetic, source verification, permission rechecks, refusal and honest partial responses intact. Do not hardcode answers, train on held-out questions or relabel excerpts just to raise scores. Implement fixes and run tests, then repeat the same local paired evaluation if assets are available. Compare against the baseline and report regressions.

## Current integration status

Read the [current audit](docs/final_submission_audit.md) and the latest section of [PROGRESS.md](PROGRESS.md) before planning. The December 23 notes below are historical. The local database is now at 0010, shared SFT V2 has been measured, and tenant serving, splits, evaluation, feedback and analytics are implemented. Keep publication blocked. The next evidence gap is an authorized synthetic shared-parent notebook trial and independent grading. Never train locally.

## Historical context as of 23 December 2026
- Preserve all existing work. I own staging, commits and pushes. Do not reset, clean, stage, commit or push.
- FastAPI, PostgreSQL with migration 0005, Next.js, document ingestion, grounded chat, saved threads, feedback, dashboard and Training Studio are implemented. Check whether localhost ports 3000 and 8000 are already running. Use README.md for startup. Restore preview services after tests if previously running.
- Shared CPT and SFT ran on Colab. In the original 50-case comparison both API variants completed 3/40 answerable cases and returned 20 partial replies. All three complete answers used deterministic helpers. Valid draft labels improved without a gain in complete answers. Keep publication blocked.
- Studio supports reviewed handoff and manual result registration. Notebook 04 has only static checks. Never run any training locally, even a single step. Training requires an authorized private interactive free Colab or Kaggle GPU. Stop without a compatible GPU. Never transfer customer data, evaluation cases or confidential examples externally without explicit permission. Keep private artifacts and secrets out of Git.
- Last full suite passed 220 tests. The synthetic scaling baseline in SCALING.md covers search and overview only. SECURITY.md and AI_USAGE.md are review documents. No production readiness claim.

Use Python 3.12 and uv. After changes run uv run --locked pytest -q, uv run --locked ruff check . and uv run --locked ruff format --check . Check notebook structure and syntax without executing training. For web changes run npm run check and npm run build in frontend. With local PostgreSQL, Chrome, inference assets, a built frontend and ports 8000 and 3198 free, the full command from the root is:

    ESG_TEST_WEB=1 ESG_TEST_BGE=1 ESG_TEST_POSTGRES=1 ESG_TEST_MPS=1 uv run --offline --locked --group inference pytest -q --tb=short

Update PROGRESS.md with measured results and remaining risks. After RAG, prioritize independent evaluation gates, authorized synthetic GPU verification and recovery, candidate publishing and rollback, document lifecycle, security checks and submission review. Keep these separate from the first milestone.

## Continuation note

The developer has a second Google Colab account available for a future authorized free GPU session. This does not authorize a run or a data transfer. Check the latest RAG results in PROGRESS.md before choosing the next task.

Keep [the engineering log](docs/engineering-log.md) current after material fixes or experiments. Append the issue, diagnosis, decision, measured result and remaining limits for the final take-home report. Preserve previous baselines and keep private inputs out of the log.

Latest milestone on 23 December: see [the issue register](problems_and_ans.md) and keep it updated alongside the engineering log. The final development run completed 39/40 with no API generator calls. Keep publication blocked. Independent grades are still blank. Prioritize a fresh independent evaluation with generator coverage, tenant comparison and regression gates before release.
