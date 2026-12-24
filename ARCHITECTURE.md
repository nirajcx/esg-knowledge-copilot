# Application architecture

The API and ingestion worker share a Python package and one PostgreSQL database. The worker can restart independently of HTTP requests. Training remains a separate, interactive hosted GPU workflow.

```mermaid
flowchart LR
  Browser -->|HttpOnly cookie| Web[Next.js]
  Web -->|JWT| API[FastAPI]
  API -->|account, tenant and group checks| DB[(PostgreSQL 17)]
  DB -->|leased upload| Worker[Ingestion worker]
  Worker -->|cleaned passages and status| DB
  DB -->|permitted passages| Search[BM25 and BGE cosine rank fusion]
  DB -->|permitted rows| Calc[Decimal calculator]
  Calc --> Checks
  Search --> API
  Search -->|optional preview| Model[Offline Qwen + SFT]
  Model --> Checks[Evidence checks]
  Checks -->|checked responses| API
  Domain[Approved shared corpus] --> CPT[Colab CPT]
  CPT --> SFT[Colab SFT]
  SFT -->|verified adapter| Model
```

See the [entity relationships, API examples and offline contract](docs/data_model_and_api.md) for the database and HTTP interfaces.

## Design decisions and alternatives

| Decision | Alternative considered | Reason and cost |
|---|---|---|
| Lease ingestion jobs in PostgreSQL | Parse files inside the upload request | Slow extraction can outlast an HTTP request. The worker can retry a failed lease, but users must wait for Ready. |
| Keep permitted passages and vectors in PostgreSQL | Maintain a separate vector service | One transaction can enforce the same visibility rules for text and embeddings. Exact scans become expensive as a tenant grows. See [measured limits](SCALING.md). |
| Compute emissions from structured records with Decimal | Ask the generator to calculate a total | Explicit inputs make unit conversion and rounding reproducible. Missing or conflicting metadata can require clarification. |
| Verify a complete draft before streaming it | Stream each generated token immediately | An unsupported draft can be withheld before display. Verification increases time to first content. |
| Share a pinned base and load small adapters | Store a full model per organization | Adapters reduce storage and switching costs. The service must check parent compatibility, authorization and active version on each request. |

## Web workspace

The [Next.js route handler](frontend/app/api/%5B...path%5D/route.ts) forwards an explicit set of methods and paths to loopback FastAPI. It exchanges a login response for an HttpOnly, SameSite Strict session cookie. Writes require the local HTTP origin and a custom header. Logout clears the browser cookie and other open tabs reload on session changes. Tokens remain valid on the server until expiry. This local HTTP setup requires TLS, secure cookies, a trusted deployment origin and revocation controls before hosting.

GET /api/overview uses the same file visibility predicate as the library and scopes conversations to the current account. The UI renders plain text and verified JSON replies. The backend owns calculation, access and evidence checks. Saved history and source links are requested again on open. The browser keeps no local document or chat database.

## Identity and data access

The [API](backend/app/main.py) uses synchronous SQLAlchemy sessions and psycopg. A request gets one transaction with pooled connections. Argon2 verifies the password. The signed token carries the account UUID, audience, issuer and lifetime. Roles and group membership are reloaded on each request. Neither a client tenant header nor a model citation grants access.

[Models](backend/app/db/models.py) link organizations to accounts and datasets. Each dataset has one group. Finance membership is a separate flag from the admin role. Composite foreign keys keep uploader, dataset, file and passage in one tenant. The [migrations](backend/alembic/versions) enforce database row policies in addition to explicit API predicates. Transaction-local identity expires on commit or rollback. The API role cannot read original file bytes, change account permissions or modify audit history. The worker has cross-tenant processing access and cannot query account hashes. The owner is reserved for setup and tests.

This protects against accidentally omitted filters with a trusted application. A compromised process able to set arbitrary database session variables is outside that guarantee. Local roles share one machine and environment file. Separate secrets, isolated workers and restricted database connectivity are required in deployment.

## Versioning and processing

The source row acts as a job and an append-only dataset change. Version N adds one file. Only ready files enter retrieval. A failed upload keeps its version for diagnosis. Training Studio separately freezes approved examples into immutable, digest-pinned snapshots with source lineage.

