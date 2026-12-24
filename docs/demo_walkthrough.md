# Live Demo Walkthrough (10–15 Minutes)

For a shorter recording, combine the document steps and omit the dashboard tour. Keep credentials, private questions and raw grade packets off screen.

Use synthetic data and local credentials from ignored `data/demo-accounts.json`. Start with `make backend` (or `make rag` for offline BGE + MPS) and `npm --prefix frontend run dev`.

| Step | Time | Action | What to Point Out |
|---|---:|---|---|
| 1. Login | 1 min | Open `http://127.0.0.1:3000`, sign in as `northwind.admin` (from `data/demo-accounts.json`). | `esg_session` is `HttpOnly; SameSite=Strict` — invisible to `document.cookie`. |
| 2. Upload & ingestion | 1.5 min | Go to **Documents**, upload a synthetic TXT/PDF to **Staff** and a restricted memo to **Finance**. Wait for `ready`. | SHA-256 dedup, append-only versioning, masked text, worker lease processing. |
| 3. Source preview & search | 1 min | Search for a keyword, click a result, open **View text** at exact page/row. | Cleaned quote, file version, SHA-256, exact locator link (`/api/files/{id}/view`). |
| 4. Grounded Q&A & citations | 1.5 min | Open **Copilot**, ask a policy question. Expand **Answer trace**. | Separate **Sources** and **Model** dropdowns; trace shows `model_version`, `serving_mode`, `request_id`, latency, and source count. |
| 5. Deterministic calculation | 1.5 min | Ask an emissions calculation with explicit unit/region/year (e.g., electricity kWh). | Expand **Calculation details** — exact `Decimal` steps, factor row citation, zero LLM math. |
| 6. Tenant & group isolation | 1.5 min | Sign in as `northwind.analyst` (no Finance) and `contoso.admin` (other tenant). Retry Finance doc URL and `GET /api/models`. | `404` / empty results; RLS enforces isolation even below API code. |
| 7. Training Studio | 2 min | Open **Training Studio** as admin: show locked test questions, draft approval, immutable snapshot, T4 duration estimate (`LOCAL HANDOFF ONLY`). | No unattended GPU start; synthetic Colab T4 run `068f71ec...` verified step-10 restart recovery. |
| 8. Auto-evaluation & blinded grading | 1.5 min | Show candidate `auto-eval` pending record, trust badge (`self-reported import` vs `measured local`), and `BlindGrader` (`X / Y graded`). | Hidden `answer_key`/arm labels; hard vs overridable blockers (`override_kind`). |
| 9. Publish, rollback & deletion | 1.5 min | Show the controls without changing any release or deleting data. Explain **Publish** (enforces `enforce_baseline=True`), **Rollback** reason form, and **Delete version** cascade. | Atomic pointer swap, adapter cache eviction from MPS, immediate retrieval exclusion. |
| 10. Dashboard & failure handling | 1 min | Open **Dashboard**; also ask an out-of-scope / private / missing-data question in chat. | Personal RLS-scoped stats, `avg`/`p95` latency, unbilled cost estimate disclaimer, honest `not_found` / `refused`. |
