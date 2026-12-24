# Security review for the local demo

Use only on a trusted loopback host. Fresh local demos generate random 20-byte passwords stored in ignored `data/demo-accounts.json` (`0600`) with no hardcoded default password. Keep the API, UI and database off public networks. This review maps repository controls and gaps. No penetration test or compliance certification is claimed.

## Trust boundaries

The browser sends a session cookie to [Next.js](frontend/app/api/%5B...path%5D/route.ts). [FastAPI](backend/app/api/auth.py) resolves the current actor in a database transaction. Group membership and PostgreSQL policies limit tenant reads. The ingestion worker has broader access across tenants. The owner role is reserved for setup and test databases. A compromised worker or database owner could expose multiple tenants.

Treat uploaded files, retrieved passages, user questions, model output and returned notebook artifacts as untrusted. A Studio snapshot contains private data. Before any external transfer obtain explicit permission covering that data and destination. Cancellation cannot recall a download.

## Web application controls

IDs follow the [OWASP Top 10 for web applications, 2025](https://owasp.org/Top10/2025/).

| ID | Current control | Outstanding work |
|---|---|---|
| A01 | Live roles, explicit tenant filters, group policies, owner-only chat history and RLS on `candidate_evaluations` / `active_releases` | Exercise revocation during concurrent exports and long sessions |
| A02 | Loopback launch defaults and an API route allowlist | Harden deployment settings and remove demo provisioning before hosting |
| A03 | Python and npm lockfiles, pinned model revision | Scan dependencies, record build provenance and review upgrades |
| A04 | Argon2 password hashes and signed JWTs | Add TLS, secure cookies, managed keys and storage encryption |
| A05 | Parameterized database queries and plain-text rendering | Expand malicious file and input tests |
| A06 | Separate database roles, explicit review before queueing and RLS-constrained soft-delete (`status='deleted'`) | Isolate parsers, limit worker access and add physical blob purge/crypto-shredding |
| A07 | Expiring credentials, login throttling and HttpOnly cookies | Logout clears the cookie only. Add token revocation and stronger account controls |
| A08 | Source digests, immutable run inputs, hard evaluation gates, lineage freshness checks, auto-retirement on source deletion, immutable SHA-256-verified tenant adapter storage (`0700`/`0600`, no symlinks, safetensors/JSON config only) and explicit cache eviction on rollback/retire/delete | Authenticate external artifact producers and add cryptographic signing for multi-node deployments |
| A09 | Request IDs and restricted audit writes | Centralize redacted logs, retention and alerting |
| A10 | Bounded retries, validation errors and unavailable-service responses | Test partial outages, timeout handling and recovery |

## API security controls

IDs follow the [OWASP API Security Top 10, 2023](https://owasp.org/API-Security/editions/2023/en/0x11-t10/).

| ID | Risk | Current control | Outstanding work |
|---|---|---|---|
| API1 | Broken object level authorization | Composite `(tenant_id, dataset_id, ...)` foreign keys, `visible_datasets`/`visible_files` filters, owner-only conversation/feedback queries and PostgreSQL RLS on every tenant table (including `feedback_reviews` and `chat_usage_events`) | Expand automated tests across concurrent exports and future bulk endpoints |
| API2 | Broken authentication | Argon2id password verification, HS256 JWT with issuer/audience/expiry validation, active-account reload on each request, HttpOnly `SameSite=Strict` web cookie and dummy hash on unknown usernames | Add OIDC/SSO, refresh/revocation list and MFA for admin accounts |
| API3 | Broken object property level authorization | Explicit response fields and strict outer upload schema (nested evaluation extras ignored), deferred `password_hash`, `content`, `snapshot`, `answer_key` and `records` columns, column-level SQL `GRANT UPDATE` lists, scalar-only `chat_usage_events` (`implicit_returning=False`), no `owner_id` in admin feedback queue, and no client-controlled `role`/`tenant_id`/`status` | Review OpenAPI response models automatically in CI for accidental field exposure |
| API4 | Unrestricted resource consumption | `Content-Length` enforcement (8 KiB default, 128 KiB grades, 256 KiB eval upload, 12 MiB source upload), per-IP/user/tenant in-memory throttles, pagination caps (25–100), 100-example Studio cap and serialized local inference lock | Replace in-memory throttles with shared Redis/gateway quotas, token budgets and backpressure |
| API5 | Broken function level authorization | `Admin` dependency on upload, delete, Studio, feedback review, analytics, evaluation, publish and rollback routes; RLS `studio_admin`, `admin_delete_source`, `feedback_select` and `usage_admin_select` policies block analysts even on raw SQL; `GET /api/releases` exposes read-only labels | Add fine-grained publisher vs reviewer separation-of-duties roles so the uploader cannot self-approve |
| API6 | Unrestricted access to sensitive business flows | One open handoff per dataset, advisory locks on version allocation and Studio/delete transitions, hard blockers (`safety_or_support`, `citation`, `no_correct_cases`) never overridable, mandatory 20-char `override_reason` and rollback reason | Add CAPTCHA/SSO risk controls and anomaly alerts on repeated override attempts |
| API7 | Server side request forgery | No backend endpoint accepts arbitrary URLs to fetch; Next.js proxy allowlists `/api/*` paths; inference runs strictly offline | Keep outbound egress disabled for parsers and workers in production network policies |
| API8 | Security misconfiguration | `Cache-Control: no-store`, `X-Request-ID`, loopback defaults, random per-install demo passwords (`token_urlsafe(20)`), generic 422/503 error handlers, separate DB roles (`esg_api`, `esg_worker`, `postgres`) and safe `X-ESG-Client` CSRF header check on proxy | Enforce TLS/HSTS, tighten CORS/CSP, remove demo seeding for production and automate container hardening |
| API9 | Improper inventory management | Single FastAPI router registry with generated OpenAPI 3.1.0 schema (49 paths) and versioned Alembic migrations (`0001`–`0010`) | Add API deprecation headers, versioned `/api/v1` contract and automated spec diff checks |
| API10 | Unsafe consumption of APIs | No runtime calls to third-party LLM APIs; uploaded CSV/JSONL/JSON/safetensors validated strictly by size, schema, UTF-8, finite losses, header layout and SHA-256 before persistence | Add malware scanning, sandboxed parser subprocesses and SBOM/dependency CVE scanning in CI |

## Model and retrieval controls

IDs follow the [OWASP Top 10 for LLM applications, 2025](https://genai.owasp.org/llm-top-10/).

| ID | Current control | Outstanding work |
|---|---|---|
| LLM01 | Multi-word injection, jailbreak, repeat-above, chat-token and zero-width (`\u200b`–`\ufeff`) filtering plus evidence checks (`13/13` direct, `5/5` indirect synthetic probes blocked; `Vendor_Guidelines.pdf` p.2 dropped) | Test multilingual, encoded and novel semantic prompt injections |
| LLM02 | Masking (emails, secrets, Indian & North American phone formats, contact tables), scoped sources, access rechecks and soft-delete auto-retiring dependent runs | Test residual personal data, physical blob purge and adapter memorization |
| LLM03 | Pinned base model, offline inference and artifact checksums | Verify hosted environment provenance |
| LLM04 | Quote matching, reviewer approval, deterministic grouped splits with near-duplicate/source-group leakage checks, reserved questions, feedback-to-draft poisoning screening (`pending` only, never auto-trained) and blinded A/B evaluation with `generator_coverage` | Screen semantic paraphrases and coordinated poisoning |
| LLM05 | Plain text, source verification and deterministic arithmetic | Verify claims in paraphrases before enabling them |
| LLM06 | Model has no publishing, upload or training authority | Preserve server-side authorization for future actions |
| LLM07 | Hidden instruction request checks | Keep credentials out of prompts and expand disclosure tests |
| LLM08 | Group filters and separate shared retrieval | Test index updates and cache invalidation after revocation |
| LLM09 | Explicit partial replies, checked citations and calculator outputs | Improve answer coverage and independently grade support |
| LLM10 | Request and upload bounds, local throttling and Studio limits | Add shared quotas, backpressure and per-tenant budgets |

## Verification and incident response

Run the [documented checks](README.md#verification). Review [tenant isolation](backend/tests/test_postgres.py), [history](backend/tests/test_conversations.py), [Studio](backend/tests/test_studio.py) and the [browser workflow](frontend/tests/workspace.mjs). The [evaluation](docs/evaluation.md) describes limited safety probes.

If an unauthorized disclosure is suspected, stop serving the affected instance and suspend handoffs. Preserve request IDs, timestamps and restricted audit records. Notify the responsible owner through an approved private channel. Determine affected tenants, sources, downloads and adapters. Rotate exposed credentials, invalidate sessions and quarantine affected artifacts. Verify isolation before restoring access. Do not paste customer content or credentials into public issues.

## Dependency review

On 24 December 2026, the production frontend audit and the default Python runtime scan returned no known findings. Expanding the Python scan to development and Apple Silicon inference packages produced 11 advisory records across Accelerate 1.12.0 and Transformers 4.57.6. Some identifiers occurred more than once. These records describe package versions and do not establish that the application exposed the affected functions.

The revised local environment pins Accelerate 1.16.0, PEFT 0.22.0 and Transformers 5.27.1. A repeat scan found no known advisories among the 70 applicable Python packages, with no skipped entries. The full frontend npm audit reported zero findings. The uv lock includes other platform entries. These are point-in-time checks for this machine. Hosted notebook dependencies, OS packages and future disclosures need separate review. Do not load arbitrary adapters or checkpoints.

Recheck with networking enabled for public advisory metadata only.

```sh
uv export --locked --all-groups --no-emit-project --no-hashes --no-annotate --format requirements-txt > .cache/audit-requirements.txt
uvx pip-audit --disable-pip --no-deps -r .cache/audit-requirements.txt
npm --prefix frontend audit
```

The feedback queue stores explicit review submissions separately from private turns. Plain thumbs-up ratings contribute to counts without copying the question or answer. Ratings can change after conversion while the approved provenance stays fixed. New reviews track all cited tenant files for deletion checks. Changing or removing a cited source hides review text and blocks conversion. Existing snapshots and database retention remain separate from display authorization.
