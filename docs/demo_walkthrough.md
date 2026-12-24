# Live Demo Walkthrough (10–15 Minutes)

For the assignment recording, use the [5½-minute script](video_narration.md). Keep credentials, private questions and raw grade packets off screen.

Use synthetic data and local credentials from ignored `data/demo-accounts.json`. Start with `make backend` (or `make rag` for offline BGE + MPS) and `npm --prefix frontend run dev`.

| Step | Time | Action | What to Point Out |
|---|---:|---|---|
| 1. Login | 1 min | Sign in off camera using the local admin account. | `esg_session` is `HttpOnly; SameSite=Strict` — invisible to `document.cookie`. |
| 2. Upload & ingestion | 1.5 min | Go to **Documents**, upload a synthetic TXT/PDF to **Staff** and a restricted memo to **Finance**. Wait for `ready`. | SHA-256 dedup, append-only versioning, masked text, worker lease processing. |
| 3. Source preview & search | 1 min | Search for a keyword, click a result, open **View text** at exact page/row. | Cleaned quote, file version, SHA-256, exact locator link (`/api/files/{id}/view`). |
| 4. Grounded Q&A & citations | 1.5 min | Open **Copilot**, ask a policy question. Expand **Answer trace**. | Separate **Sources** and **Model** dropdowns; trace shows `model_version`, `serving_mode`, `request_id`, latency, and source count. |
| 5. Deterministic calculation | 1.5 min | Ask an emissions calculation with explicit unit/region/year (e.g., electricity kWh). | Expand **Calculation details** — exact `Decimal` steps, factor row citation, zero LLM math. |
| 6. Tenant & group isolation | 1.5 min | Sign in as `northwind.analyst` (no Finance) and `contoso.admin` (other tenant). Retry Finance doc URL and `GET /api/models`. | `404` / empty results; RLS enforces isolation even below API code. |
| 7. Training Studio | 2 min | Open **Training Studio** as admin: show locked test questions, draft approval, immutable snapshot, T4 duration estimate (`LOCAL HANDOFF ONLY`). | No unattended GPU start; synthetic Colab T4 runs verified step-10 restart recovery on both `fresh_base` (`068f71ec...`) and `shared_sft` (`d0c796d2...`, `12/12`, `38.59 s`, `2.002 GiB`). |
| 8. Auto-evaluation & blinded grading | 1.5 min | Show candidate `auto-eval` pending record, trust badge (`self-reported import` vs `measured local`), and `BlindGrader` (`X / Y graded`). | Hidden `answer_key`/arm labels; hard vs overridable blockers (`override_kind`). |
| 9. Publish, rollback & deletion | 1.5 min | Show the controls without changing any release or deleting data. Explain **Publish** (enforces `enforce_baseline=True`), **Rollback** reason form, and **Delete version** cascade. | Atomic pointer swap, adapter cache eviction from MPS, immediate retrieval exclusion. |
| 10. Dashboard & failure handling | 1 min | Open **Dashboard**; also ask an out-of-scope / private / missing-data question in chat. | Personal/admin RLS-scoped stats, `avg`/`p95` latency, unbilled cost estimate disclaimer, honest `not_found` / `refused`. |

## Concise Interview Talking Points (2 Minutes, After Demo)

1. **Architecture separation:** Highlight the three independent gates—RBAC/RLS authorization, exact `Decimal` calculator (`prec=80`, `ROUND_HALF_UP`), and fail-closed per-sentence evidence verifier.
2. **Application vs generator accuracy (honest distinction):** Quote exact numbers—50-case API is `48/50` statuses (`0` gen calls); `benchmark-v2` dev app reached **`23/30`** (`25/25` links, one served SFT V1 reply), while the zero-training `FORMAT_LINE` ablation moved **raw** `SFT V4` from **`7/16 → 13/16`** (`multi_doc 1/8 → 8/8`, `NOT_FOUND 3/10 → 10/10`, `0/10` guard leaks).
3. **Engineering rigor & rejected experiments:** Mention (a) reverting single-clause fallback auto-promotion (`25/30 → 23/30`) because it broke `test_postgres.py` invariants, (b) rejecting prompt variants that altered `SYSTEM` or broke `multi_doc`/`NOT_FOUND`, and (c) discovering `_ENTITY_MODIFIER` via `P12` cross-entity leakage (`0/40` leaks after fix).
4. **Limitations.** Explain the historical V4 holdout error, deferred independent grading and the dashboard bottleneck. Keep the candidate unpublished.

## Five-minute submission recording

Full word-for-word English narration script with exact screen actions and transitions: [video_narration.md](video_narration.md). Start signed in, use synthetic documents only, and keep credentials, private test cases, notifications, and personal tabs off screen.
