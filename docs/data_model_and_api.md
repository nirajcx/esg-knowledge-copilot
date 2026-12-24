# Data model and API guide

The [application diagram](../ARCHITECTURE.md) shows request flow. The [offline OpenAPI contract](openapi.json) lists 49 paths from FastAPI. With the backend running, open [Swagger UI](http://127.0.0.1:8000/docs) or [the live schema](http://127.0.0.1:8000/openapi.json). The browser uses a narrower proxy allowlist and an HttpOnly cookie. The examples below target the local FastAPI service directly.

## Ownership and persistence

This diagram shows logical ownership. See [SQLAlchemy models](../backend/app/db/models.py) and migrations through 0010 for keys, indexes and policies.

```mermaid
erDiagram
  ORGANIZATIONS ||--o{ ACCOUNTS : contains
  ORGANIZATIONS ||--o{ DATASETS : owns
  DATASETS ||--o{ SOURCE_FILES : versions
  SOURCE_FILES ||--o{ PASSAGES : yields
  ACCOUNTS ||--o{ CONVERSATIONS : starts
  CONVERSATIONS ||--o{ CHAT_TURNS : contains
  CHAT_TURNS ||--o{ FEEDBACK_REVIEWS : informs
  DATASETS ||--o| STUDIOS : scopes
  DATASETS ||--o{ TRAINING_RUNS : scopes
  TRAINING_RUNS ||--o{ CANDIDATE_EVALUATIONS : compares
  DATASETS ||--o| ACTIVE_RELEASES : selects
```

| Records | What to inspect |
|---|---|
| organizations, accounts, datasets | Organization membership, separate admin role and Finance flag, and dataset access group. The server derives identity from authenticated state. |
| source_files, passages | File version, digest, processing lease, warnings and status. A passage can reference a page, section, sheet or row and contain structured fields and a BGE vector. |
| conversations, chat_turns | Account history and turn order. Source visibility must still hold when reopening a turn. |
| feedback_reviews | A flag can lead to an editable draft after review. Approval is a separate decision. |
| studios, training_runs | Workspace reservations and mutable examples are separate from a run's frozen snapshot, configuration, digest and report. |
| candidate_evaluations, active_releases | Evaluation status and release selection are separate. A candidate can exist without serving traffic. |
| chat_usage_events, audit_events | Operational counters and action history have different purposes. Use request IDs to investigate a result. |

## Short reproducible API session

Run `make backend`. For a source-backed example, upload the synthetic retention.txt from the reviewer package to Staff and wait for Ready. Use Swagger's **Authorize** control with the returned access token. Credentials come from the ignored local account file. Values in angle brackets are placeholders. Responses below show selected fields.

1. Check `GET /health/ready`. Expect HTTP 200 and `{"status":"ready","database":"ok"}`.
2. Send `POST /api/auth/login` with `{"username":"admin","password":"<local password>"}`. Expect `{"access_token":"<token>","token_type":"bearer"}`. Send subsequent direct requests with the Authorization header set to Bearer followed by the token.
3. Read `GET /api/datasets` and select an accessible Staff ID. The response is a list with entries such as `{"id":"<uuid>","name":"Staff","access_group":"staff"}`.
4. To upload through the API, use `POST /api/datasets/{dataset_id}/files` with a multipart file. Poll `GET /api/jobs/{job_id}` with the returned ID before asking a question.
5. Send the following JSON to `POST /api/chat`.

```json
{
  "scope": "tenant",
  "model": "retrieval_only",
  "question": "How long are audit logs kept?"
}
```

A response from the synthetic fixture includes the following fields.

```json
{
  "status": "answered",
  "answer": "Retention period: 18 months. [S1]",
  "used_generator": false
}
```

Open the first source using its returned URL under the same identity. A resolvable link proves access. Compare the claim with the text to establish support. Repeat with an unrelated organization and expect no access. A reader attempting an administrator upload should receive HTTP 403.

## Additional workflows

| Goal | API entry points | Expected observation |
|---|---|---|
| Inspect evidence | POST /api/search, GET /api/files/{file_id}/view | Search respects group visibility. View returns cleaned text. |
| Check arithmetic | POST /api/calculations, POST /api/chat | Inspect helper inputs, factor origin, units and citations. A missing region can require clarification. |
| Save a follow-up | POST /api/conversations, POST /api/conversations/{conversation_id}/messages | History is scoped to the account. |
| Inspect a training plan | GET /api/studio/{dataset_id}/pipeline, POST /api/studio/{dataset_id}/split/preview | Check eligible parents, quotas and split sufficiency before queueing. |
| Check serving | GET /api/models, GET /api/releases | Distinguish available models from released tenant versions. |

Use the [Studio guide](training_studio.md) for state-changing actions. Do not publish a version simply to demonstrate the controls.
