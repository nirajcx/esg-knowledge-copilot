# Verification record · 24 December 2026

**Decision.** The application is suitable for a supervised local demo. Model promotion remains blocked. The [assignment matrix](assignment_compliance_matrix.md) maps requirements to implementation. The [submission checklist](submission_checklist.md) tracks delivery.

## Original inputs

Original brief `PS_Assignment_Enterprise_Domain_Foundation_Model_Knowledge_Copilot.docx` (`SHA-256: c710f845970a516bdf9d4ff30f9525256b9799e7b20c1b92627853c4ad0e435a`) and `PS_Assignment_Ref_Files.zip` (`SHA-256: 1baa39edc9666f94c449ef0d2a9cd8b17713ca36054b8d04b23ac71200a2238c`, all 9 members verified), compared against working tree through the Priority 14 review.<br>

## Checks performed

| Check | Command / Scope | Measured Result |
|---|---|---|
| Ruff lint & formatting | `uv run --locked ruff check . && uv run --locked ruff format --check .` | **Passed** (`180 files already formatted`) |
| Default backend/ML suite | `uv run --locked pytest -q` | **372 passed, 35 skipped** including V3 and V4 notebook checks |
| Final PostgreSQL suite | `ESG_TEST_POSTGRES=1 uv run --locked pytest -q` | 403 passed, 4 skipped |
| Full offline integration | PostgreSQL, BGE, MPS | 405 passed, browser skipped before the final clause-ranking fix |
| Browser E2E | Isolated production build, API 8198 and frontend 3198 | Chrome passed separately, including HTTP errors, float preservation and byte-exact downloads |
| Frontend TypeScript & build | `npm --prefix frontend run check && npm --prefix frontend run build` | **Passed** (Next.js 16.4.6 production build) |
| Alembic migration and drift | Persistent demo and disposable test databases | 0010 at head, no drift |
| Static notebooks | AST syntax, `nbformat == 4`, empty outputs, safety switches `False` | **6 notebooks checked OK** (`4` repo + `03_sft_v3` + `03_sft_v4`; `04_tenant_adapter.ipynb`: `7276eb7e...20bd`) |
| OpenAPI contract | `create_app().openapi()` | **OpenAPI 3.1.0, 49 paths** |
| Original reference integrity | SHA-256 on Downloads DOCX & ZIP | **Exact match** (`c710f845...435a` and `1baa39ed...238c`; all 9 ZIP members verified) |
| Lockfile and package audit | uv lock, pip-audit, npm audit | See [security review](../SECURITY.md#dependency-review) |
| Tracked secrets & private artifacts | `git ls-files` + `git grep` | **`0` private files, `0` secrets/keys/tokens, `0` hardcoded `/Users/` paths in code** |

## Reproduction and scope

- The default suite and frontend checks also passed in a separate copy containing source files only. With cached dependencies, `make setup-all` initialized a fresh Docker database, Alembic reached 0010 and API readiness returned HTTP 200. The temporary database was removed.
- The isolated Chrome run exercised a failed export, an integer-valued float and two authenticated downloads. The downloaded files matched the response bodies. The restarted preview served the updated page bundle.
- The [serving experiment](end_to_end_verification.md) checked model switching. The [paired application and Run B checks](evaluation.md#priority-14-verification) measured different behaviors. A completed comparison can contain zero candidate calls.
- The [scaling benchmark](../SCALING.md) tests authenticated in-process requests. It excludes real network streaming, GPU generation and sustained load.
- Secret patterns and exact-text checks are limited to the inspected files and known inputs. Review the final handoff separately.

## Release decision

The [V3/V4 experiments](sft_v3_readiness.md) failed strict multi-record scoring. The [updated guard](evaluation.md#guard-replay) rejected known negatives, but unseen performance remains unmeasured. The [recovery record](../TRAINING.md) separates the earlier fresh-base restart from the later shared-parent run. Independent reviewers have not graded the pending packets. These limits rule out a claim of improved tenant accuracy or production readiness.
