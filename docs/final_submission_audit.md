# Verification record · 24 December 2026

**Decision.** The application is suitable for a supervised local demo. Model promotion remains blocked. The [assignment matrix](assignment_compliance_matrix.md) maps requirements to implementation. The [submission checklist](submission_checklist.md) tracks delivery.

## Original inputs

Original brief `PS_Assignment_Enterprise_Domain_Foundation_Model_Knowledge_Copilot.docx` (`SHA-256: c710f845970a516bdf9d4ff30f9525256b9799e7b20c1b92627853c4ad0e435a`) and `PS_Assignment_Ref_Files.zip` (`SHA-256: 1baa39edc9666f94c449ef0d2a9cd8b17713ca36054b8d04b23ac71200a2238c`, all 9 members verified), compared against working tree through the Priority 14 review.<br>

## Checks performed

| Check | Command / Scope | Measured Result |
|---|---|---|
| Ruff lint & formatting | `uv run --locked ruff check . && uv run --locked ruff format --check .` | **Passed** (`182 files already formatted`) |
| Default backend/ML suite | `uv run --locked pytest -q` | **`392 passed, 35 skipped`** (includes `test_dev_failure_regressions`, `test_verification_controls`, `test_multi_document_grounding`, `test_production_readiness`, `test_benchmark_v2`) |
| PostgreSQL integration suite | `ESG_TEST_POSTGRES=1 uv run --locked pytest -q` | **`423 passed, 4 skipped`** |
| Archived guard replay | `uv run --offline --locked python -m ml.evaluation.replay_guard` | **`20/20` controls, `0/10` neg leaks**, `10/10` single, `3/10` multi repair (V3 & V4) |
| 50-case paired API regression | `application-20261224T123539059679Z` vs `122907219638Z` | **`0` answer, status or ordered evidence differences** across 100 base+sft responses (`39/40`, `48/50`, `59/59` links, `0` gen) |
| Browser E2E (prior isolated run) | Isolated production build, API 8198 and frontend 3198 | Chrome passed separately, including HTTP errors, float preservation and byte-exact downloads |
| Frontend TypeScript & build | `npm --prefix frontend run check && npm --prefix frontend run build` | **Passed** (`tsc --noEmit` + Next.js 16.4.6 build in `730ms`) |
| Alembic migration and drift | `alembic current && alembic check` | **`0010 (head)`**, `No new upgrade operations detected.` |
| Static notebooks | AST syntax, `nbformat == 4`, empty outputs, safety switches `False` | **`4` repo + `5` ignored notebooks checked OK** (`0` issues; `04_tenant_adapter.ipynb`: `7276eb7e...20bd`) |
| OpenAPI contract | `create_app().openapi()` | **OpenAPI 3.1.0, `49` paths** |
| Original reference integrity | SHA-256 on Downloads DOCX & ZIP | **Exact match** (`c710f845...435a` and `1baa39ed...238c`; all 9 ZIP members verified) |
| Lockfile and package audit | uv lock, pip-audit, npm audit | See [security review](../SECURITY.md#dependency-review) |
| Tracked secrets & private artifacts | `git ls-files` + regex scan | **`209` tracked files, `0` private files, `0` secrets/keys/tokens, `0` `/Users/` paths** |
| Tracked markdown links | All `33` tracked `.md` files | **`0` broken links** |

## Reproduction and scope

- The default suite and frontend checks also passed in a separate copy containing source files only. With cached dependencies, `make setup-all` initialized a fresh Docker database, Alembic reached 0010 and API readiness returned HTTP 200. The temporary database was removed.
- The isolated Chrome run exercised a failed export, an integer-valued float and two authenticated downloads. The downloaded files matched the response bodies. The restarted preview served the updated page bundle.
- The [serving experiment](end_to_end_verification.md) checked model switching. The [paired application and Run B checks](evaluation.md#priority-14-verification) measured different behaviors. A completed comparison can contain zero candidate calls.
- The [scaling benchmark](../SCALING.md) tests authenticated in-process requests. It excludes real network streaming, GPU generation and sustained load.
- Secret patterns and exact-text checks are limited to the inspected files and known inputs. Review the final handoff separately.

## Release decision

The [V3/V4 experiments](sft_v3_readiness.md) failed strict multi-record scoring. The [updated guard](evaluation.md#guard-replay) rejected known negatives, but unseen performance remains unmeasured. The [recovery record](../TRAINING.md) separates the earlier fresh-base restart from the later shared-parent run. Independent reviewers have not graded the pending packets. These limits rule out a claim of improved tenant accuracy or production readiness.
