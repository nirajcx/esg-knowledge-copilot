# Progress on 23 December 2026

| Milestone | Verified outcome |
|---|---|
| Local ingestion | Seven demo sources produced 87 passages. Two reference files were reserved. |
| Hosted GPU smoke test | Colab T4 completed 24 synthetic updates. Adapter export and reload are recorded in [TRAINING.md](TRAINING.md). |
| Public dataset candidate | [Dataset c4a7cc125bab0cfc](KNOWLEDGE_BASE.md) reproduced with identical ZIP bytes across two local builds. Fifty evaluation cases stay local. |
| Internal Stage A | Merged 24 sources into 1,165 training and 290 validation passages. Notebook 02 accepts the pinned internal ZIP. |

The default suite passes 119 tests and skips 15 opt-in integration tests. The complete local suite passes 134 tests. Ruff lint and format checks pass. All three notebooks were checked locally for structure, empty code outputs and Python syntax. No model training ran locally.

Checks on the full dataset found zero shared PDF pages, workbook row IDs, activity labels, normalized questions or normalized prose between train and validation. No complete held-out prompt or private source filename was found in the archive. These checks do not establish semantic independence or model accuracy.

## Shared model status

The [Stage A run](TRAINING.md) completed 146 updates on Colab. Validation perplexity fell from 13.3984 to 12.3660. Fresh reload reproduced the adapted scores. The exported adapter, report, chart and checkpoint are verified and stored outside Git. Stage B completed 260 updates on Colab. Answer validation loss fell from 1.3815 to 0.5661. Section 10 reproduced validation scores exactly. The 11 diagnostic answers exposed unsupported zero values, invalid citations and a year mismatch. The section 11 ZIP and its four files were verified and saved outside Git. The standalone [evidence checker](backend/app/services/evidence.py) withheld three of the 11 saved SFT replies in a local replay with manually supplied year and missing-quantity inputs. The other eight are candidates only. The [local inference client](docs/local_inference.md) ran offline on Apple M2 with verified SFT weights and a BM25 index of 1,165 internal training passages. A generated Scope 1 answer weakened a reporting obligation. The backend now has separate tenant retrieval and a citation preview. General paraphrase verification and policy applicability remain open. Keep publication blocked pending fixes and independent retesting. Tenant adaptation and end-to-end evaluation remain open.

## Backend foundation

[Setup](README.md) and [architecture](ARCHITECTURE.md) cover the FastAPI factory, SQLAlchemy, Alembic, PostgreSQL 17 with pgvector, JWT login, admin uploads, tenant and group policies, worker, source viewer and search. The separate Compose database uses loopback port 55432. The two demo tenants start empty. Keep generated credentials and local data private.

- Ran `make backend` and observed HTTP 200 readiness and 12 OpenAPI paths. Stopped the API and worker after the check. The database volume persists.
- Ran `uv run --locked alembic upgrade head` and checked for schema drift. Tests also exercised migration reversal on a disposable database, unfiltered SQL reads, actor changes on a reused connection, concurrent duplicates, permission revocation, retries and stale worker leases.
- Verified the nine reference files against the local ZIP. A private check through the upload API and worker in a disposable database reproduced all seven source hashes and 87 passages. Staff could not inspect the Finance job. Another tenant could not inspect any of the seven jobs. No reference documents were seeded into the persistent demo.
- Ran `ESG_TEST_POSTGRES=1 ESG_TEST_MPS=1 uv run --offline --locked --group inference pytest -q`. One synthetic document reached the verified offline Stage B model and the preview selected its citation. This is an integration check only. Other prompt isolation tests use an injected generator. No held-out questions were used.
- Ran the default pytest, Ruff lint and format commands from AGENTS.md. All three notebook structures, empty outputs and Python code cells were checked without execution.

## Deterministic calculations and grounded retrieval

- Added [structured calculations and single-turn chat](docs/grounded_chat.md). Exact factor dimensions, Decimal arithmetic, month totals, percentage change, row provenance, revalidation and post-check SSE are implemented. The English parser handles a limited subset of calculations. Region is explicit, supplied by an authorized facility record or configured per tenant. Calendar years are used.
- Applied Alembic 0003 and checked for drift. Added the pinned offline BGE encoder, optional worker embeddings, a local backfill command and exact pgvector cosine scans fused with BM25. Shared domain search is opt-in, lexical and restricted to the checksum-verified Stage A training partition.
- Ran `make rag` on loopback, verified readiness HTTP 200 and 16 OpenAPI paths, then stopped the test API and worker. Ran `ESG_TEST_BGE=1 ESG_TEST_POSTGRES=1 ESG_TEST_MPS=1 uv run --offline --locked --group inference pytest -q`. Tests include isolated vector retrieval, permission revocation during generation, blocked unsupported prose, calculator input handling and streaming.
- A separate private integration check reproduced the supplied workbook calculation and verified three source links for facility, activity and example factor. An initial policy query retrieved introductory material. After filtering by activity, the same query returned the applicable grid section on page 2. A shared-domain question reached the actual Stage B adapter and returned a checked excerpt with partial status. These targeted checks are development diagnostics. Record overlap with any reserved cases in the final report. They do not establish model accuracy or throughput.
- The persistent demo remains empty of customer data. No training ran and no customer documents or evaluation cases were sent to external services.

## Conversation history, follow-ups and feedback

- Applied Alembic 0004 and checked for schema drift. Added [private threads](docs/grounded_chat.md#saved-conversations), paged turn history, deletion, verified JSON and SSE replies, per-turn latency and feedback updates. Existing standalone chat routes remain stateless.
- [Tests](backend/tests/test_conversations.py) cover concurrent sends, cross-tenant and same-tenant isolation, permission revocation, independent threads, explicit global fuel confirmation, feedback and cascade deletion. Ran the full offline PostgreSQL, BGE and MPS suite using the README command. All 134 tests passed.
- A separate four-turn diagnostic used the supplied workbook and example factors in a temporary local database. The assistant retained the facility and month, requested explicit GLOBAL confirmation for diesel and recomputed the next month from current rows. Another tenant received 404. This is a development check, not held-out accuracy. No training ran.
- Context is limited to the last permitted turn. Long-term conversational reasoning, dashboard metrics, retention policy and reviewed feedback reuse remain open.

## Next milestone

Run the paired evaluation and prioritize the web interface. Extend policy handling and review retrieval failures. Keep publication gated on the 50-case comparison. The [requirements tracker](docs/requirements.md) covers the remaining training studio, tenant adaptation, registry, web UI, scale, security and submission work. The developer owns staging, commits and pushes.
