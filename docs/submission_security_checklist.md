# Submission Security & Production-Readiness Checklist

**Date:** 24 December 2026<br>
**Scope:** Local codebase review, lockfile consistency, secret scan, retention/purge dry-run tooling, and synthetic load test baseline. **No compliance certification, penetration test completion, or production readiness is claimed.**

## 1. Secret & Credential Hygiene
- [x] Tracked-file regex scan found **zero** private keys, AWS keys, or API tokens (`git grep`).
- [x] Removed the hardcoded public starter password from [seed_demo.py](../scripts/seed_demo.py); fresh installs now generate unique 20-byte URL-safe random credentials via `secrets.token_urlsafe(20)` stored in ignored `data/demo-accounts.json` (`0600`).
- [x] Verified in [test_demo.py](../backend/tests/test_demo.py) that generated admin passwords are unique, high-entropy, and hashed with Argon2id.
- [x] `.env`, `data/`, weights, checkpoints, evaluation outputs, and `*.safetensors` / `*.pt` are gitignored.

## 2. Authorization, RLS & Tenant Isolation
- [x] Every tenant table uses composite `(tenant_id, ...)` foreign keys and PostgreSQL Row-Level Security (`esg_api` role cannot read other tenants' rows, original file bytes, `password_hash`, `answer_key`, or `records`).
- [x] `GET /api/overview` scopes counts strictly to `owner_id == user.id` and `tenant_id == user.tenant_id`.
- [x] `GET /api/models` and `POST /api/chat` recheck live dataset visibility and active release status on every request; cross-tenant and cross-group explicit `model="tenant:<id>"` requests return `404`.
- [x] `AdapterManager` holds a single lock across adapter load, `set_adapter`, `active_adapter` verification, `generate`, and `delete_adapter`, preventing concurrent cross-tenant switching races.
- [x] Hardened publication gates reject stale evaluations (`enforce_baseline=True`), non-overridable hard blockers (`safety_or_support`, `citation`, `no_correct_cases`, `pii_leakage`, `cross_tenant_leakage`, `prompt_injection`, `source_integrity`), and mark manual imports `self_reported: true`.

## 3. Artifact Storage & Retention / Purge
- [x] Tenant LoRA adapters stored outside Git and `frontend/public` in `data/tenant_adapters/<tenant>/<dataset>/<run>/<sha256>/` with `0700`/`0600` permissions, atomic temp-dir write + `fsync` + `os.replace`, symlink/traversal rejection, strict `adapter_config.json` and safetensors envelope validation, and SHA-256 verification on both store and load.
- [x] Soft deletion (`DELETE /api/files/{id}`) immediately hides passages via RLS, auto-retires dependent candidate/published runs, auto-cancels queued/exported runs, unlinks `active_releases`, rejects dependent drafts, and evicts cached adapters from memory.
- [x] Added dry-run-by-default [retention_purge.py](../scripts/retention_purge.py) identifying eligible retired/cancelled local adapter artifacts for cleanup without deleting anything unless `--execute` is explicitly supplied, and unconditionally excluding any `run_id` / `previous_run_id` referenced by `ActiveRelease`.
- [ ] **Production gap:** Physical object-storage blob purge / crypto-shredding of soft-deleted `source_files.content` and backup retention schedules.

## 4. Dependency & Lockfile Verification
- [x] `uv lock --check` verifies Python lockfile consistency against `pyproject.toml` (see the [verification audit](final_submission_audit.md)).
- [x] `frontend/package-lock.json` is committed and pinned; `npm --prefix frontend run check && npm --prefix frontend run build` passes.
- [ ] **Production gap:** Automated CI CVE scanning (`pip-audit`, `npm audit`, SBOM generation) against an approved vulnerability feed.

## 5. OWASP Coverage Summary
- **OWASP Top 10 Web (2025):** Mapped in [SECURITY.md](../SECURITY.md) (`A01–A10`).
- **OWASP API Security Top 10 (2023):** Mapped in [SECURITY.md](../SECURITY.md) (`API1–API10`).
- **OWASP Top 10 for LLM Applications (2025):** Mapped in [SECURITY.md](../SECURITY.md) (`LLM01–LLM10`).
- [ ] **Production gaps remaining:** TLS/HSTS, OIDC/SSO + MFA, server-side token revocation, shared Redis/gateway rate limiting, antivirus/sandboxed parser subprocesses, KMS encryption at rest, centralized OpenTelemetry tracing, and external penetration testing.

## 6. Capacity and isolation

See the [repeated local benchmark and proposed deployment test](../SCALING.md). The local search check validates returned filenames against the tenant fixture. It does not test production abuse protection.

### Follow-up verification

The earlier offline check was superseded by the [online dependency review](../SECURITY.md#dependency-review). CI scanning and separate hosted environment review remain open. The retention dry run reported zero eligible artifacts and zero removals.
