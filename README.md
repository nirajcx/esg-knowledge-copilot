# ESG Knowledge Copilot

A local FastAPI source library and an experimental ESG adapter for Qwen2.5-1.5B-Instruct. Two shared-domain training stages ran on Colab. The backend supports authenticated uploads, hybrid retrieval, deterministic emission calculations and private conversation history with checked sources, short follow-ups and feedback. Customer training, the web studio and the final comparison remain open. See [progress](PROGRESS.md) and the [requirements tracker](docs/requirements.md).

## Run the backend

Use Python 3.12, uv, Make and Docker Compose v2 or later with Docker running. From the repository root run

```sh
make backend
```

This initializes local secrets once, starts PostgreSQL 17 with pgvector on loopback port 55432, applies Alembic migrations, seeds two organizations, then starts one worker and the API. The API listens on [127.0.0.1:8000](http://127.0.0.1:8000/docs). Check [readiness](http://127.0.0.1:8000/health/ready) and [OpenAPI](http://127.0.0.1:8000/openapi.json). Stop the API and worker with Ctrl+C. Use `docker compose stop db` to stop the database while preserving the volume.

- Generated passwords are in ignored `data/demo-accounts.json`. Each of `northwind` and `contoso` has an `.admin` account with upload and Finance access, an `.analyst` with staff access and a `.finance` reader with both groups. No customer files are seeded.
- The ignored `.env` holds independent owner, API, worker and JWT secrets. See [.env.example](.env.example) for names and defaults. Keep these files private. Database role passwords initialize once on an empty volume. Changing environment values alone does not rotate credentials.
- Use `ESG_DB_PORT` for a different local port. Internal database host and name default to `127.0.0.1` and `esg`. Keep the demo on loopback. The setup has no TLS termination, antivirus or managed encryption at rest.

## Exercise the API

1. In Swagger UI, POST `/api/auth/login` using the generated credentials, for example `{"username":"northwind.admin","password":"<local password>"}`. A successful response looks like `{"access_token":"<JWT>","token_type":"bearer","expires_in":1800}`. Enter only the token in **Authorize**.
2. GET `/api/datasets`. Choose the staff ID. POST a UTF-8 text file containing “The kiln runs on purchased electricity.” to `/api/datasets/{dataset_id}/files` as multipart field `file`. Use the Finance dataset for restricted documents. Supported formats are PDF, DOCX, XLSX, CSV, TXT and Markdown up to 12 MiB. Supply Content-Length. Keep test cases and uploaded training pairs out of this source endpoint.
3. Poll GET `/api/jobs/{id}` using the returned file ID until `ready` or `failed`. A new upload returns 202. Identical bytes in the same dataset return the existing record with 200. See the newest uploads at GET `/api/datasets/{dataset_id}/versions?limit=25`. Pass the last version as `before` for the next page.
4. POST `/api/search` with `{"question":"kiln electricity"}`. A match contains the filename, SHA-256, passage and file IDs, cleaned quote, page or sheet and row, and an authenticated `open_url`. GET that path using the same bearer token to view the cleaned location. An empty list means no match. Search currently covers authorized tenant uploads only.
5. Sign in as a different tenant and retry the original file URL. Expect 404. Invalid credentials return 401 and a reader attempting an upload receives 403.

The optional POST `/api/search/preview` takes the same input and returns citation candidates only. It defaults to 503. On an Apple Silicon Mac with [verified local assets](docs/local_inference.md), run `make setup` followed by `ESG_ENABLE_INFERENCE=true uv run --offline --locked --group inference python -m scripts.serve`. The model is experimental. Label and number checks cannot certify a claim. Generated prose is withheld.

## Calculations and grounded chat

Start a saved thread with `POST /api/conversations` and send turns to `POST /api/conversations/{id}/messages`. See the [history, follow-up and feedback examples](docs/grounded_chat.md#saved-conversations).

See the [runnable examples](docs/grounded_chat.md) for `POST /api/calculations`, `POST /api/chat` and `POST /api/chat/stream`. With the verified local assets, `make rag` starts the API and ingestion worker with the optional BGE encoder and Qwen adapter. The default `make backend` uses lexical retrieval and extractive excerpts. Both modes support deterministic calculations. The shared corpus is separately opt-in for approved internal use.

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
