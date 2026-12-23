# Security review for the local demo

Use only on a trusted loopback host. The demo administrator has a public starter password. Keep the API, UI and database off public networks. This review maps repository controls and gaps. No penetration test or compliance certification is claimed.

## Trust boundaries

The browser sends a session cookie to [Next.js](frontend/app/api/%5B...path%5D/route.ts). [FastAPI](backend/app/api/auth.py) resolves the current actor in a database transaction. Group membership and PostgreSQL policies limit tenant reads. The ingestion worker has broader access across tenants. The owner role is reserved for setup and test databases. A compromised worker or database owner could expose multiple tenants.

Treat uploaded files, retrieved passages, user questions, model output and returned notebook artifacts as untrusted. A Studio snapshot contains private data. Before any external transfer obtain explicit permission covering that data and destination. Cancellation cannot recall a download.

## Web application controls

IDs follow the [OWASP Top 10 for web applications, 2025](https://owasp.org/Top10/2025/).

| ID | Current control | Outstanding work |
|---|---|---|
| A01 | Live roles, explicit tenant filters, group policies and owner-only chat history | Exercise revocation during concurrent exports and long sessions |
| A02 | Loopback launch defaults and an API route allowlist | Harden deployment settings and remove demo provisioning before hosting |
| A03 | Python and npm lockfiles, pinned model revision | Scan dependencies, record build provenance and review upgrades |
| A04 | Argon2 password hashes and signed JWTs | Add TLS, secure cookies, managed keys and storage encryption |
| A05 | Separate database roles and explicit review before queueing | Isolate parsers and limit worker access |
| A06 | Parameterized database queries and plain-text rendering | Expand malicious file and input tests |
| A07 | Expiring credentials, login throttling and HttpOnly cookies | Logout clears the cookie only. Add token revocation and stronger account controls |
| A08 | Source digests and immutable run inputs | Authenticate artifact producers and verify deployment lineage |
| A09 | Request IDs and restricted audit writes | Centralize redacted logs, retention and alerting |
| A10 | Bounded retries, validation errors and unavailable-service responses | Test partial outages, timeout handling and recovery |

## Model and retrieval controls

IDs follow the [OWASP Top 10 for LLM applications, 2025](https://genai.owasp.org/llm-top-10/).

| ID | Current control | Outstanding work |
|---|---|---|
| LLM01 | Suspicious instruction filtering and evidence checks | Test indirect, multilingual and obfuscated instructions |
| LLM02 | Masking, scoped sources and access rechecks | Test residual personal data and adapter memorization |
| LLM03 | Pinned base model, offline inference and artifact checksums | Verify hosted environment provenance |
| LLM04 | Quote matching, reviewer approval and reserved questions | Screen semantic duplicates and coordinated poisoning |
| LLM05 | Plain text, source verification and deterministic arithmetic | Verify claims in paraphrases before enabling them |
| LLM06 | Model has no publishing, upload or training authority | Preserve server-side authorization for future actions |
| LLM07 | Hidden instruction request checks | Keep credentials out of prompts and expand disclosure tests |
| LLM08 | Group filters and separate shared retrieval | Test index updates and cache invalidation after revocation |
| LLM09 | Explicit partial replies, checked citations and calculator outputs | Improve answer coverage and independently grade support |
| LLM10 | Request and upload bounds, local throttling and Studio limits | Add shared quotas, backpressure and per-tenant budgets |

## Verification and incident response

Run the [documented checks](README.md#verification). Review [tenant isolation](backend/tests/test_postgres.py), [history](backend/tests/test_conversations.py), [Studio](backend/tests/test_studio.py) and the [browser workflow](frontend/tests/workspace.mjs). The [evaluation](docs/evaluation.md) describes limited safety probes.

If an unauthorized disclosure is suspected, stop serving the affected instance and suspend handoffs. Preserve request IDs, timestamps and restricted audit records. Notify the responsible owner through an approved private channel. Determine affected tenants, sources, downloads and adapters. Rotate exposed credentials, invalidate sessions and quarantine affected artifacts. Verify isolation before restoring access. Do not paste customer content or credentials into public issues.