A dataset-scoped advisory lock serializes duplicate detection and version assignment. Unique constraints cover dataset plus digest and dataset plus version. The 12 MiB bound makes storing the bytes and queue state in one transaction practical for a laptop. Separate object storage would require coordinated writes and orphan cleanup. A separate message broker would add a second delivery boundary. At scale, move bytes to private storage, keep immutable checksums and publish work through a transactional outbox.

The [worker](backend/app/workers/ingest.py) uses row locks with SKIP LOCKED, commits a five-minute lease and parses in a private temporary directory outside the transaction. It checks the digest, group and source type before writing. A stale attempt cannot publish over a newer lease. A parser rejection is terminal. Unexpected processing errors retry with backoff up to three attempts. Failed rows serve as the local dead-letter list. Passages, final status and the worker audit event commit together. Request IDs link uploads to worker actions.

## Retrieval and inference

The [retriever](backend/app/services/retrieval.py) applies the same tenant and group predicate before BM25 scoring and pgvector cosine search. A pinned [BGE encoder](ml/inference/embeddings.py) runs locally in inference mode. The worker stores 384-dimensional normalized vectors on the RLS-protected passage row. Long inputs are truncated at 512 tokens for embedding only. The full cleaned text stays available. Existing rows can be backfilled per tenant. The small local dataset uses exact vector scans so no approximate nearest-neighbor index is required.

The server combines up to eight candidates per ranking using reciprocal rank fusion with a constant of 60. A cosine distance ceiling of 0.35 is a provisional heuristic. Policy questions narrow candidates by activity terms. The best two records go to the next step. A missing encoder falls back to BM25. The optional shared library fuses lexical ranking with an offline, checksum-verified BGE float32 index (`shared_bge_small_v15.f32`) over the pinned training partition, indexed separately from tenant storage. No model requests or tenant embeddings leave the machine. The API still rebuilds the lexical index per request.

[Calculation requests](backend/app/services/calculations.py) take a separate path through structured rows with exact dimensions. Activity and factor records carry their own citations. Decimal products and sums stay unrounded until final display. Missing or conflicting records stop the computation. The [chat route](backend/app/api/chat.py) accepts a small English question grammar and supports a structured calculator alongside it.

For prose, the verified Stage B adapter runs on the pinned base. Stage B already incorporates Stage A. Evidence labels and literal numbers are checked, and the model can select a verbatim passage. Unverified wording is withheld. The fallback returns source excerpts labeled partial. Before output, a fresh query verifies permission, quote and locator equality. The optional SSE route emits tokens only after these checks. The cleaned viewer is not a pixel-exact original. Relevance, complete claim coverage, policy applicability and a publication gate remain open. See [examples and limitations](docs/grounded_chat.md).

The API generates request IDs, disables response caching and applies per-process, fixed-minute limits of 30 login attempts per client address, 120 requests per user, 600 per tenant and 10 previews per user. Counters reset on restart. Shared rate enforcement, distributed tracing, hardened upload isolation, complete audit coverage and production capacity tests remain open.

## Conversation persistence

The [conversation API](backend/app/api/conversations.py) locks the selected conversation row while producing a turn. Concurrent sends on the same thread serialize. The owner, question, checked answer, helper inputs, source snapshots, model version when available and pre-stream latency commit together. Holding a database connection through inference simplifies the laptop implementation but limits concurrency. For higher traffic, reserve a position in a short transaction, generate outside the transaction and revalidate permissions before publishing.

Migration 0004 binds a conversation to an account within its tenant and the turn to that same owner. PostgreSQL row policies apply even to customer admins. A restrictive policy checks current passage visibility before exposing saved turns. The API also rechecks the cleaned text and coordinates, including the shared-library switch. Feedback can update only the rating and reason on the owner's turn. Deletion cascades to the turns. The application retains audit actions separately.

The [follow-up resolver](backend/app/services/followups.py) carries parsed parameters instead of using generated answers as evidence. A new calculation rereads the facility, activity and factor rows. A region-specific fuel lookup can ask the user to explicitly select GLOBAL. The service stores question and answer content in PostgreSQL. Production deployments still need retention controls, encryption, stronger sensitive-data filtering and feedback review.

## Training Studio

