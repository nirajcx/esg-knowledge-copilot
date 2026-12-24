# ESG Knowledge Copilot

A local workspace for answering ESG questions with checkable sources. The FastAPI service retrieves permitted records, computes emissions and verifies citations. The Next.js interface supports document review, chat, feedback and tenant training. Training runs in a separate interactive GPU notebook.

| If you want to… | Start here |
|---|---|
| Understand the design and results | [Project report](docs/final_project_report.md) · [Architecture](ARCHITECTURE.md) · [Demo & video script](docs/demo_walkthrough.md) · [5½-minute narration](docs/video_narration.md) |
| Review the take-home requirements | [Coverage matrix](docs/assignment_compliance_matrix.md) · [Verification](docs/final_submission_audit.md) · [Handoff checklist](docs/submission_checklist.md) |
| Inspect the schema and try a request | [Data model and API guide](docs/data_model_and_api.md) · [OpenAPI 3.1](docs/openapi.json) · [AI usage and review](AI_USAGE.md) |
| Trace a technical decision | [Engineering log](docs/engineering-log.md) · [Sixteen case investigations](problems_and_ans.md) |
| Continue development | [Current status](PROGRESS.md) · [Training Studio](docs/training_studio.md) |

## First-time setup

Start Docker and install Python 3.12, uv, Make, Docker Compose v2, Node.js 24 and npm. Run all commands from the repository root. The examples use a POSIX shell.

```sh
make setup-all
```

This installs dependencies, initializes local secrets, starts PostgreSQL 17 with pgvector on port 55432, applies migrations and seeds two demo organizations. Start the API and the web app in separate terminals.

