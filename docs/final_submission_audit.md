# Final Evidence-Based Assignment Readiness Audit

**Date:** 24 December 2026<br>
**Basis:** Original brief `PS_Assignment_Enterprise_Domain_Foundation_Model_Knowledge_Copilot.docx` (`SHA-256: c710f845970a516bdf9d4ff30f9525256b9799e7b20c1b92627853c4ad0e435a`) and `PS_Assignment_Ref_Files.zip` (`SHA-256: 1baa39edc9666f94c449ef0d2a9cd8b17713ca36054b8d04b23ac71200a2238c`, all 9 members verified), compared against working tree after Priorities 7, 8A, 8B, 9A and 9B.<br>
**Operating constraints honored:** Zero training executed, zero models published, zero files uploaded externally, zero Git staging/commits/pushes.

---

## Integration review

The original DOCX and ZIP checksums matched. All nine extracted starter files matched the archive. The prototype is suitable for a supervised local demonstration. A release or customer training improvement claim still requires stronger evidence.

- [Studio](training_studio.md#integration-review) now excludes private split details from training handoffs, calculates estimates on the selected training rows and checks parent configuration and checkpoint lineage.
- [Evaluation](evaluation.md#post-integration-regression) now includes frozen automatic test rows alongside manual reservations. The 50-case API regression and 36-draft model comparison remain separate.
- [Dependency review](../SECURITY.md#dependency-review) covers updated local inference libraries and remaining hosted-environment risks. The revised notebook has only static verification.
- The original assignment requests comparison results and private delivery of permitted training materials. Independent human grading is an internal release safeguard. Hosted production capacity and uptime are design targets. A recording is optional.

## 1. Requirement-by-Requirement Coverage

Status legend: **Verified locally** (implemented & tested with real measured evidence), **Partial** (working local implementation with explicit production/hosted/human gap), **Deferred (optional)** (explicitly §3.11 optional).

| Brief Section & Weight | Requirement Summary | Status | Key Evidence & Honest Boundaries |
|---|---|---|---|
| **§§2.1, 3.2–3.3** Shared domain model | Fine-tune open model (`1–4B` params) with LoRA on ESG docs + QA pairs; report time, GPU, cost & before/after | **Hosted training, locally evaluated** | `Qwen/Qwen2.5-1.5B-Instruct` (`989aa798...306`), 4-bit NF4 LoRA (`r=8`, `alpha=16`, `1,089,536` params). Stage A CPT (`146` updates, ppl `13.3984 → 12.3660`), SFT v1 (`260` updates, loss `1.3815 → 0.5661`), SFT v2 (`38` updates, `0.5699 → 0.4688`), **SFT v3** (`241` updates, `419.1s`, `0.5745 → 0.1204`, `10/10` single-record, `5/10` leaks), **SFT v4** equal per-example (`241` updates, `444.9s`, `0.5745 → 0.0752`, `near_match` loss `0.155`, `10/10` single-record, `3/10` leaks). Free Colab T4 billing = unmeasured. V3/V4 blocked from promotion. |
| **§3.4 A** Upload & prepare data (15% with B) | PDF/DOCX/XLSX/CSV/TXT/MD, clean/mask, versioned dedup, warnings, immediate retrieval | **Verified locally** | 7 starter files → 87 passages (`Finance` restricted; 2 ref files reserved). `text_cleaner.py` redacts emails/phones/secrets and drops planted instructions (`Vendor_Guidelines.pdf` p.2). DOCX relies on explicit page breaks; OCR/antivirus/arbitrary layouts remain limited. |
| **§3.4 B** Training examples | Auto-drafts + CSV/JSONL import, source-grounded validation, negative/missing/clarification examples, review/edit/delete, leak-free split | **Partial** (behavior targets stay local) | Priority 8A [dataset_split.py](../backend/app/services/dataset_split.py): deterministic SHA-256-seeded grouped `train`/`validation`/`test` split, Union-Find clustering (`file:<filename>`, near-dup Jaccard w/ plural normalization, shared quotes `>=20` chars), fail-closed isolation self-check, `negative`/`missing_info`/`clarification` validation, `reserved_summary` preservation, and `insufficient` blocking (`409`). Behavior rows stay local because `04_tenant_adapter.ipynb` requires `answer in quote`. |
| **§3.4 C** Training pipeline (15%) | Presets, quotas, size/token/time/VRAM estimates, durable progress/failures/recovery, checkpoint lineage, parent adapter option | **Verified on Colab T4 (manual handoff)** | Priority 8B [training_pipeline.py](../backend/app/services/training_pipeline.py): quotas (`1`/ds, `2`/tenant, `10`/day, `100` ex, `200` steps, `<=1,024` est. tok), heuristic estimates + assumptions, `POST /runs/{id}/failure`, verified parent registry (`fresh_base`, `shared_sft`, `shared_cpt`), `manifest.json` lineage. Synthetic `fresh_base` T4 run (`068f71ec...`) verified restart recovery (`step 10 → 11–12`). **Updated `04_tenant_adapter.ipynb` (`7276eb7e...20bd`) verified live on Colab T4** with `parent_adapter_id: shared_sft` (`dd157eae...`, `18.1s`, `2.002 GiB`, loss `0.1326 → 0.0754`, Studio `Lineage Intact` + `4/4` local comparison completed). Fixed JS `54.0 → 54` `/export` digest bug via raw `res.blob()`. Cross-session resume on revised NB04 not separately re-run. |
| **§3.4 D & §3.10** Test & compare (15%) | `>=40` test questions, base vs baseline vs candidate, category scoring, leakage checks, quality gate, blinded review | **Partial (human grades pending)** | 50-case API regression (`39/40` ans, `48/50` status, `40/40` links, **`0` generator calls** — routing/extraction only!). Priority 7 labeled Studio reservations + per-category checks + hard leakage/negative failures + `auto_local` precedence; live Studio `4/4` comparison (`2` manual + `2` auto-test) completed on `dd157eae-...`. Frozen **5-way generator evaluation** across `comparison` (`n=18`) & `challenge` (`n=12`): single-record strict grounded `0/10` Base, `3/10` V1, `0/10` V2, **`10/10` V3**, **`10/10` V4**; two-record raw `0/10` all arms (`V4` `5/6` `two_records` labels); negative guard leaks `0/10` Base/V1/V2, `5/10` V3, `3/10` V4 (both blocked — see [sft_v3_readiness.md](sft_v3_readiness.md)). Independent human grades remain pending. |
| **§3.4 E & H** Self-service Studio & Registry (10%) | Version registry, publish, rollback, retire, audit trail, real tenant LoRA serving | **Verified locally** (manual GPU step) | [releases.py](../backend/app/services/releases.py), [adapter_store.py](../backend/app/services/adapter_store.py), [adapters.py](../ml/inference/adapters.py): immutable `0700`/`0600` SHA-256 store, bounded LRU single-lock multi-adapter MPS serving, `enforce_baseline=True`, `override_kind`, cache eviction on rollback/retire/delete, honest `serving_mode`/`fallback_reason`. Real offline MPS switching verified on synthetic Colab T4 adapter. |
| **§2.2 & §3.4 F** Chat with sources & feedback (15%) | Streaming, follow-ups, model selector, verified quotes/links, `Decimal` code helpers, structured feedback → review queue | **Partial** (generator accuracy limited) | [chat.py](../backend/app/api/chat.py), [conversations.py](../backend/app/api/conversations.py), [feedback.py](../backend/app/api/feedback.py), [chat.tsx](../frontend/app/chat.tsx): exact `Decimal` math, `verify_quotes()`, post-check SSE, separate Sources & Model selectors, **Answer trace**, 5 feedback categories + reason + correction, RLS-protected `feedback_reviews` queue (`0009`), poisoning/reserved/deleted-source blocks, pending-only conversion (zero auto-training). Generator multi-record citation & abstention remain weak. |
| **§3.4 G** Admin dashboard | Tenant-wide usage, daily trends, active users, status dist, gen vs det, latency, training/failure/recovery, feedback, ingestion failures, cost | **Partial** (limited trace and cost estimates) | Priority 9B [analytics.py](../backend/app/api/analytics.py) + [analytics.tsx](../frontend/app/analytics.tsx) + migration `0010` (`chat_usage_events` scalar-only telemetry, `implicit_returning=False`, admin-read RLS). Audit fixed missing telemetry on standalone `POST /api/chat`. Date filters, pagination, empty states, zero raw text exposed, illustrative `$0.41 / 1k` midpoint cost assumptions. |
| **§2.3 & §3.6** Scale (15%) | 1k tenants, 50k users, 1M docs, 1M QPD, 200 peak QPS, `<2s` TTFB, `<10s` p95, `99.9%` uptime + load test | **Partial (design + local load test)** | [SCALING.md](../SCALING.md) + `load_testing/benchmark.py` (`192/192` passed, 0 failures; search p95 `148.5 ms` at 1,500 rows / 4 clients; overview p95 `56.4 ms`). Per-query lexical index rebuild is the first bottleneck. Sustained multi-tenant HTTP/GPU load tests remain production work. |
| **§2.4** Security (10%) | Auth, RBAC, RLS, masking, injection defense, deletion cascade, OWASP LLM & API Top 10, dependency scan | **Partial** | [SECURITY.md](../SECURITY.md) maps OWASP Web 2025, API 2023 (`API1–API10`) and LLM 2025 (`LLM01–LLM10`). Random `token_urlsafe(20)` demo creds, composite FKs, RLS on all tenant tables (`0001–0010`), `13/13` direct / `5/5` indirect / `4/4` PII probes blocked, source deletion auto-retires dependent runs (`0007`), dry-run purge CLI. Recurring CI scans, TLS/OIDC/MFA, malware scan, parser sandbox & physical blob purge remain open. |
| **§2.5 & App. D** Docs & submission (5%) | README, ARCHITECTURE, OpenAPI, SCALING, SECURITY, KNOWLEDGE_BASE, TRAINING, AI_USAGE, reports, artifacts | **Partial (manual delivery pending)** | All required markdown docs present and synchronized (`49` OpenAPI 3.1.0 paths, migrations `0001–0010`). Clean checkout confirmation, human review of [AI_USAGE.md](../AI_USAGE.md), and authorized private delivery of weights/data/evals require the developer. |

---

## 2. Implementation Evidence & File References

- **Data prep & ingestion:** [backend/app/services/document_processing/](../backend/app/services/document_processing), [backend/app/workers/ingest.py](../backend/app/workers/ingest.py), [backend/app/api/library.py](../backend/app/api/library.py)
- **Dataset splitting & behavior examples (8A):** [backend/app/services/dataset_split.py](../backend/app/services/dataset_split.py), [backend/app/services/studio.py](../backend/app/services/studio.py), [backend/tests/test_dataset_split.py](../backend/tests/test_dataset_split.py)
- **Training quotas, estimates, handoff & parent lineage (8B):** [backend/app/services/training_pipeline.py](../backend/app/services/training_pipeline.py), [backend/app/services/adapter_store.py](../backend/app/services/adapter_store.py), [ml/notebooks/04_tenant_adapter.ipynb](../ml/notebooks/04_tenant_adapter.ipynb), [backend/tests/test_training_pipeline.py](../backend/tests/test_training_pipeline.py)
- **Evaluation, quality gates & releases (P7):** [backend/app/services/eval_cases.py](../backend/app/services/eval_cases.py), [backend/app/services/eval_runner.py](../backend/app/services/eval_runner.py), [backend/app/services/auto_eval.py](../backend/app/services/auto_eval.py), [backend/app/services/releases.py](../backend/app/services/releases.py), [ml/evaluation/sft_comparison.py](../ml/evaluation/sft_comparison.py)
- **Feedback review queue (9A):** [backend/alembic/versions/0009_feedback_review.py](../backend/alembic/versions/0009_feedback_review.py), [backend/app/api/feedback.py](../backend/app/api/feedback.py), [backend/tests/test_feedback_review.py](../backend/tests/test_feedback_review.py)
- **Admin analytics (9B + audit fix):** [backend/alembic/versions/0010_admin_analytics.py](../backend/alembic/versions/0010_admin_analytics.py), [backend/app/api/analytics.py](../backend/app/api/analytics.py), [backend/app/api/chat.py](../backend/app/api/chat.py), [frontend/app/analytics.tsx](../frontend/app/analytics.tsx), [backend/tests/test_admin_analytics.py](../backend/tests/test_admin_analytics.py)
- **Serving & safety:** [ml/inference/adapters.py](../ml/inference/adapters.py), [backend/app/services/retrieval.py](../backend/app/services/retrieval.py), [backend/app/services/evidence.py](../backend/app/services/evidence.py), [backend/app/services/calculations.py](../backend/app/services/calculations.py), [scripts/retention_purge.py](../scripts/retention_purge.py)

---

## 3. Verification after integration review

| Check | Command / Scope | Measured Result |
|---|---|---|
| Ruff lint & formatting | `uv run --locked ruff check . && uv run --locked ruff format --check .` | **Passed** (`173 files already formatted`) |
| Default backend/ML suite | `uv run --locked pytest -q` | **309 passed, 34 skipped** in `2.64s` (adds `test_sft_v3.py`) |
| Full offline integration | PostgreSQL, BGE, MPS | 334 passed, browser skipped |
| Browser E2E | Isolated production build, API 8198 and frontend 3198 | Chrome workflow passed separately with synthetic fixtures |
| Frontend TypeScript & build | `npm --prefix frontend run check && npm --prefix frontend run build` | **Passed** (Next.js 16.4.6 production build) |
| Alembic migration and drift | Persistent demo and disposable test databases | 0010 at head, no drift |
| Static notebooks | AST syntax, `nbformat == 4`, empty outputs, safety switches `False` | **6 notebooks checked OK** (`4` repo + `03_sft_v3` + `03_sft_v4`; `04_tenant_adapter.ipynb`: `7276eb7e...20bd`) |
| OpenAPI contract | `create_app().openapi()` | **OpenAPI 3.1.0, 49 paths** |
| Original reference integrity | SHA-256 on Downloads DOCX & ZIP | **Exact match** (`c710f845...435a` and `1baa39ed...238c`; all 9 ZIP members verified) |
| Lockfile and package audit | uv lock, pip-audit, npm audit | See [security review](../SECURITY.md#dependency-review) |
| Tracked secrets & private artifacts | `git ls-files` + `git grep` | **`0` private files, `0` secrets/keys/tokens, `0` hardcoded `/Users/` paths in code** |
| Defect found & fixed during audit | Stateless `POST /api/chat` skipped `chat_usage_events` | Extracted `run_chat()` + `record_usage()` in [chat.py](../backend/app/api/chat.py) and reused in [conversations.py](../backend/app/api/conversations.py) with regression assertions |
| Documentation defects fixed | Stale starter-password text & migration counts (`0008`) | Updated `SECURITY.md`, `README.md`, `ARCHITECTURE.md`, `TRAINING.md`, `docs/assignment_compliance_matrix.md`, `docs/submission_checklist.md`, `docs/final_project_report.md` |

---

## 4. Submission, internal release checks and production limits

1. **Independent human evaluation & promotion readiness:** Independent grading is an internal release check. The current form remains unfilled (50 API pairs and 54 three-arm responses). No real customer adapter has been evaluated on independent tenant data. **Publication remains blocked.**
2. **Generator accuracy vs application accuracy:** Do **not** conflate the `39/40` API regression score (`0` generator calls — routing/extraction/helpers) with LLM generation accuracy. On the fresh 12-case synthetic panel (`challenge-20261224-060052`), raw strict positive acceptance was `0/8` Base, `2/8` V1 and `0/8` V2 (`0/4` two-record cases, `0/4` literal `NOT_FOUND`).
3. Repeat [dependency checks](../SECURITY.md#dependency-review) in CI and review new advisories before deployment.
4. **Authorized private artifact delivery:** Training data, adapters and private evaluation bundles live outside Git and require authorized transfer through a private channel.
5. **Production infrastructure gaps (§§2.3–2.4):** TLS/HSTS, OIDC/SSO/MFA, token revocation, distributed rate limits, antivirus/sandboxed parsers, physical blob purge/crypto-shredding, ingestion-time search indexing and sustained multi-tenant GPU load testing remain design/roadmap items.
6. **Manual GPU execution constraint:** No automated remote GPU dispatcher exists; Colab/Kaggle runs remain manual and operator-authorized.

---

## 5. Optional Enhancements (§3.11 & Polish)

- DPO/RLHF preference learning from reviewed feedback (explicitly deferred).
- Automated scheduled retraining (incompatible with current interactive free-GPU constraint).
- Formal retrieval-only vs fine-tuned comparison report (chat already supports `model="retrieval_only"`).
- On-premises installer packaging (adapters are already portable safetensors + JSON config).
- Notebook 04 v2 supporting non-excerpt (`negative`/`missing_info`/`clarification`) training targets.
- Optional 5–10 minute demo video following [demo_walkthrough.md](demo_walkthrough.md).

---

## 6. Manual Tasks Requiring the Developer

1. The preview database is at `0010`. For a different installation, apply migrations before starting the app.
2. **Review, stage, commit & push** the unstaged changes on `main` (never commit `.env`, `data/`, weights, or evaluation outputs).
3. Review the dependency findings and the separate hosted notebook environment before any future GPU session.
4. **Human sign-off** of [AI_USAGE.md](../AI_USAGE.md) and review of code/design decisions.
5. **Independent human grading** on the private blinded HTML forms and a fresh human-authored challenge set.
6. **Hosted `shared_sft` trial completed (24 Dec 2026):** Run `dd157eae-5643-4c39-86c0-87136d1a85e7` verified `04_tenant_adapter.ipynb` (`7276eb7e...20bd`) on free Colab T4 (`18.1s`, `2.002 GiB`, loss `0.1326 → 0.0754`), registered with `Lineage Intact`, and passed Studio's `4/4` local comparison (`Ready for blinded review`). Optional: finish the `4`-case blinded human grade in Studio, and test cross-session resume on revised NB04.
7. **Authorized private delivery** of permitted artifacts matching [artifact_delivery_manifest.md](artifact_delivery_manifest.md) + repo access for the hiring team.
8. **Optional clean-checkout test** on a fresh directory/machine confirming the documented two-terminal startup after installing frontend dependencies.

---

## 7. Honest Limitations & Interview Discussion Points

- The 39/40 result counts answerable statuses from retrieval, extraction and code helpers. Report the separate 0/8, 2/8 and 0/8 generator results alongside it.
- **AI-assisted vs human grading:** Separate automated checks (`verify_grounded_draft`, `link_checks`, leakage markers), AI-assisted judgments (Codex P5 review: `12/18`, `11/18`, `9/18`; `47/50` API), and independent human grades (still pending).
- **Privacy-preserving analytics & feedback:** Explain why `feedback_reviews` (`0009`) and scalar-only `chat_usage_events` (`0010`, `implicit_returning=False`) keep raw `chat_turns` strictly owner-only even from tenant admins.
- **Fail-closed release & dataset prep:** Explain Union-Find leakage grouping (versions + near-duplicates + shared quotes), `insufficient` dataset blocking, `parent_adapter_sha256` verification, hard vs overridable blockers, and source-deletion auto-retirement.
- **Scale honesty:** Name the exact first measured bottleneck (per-query BM25 index rebuild: `148.5 ms` p95 at 1,500 rows / 4 clients) and how moving indexing to ingestion + partitioned search + shared-base vLLM LoRA serving scales to 1M QPD.