[Studio routes](backend/app/api/studio.py) require an active administrator. PostgreSQL row policies enforce live dataset membership. A transaction-scoped advisory lock serializes edits and version allocation per dataset. Stale reviews and queue requests fail on revision mismatch. One bounded JSON draft per dataset keeps this laptop workflow simple. Larger installations should use indexed example rows and paginated run history.

The API can update draft examples and their revision. Separate run records grant updates only for status, events, evaluation and report metadata. Frozen examples retain provenance and reviewer history locally. [dataset_split.py](backend/app/services/dataset_split.py) performs deterministic SHA-256-seeded grouped `train`/`validation`/`test` splitting with Union-Find leakage clustering and fail-closed isolation checks. [training_pipeline.py](backend/app/services/training_pipeline.py) enforces tenant/dataset quotas, estimates tokens/time/VRAM heuristically, tracks durable manual GPU handoff state and verifies optional shared parent adapters (`shared_sft`/`shared_cpt`) alongside default `fresh_base`. The [handoff](docs/training_studio.md) excludes internal reviewer, feedback and database identifiers from examples and never embeds test/validation rows. No training job enters the ingestion worker. The browser downloads local files and imports reports through the same origin.

## Feedback review and admin analytics (migrations 0009–0010)

Migration `0009` adds `chat_turns.feedback_category`/`feedback_correction` and the RLS-protected `feedback_reviews` queue ([api/feedback.py](backend/app/api/feedback.py)). Mixed-source turns anchor to the most restrictive dataset (`finance` over `staff`), and admin API responses omit `owner_id`. Conversion requires matching dataset scope, intact non-deleted sources, `rights_confirmed: true`, poisoning/duplicate/reserved checks and always creates a **`pending`** draft (no auto-training).

Migration `0010` adds scalar-only `chat_usage_events` (`implicit_returning: False`) storing `status`, `serving_mode`, `used_generator`, `latency_ms` and `created_at` with zero prompt/answer/source text. Both `POST /api/chat` and `POST /api/conversations/{id}/messages` record exactly one event via `record_usage()` (no double-counting). [api/analytics.py](backend/app/api/analytics.py) (`GET /api/analytics/admin`) aggregates daily trends, active users, status distributions, generator vs deterministic share and `percentile_cont` latency strictly for tenant admins, while scoping ingestion failures and training runs to `visible_datasets`/`visible_files`.

## Registry and source lifecycle

Migrations 0006 and 0007 add dataset-scoped evaluations, release pointers and soft deletion. The browser proxy explicitly allows the evaluation, publication, rollback, deletion and release discovery routes. The API verifies live group membership. PostgreSQL applies row policies and composite foreign keys. The application limits public release responses to accessible labels and metadata. Admin evaluation responses omit the deferred answer key and raw records.

Deletion refreshes and locks the source row after acquiring the same dataset advisory lock used by Studio mutations. Worker completion checks its lease and processing status under a row lock. Publication checks the current grades and source lineage. Rollback requires a prior publish entry for the exact evaluation ID and rechecks the gate, recorded override and lineage. Legacy entries lacking that ID require fresh publication. History is application-managed JSON and is mutable by a sufficiently privileged database writer.

GET `/api/releases` describes registry state (including live `artifact_available` and `serving_mode`). GET `/api/models` lists authorized chat model choices separately from source scope (`auto`, `retrieval_only`, `shared`, and active `tenant:<run_id>` releases). Verified tenant adapter weights are persisted immutably under `data/tenant_adapters/<tenant>/<dataset>/<run>/<sha256>/` outside Git and frontend public directories via [adapter_store.py](backend/app/services/adapter_store.py). [AdapterManager](ml/inference/adapters.py) shares one pinned offline `Qwen/Qwen2.5-1.5B-Instruct` base on Apple MPS with a bounded LRU cache (`max_loaded_adapters=4`), single-lock serialization preventing cross-tenant adapter races, and explicit eviction on publish replacement, rollback, retire, cancel, and source deletion. Chat responses report honest `serving_mode` (`tenant_adapter`, `shared_model`, `extractive_only`, `calculator`, `guard`, `fallback_extractive`), `model_version`, and `fallback_reason`. Saved turns preserve actual `model_version` and `serving_mode` while stripping transient `active_adapter`. Soft deletion cannot recall downloads or erase frozen snapshots. See [release and deletion examples](README.md#release-api-examples).