| Terminal 1 · choose one command | What it enables |
|---|---|
| `make backend` | Start here for a fresh clone. Keyword search, extractive answers and calculations work without model files. |
| `make rag` | Hybrid retrieval with BGE embeddings and local Qwen inference using the shared SFT V1 adapter. Complete the [model setup](#enable-local-rag) first. |
| `ESG_ENABLE_SHARED=true make rag` | Also makes 1,165 shared ESG training passages searchable by all signed-in users. Use only where everyone has permission. |

**Terminal 2** runs the web app in all three modes.

```sh
npm --prefix frontend run dev
```

Open [ESG Copilot](http://127.0.0.1:3000). Check [API readiness](http://127.0.0.1:8000/health/ready) and [Swagger UI](http://127.0.0.1:8000/docs). Sign in as `admin` using the generated password in `data/demo-accounts.json`. The seed creates accounts and empty datasets. Upload documents before asking organization-specific questions.

## Enable local RAG

The tested inference path uses Apple Silicon with Metal. In a clean checkout, restore the authorized reviewer package’s `data/` folder at the repository root. Keep it outside Git. For model inference, verify that `data/artifacts/sft/esg-sft-20261222-200057/` contains both `adapter_config.json` and `adapter_model.safetensors`. Shared search also requires `data/training/521d39b01a6bc145/esg_cpt.zip`. See [model prerequisites](docs/local_inference.md) for the pinned revisions and diagnostic pack.

Stop a running backend with Ctrl+C before switching modes. Run the following once with internet access to install the inference dependencies and fetch the public base model and encoder. The base model download is approximately 3.1 GB.

```sh
uv sync --locked --group inference
uv run --locked --group inference python -m ml.inference.assets
uv run --locked --group inference python -m ml.inference.embeddings
```

Start **one** backend from the table above. For the full authorized demo, run this in terminal 1.

```sh
ESG_ENABLE_SHARED=true make rag
```

If documents were uploaded before embeddings were enabled, run this once in a third terminal with the database running.

```sh
uv run --offline --locked --group inference python -m scripts.backfill_vectors
```

In **Copilot**, select **Shared library** and **Shared ESG model**, then ask “What are Scope 2 emissions?” Expand **Answer trace**. The source selector controls where evidence comes from. The model selector controls which generator is available. A `shared_model` response used the adapter. A calculator or extractive response can still be correct. See [grounded chat](docs/grounded_chat.md) for fallback behavior.

## Local configuration and shutdown

- Both backend commands start one API and one ingestion worker. Stop the two service terminals with Ctrl+C, then run `docker compose stop db` to preserve the database volume.
- The ignored `.env` holds database and JWT secrets. See [.env.example](.env.example) for defaults. Use `ESG_DB_PORT` to change the database port. Existing volumes retain their database passwords. Keep the demo on loopback because it has no TLS termination.
- To reproduce the assignment, upload the six general documents to Staff and the carbon budget memo to Finance. Exclude the starter questions and README. For a [Pune calculation](docs/grounded_chat.md#reproduce-the-assignment-calculation), include India in the request unless the tenant has a verified `ESG_FACILITY_REGIONS` default.

## Run the web workspace

Use the admin account to upload a document to Staff or Finance. Wait for Ready, search or inspect the extracted text, then open Copilot. CSV data starts after the header on the CSV sheet. Use the workbook tab name for XLSX. Select a citation to reopen the cleaned source. Shared search in chat appears only when enabled. Use a reader account to verify the narrower controls.

The dashboard counts accessible document versions, ready versions and personal conversations. Refresh the dashboard to update counts. The Documents tab polls pending jobs automatically. The library keeps existing versions. Admins can soft-delete a version. Original binary viewing and physical purge remain pending.

### Training Studio

Open [Training Studio](http://127.0.0.1:3000/#studio) as an admin. Read the [workflow and privacy limits](docs/training_studio.md) before use. Studio and its browser check need the local ignored data/evaluation/heldout.jsonl and data/raw/starter_test_questions.csv. Training never starts on this machine.

### Web checks

Stop the development server before building.

```sh
npm --prefix frontend run check
npm --prefix frontend run build
```

For the synthetic browser test, first run `make setup` from the repository root and leave ports 8000 and 3198 free. Run `npm --prefix frontend test` with Google Chrome installed. It uses a temporary PostgreSQL database and a production Next.js build. The test signs in, uploads a synthetic file, searches, checks citations and persistent feedback, deletes its conversation and checks a second tenant. No customer documents or model training are needed.

## Exercise the API

1. In Swagger UI, POST `/api/auth/login` using the generated credentials, for example `{"username":"admin","password":"<local password>"}`. A successful response looks like `{"access_token":"<JWT>","token_type":"bearer","expires_in":1800}`. Enter only the token in **Authorize**.
2. GET `/api/datasets`. Choose the staff ID. POST a UTF-8 text file containing “The kiln runs on purchased electricity.” to `/api/datasets/{dataset_id}/files` as multipart field `file`. Use the Finance dataset for restricted documents. Supported formats are PDF, DOCX, XLSX, CSV, TXT and Markdown up to 12 MiB. Supply Content-Length. Keep test cases and uploaded training pairs out of this source endpoint.
3. Poll GET `/api/jobs/{id}` using the returned file ID until `ready` or `failed`. A new upload returns 202. Identical bytes in the same dataset return the existing record with 200. See the newest uploads at GET `/api/datasets/{dataset_id}/versions?limit=25`. Pass the last version as `before` for the next page.
4. POST `/api/search` with `{"question":"kiln electricity"}`. A match contains the filename, SHA-256, passage and file IDs, cleaned quote, page or sheet and row, and an authenticated `open_url`. GET that path using the same bearer token to view the cleaned location. An empty list means no match. Search currently covers authorized tenant uploads only.
5. Sign in as a different tenant and retry the original file URL. Expect 404. Invalid credentials return 401 and a reader attempting an upload receives 403.

The optional POST `/api/search/preview` takes the same input and returns citation candidates only. It defaults to 503. On an Apple Silicon Mac with [verified local assets](docs/local_inference.md), run `make setup` followed by `ESG_ENABLE_INFERENCE=true uv run --offline --locked --group inference python -m scripts.serve`. The model is experimental. Label and number checks cannot certify a claim. Generated prose is withheld.

## Calculations and grounded chat

Start a saved thread with `POST /api/conversations` and send turns to `POST /api/conversations/{id}/messages`. See the [history, follow-up and feedback examples](docs/grounded_chat.md#saved-conversations).

See the [runnable examples](docs/grounded_chat.md) for `POST /api/calculations`, `POST /api/chat` and `POST /api/chat/stream`.

## Verification

```sh
uv run --locked pytest -q
uv run --locked ruff check .
uv run --locked ruff format --check .
make verify-db
```

The default suite skips live infrastructure. The database suite creates and drops a uniquely named local test database using the Compose owner. To include the synthetic offline inference test after setup, run

```sh
ESG_TEST_BGE=1 ESG_TEST_POSTGRES=1 ESG_TEST_MPS=1 uv run --offline --locked --group inference pytest -q
```

See [architecture](ARCHITECTURE.md), [ingestion](docs/ingestion.md), [sources and usage constraints](KNOWLEDGE_BASE.md) and [training measurements and reproduction](TRAINING.md). Training runs only in interactive free Colab or Kaggle GPU notebooks. Private files, evaluation cases and weights are excluded from Git.

For model-specific checks, follow the [evaluation protocol](docs/evaluation.md#protocol-and-reproduction). Keep raw outputs in the private evaluation directory.

## Dashboard and version comparison

Your chat activity covers saved organization-only turns visible to your account. It shows replies, replies with sources, missing answers, helpful ratings over all ratings, and mean backend latency. A source count does not establish correctness. Deleted turns disappear from the totals after refresh.

In Documents, open a ready version. When another ready version with the same filename is loaded in the same dataset, use **Compare with** and **View text** to read the same page or sheet and row side by side. Load older versions first if necessary. Comparisons use cleaned text. Both uploads remain searchable.

See [AI assistance and review](AI_USAGE.md) for implementation responsibilities, decisions and examples of changes made after testing.

See the [local load test and scaling plan](SCALING.md) for reproduction steps, measurements and limitations.

See the [security review](SECURITY.md) for trust boundaries, current controls and remaining gaps.

## Submission status

**Implemented locally.** Migrations through `0010` add scoped soft deletion (`0007`), durable evaluation execution (`0008`), structured feedback-to-draft review (`0009`) and scalar-only admin analytics (`0010`). Training Studio supports deterministic grouped splitting with leakage checks, `negative`/`missing_info`/`clarification` behavior examples, training quotas, token/time/VRAM estimates, verified shared-parent adapter lineage (`fresh_base`/`shared_sft`/`shared_cpt`), durable manual GPU handoff & failure recovery, blinded A/B grading, publication and rollback. The API exposes **49 OpenAPI 3.1.0 paths**. Use the [Studio guide](docs/training_studio.md) for workflows and blockers.

**Synthetic test coverage.** Browser tests use synthetic adapter envelopes, reports and grading fixtures. Publishing changes a real database pointer and persists verified adapter weights in the local immutable store (`data/tenant_adapters/`). On `/api/chat`, accepted verified tenant generation reports `serving_mode: "tenant_adapter"` (`"shared_model"` for the shared adapter); fallback paths report `"extractive_only"`, `"fallback_extractive"`, `"calculator"`, or `"guard"` with `fallback_reason`. On `/api/releases`, registry availability is reported separately as `"lora_on_demand"` vs `"registry_only_extractive"`. Only accepted generated text receives a generator `model_version`.

**Missing.** Independent human grading (deferred; developer completed blinded review of `104` Priority 4 cards), recurring dependency scanning, [hosted multi-tenant capacity validation](SCALING.md), unattended GPU orchestration/scheduling (kept manual by project constraint), and physical blob purge remain open. Upgrade older databases with `uv run --locked alembic upgrade head`. Behavior examples are reviewed locally and excluded from the current GPU export. See the [security review](SECURITY.md) for dependency checks.

**Measured limits & latest verified results.**
- See the [verification record](docs/final_submission_audit.md) for test results, migrations and notebook checks.
- **50-case paired API regression** (`application-20261224T125214669655Z`): **`39/40`** answered, **`48/50`** status, **`59/59`** valid links, **`0`** generator calls, **`0`** answer, status or ordered evidence differences.
- On the [development split](docs/evaluation.md), the application matched 23/30 statuses with one model reply served. In the separate V4 generator test, 8/8 multi-document drafts matched the required evidence and 7/8 passed question verification. The earlier holdout scored 11/30 application status matches and has not been repeated. Model promotion remains blocked.

### Release API examples

Use the bearer token from the API walkthrough. Examples show selected fields only.

| Request | Input | Example response |
|---|---|---|
| GET `/api/releases` | None | `[]` when no accessible release is active |
| POST `/api/studio/{dataset_id}/runs/{run_id}/publish` | `{"reason":"Independent review completed"}` | `{"run":{"status":"published"},"release":{"release_meta":{"serving_mode":"registry_only_extractive"}}}` |
| POST `/api/studio/{dataset_id}/rollback` | `{"reason":"Restore prior reviewed version"}` | `{"run":{"status":"published"}}` |
| DELETE `/api/files/{file_id}` | None | `{"status":"deleted","retired_runs":[],"cancelled_runs":[],"unlinked_release":false,"rejected_drafts":0}` |

Only authorized admins can mutate releases or delete sources. Deletion hides passages, rejects affected drafts, cancels open handoffs and retires dependent candidates and releases. Unrelated versions survive. If the active version is affected the registry clears without automatic failover. Publish a valid surviving candidate explicitly. Identical bytes in the same dataset return the deleted record with HTTP 200 even under a new filename. Bytes and audit records remain on disk.

### Automatic candidate comparison

Apply migrations through 0010 and enable offline inference before registering a candidate. See the [Studio runner guide](docs/training_studio.md#run-automatic-comparisons-locally) for setup, retry and grading. The API compares the unadapted base, current release if present and candidate on the same dataset evidence. Publication still requires review.
