# Historical acceptance audit · adapter loading

This checkpoint predates automatic splitting, tenant quotas and organization analytics. Use the [current verification audit](final_submission_audit.md) for submission decisions.

The offline preview test exposed a discrepancy after inference moved into the adapter manager. The model was loaded, but the preview still inspected the standalone field. [LocalGenerator](../backend/app/api/search.py) now exposes the active backend through its model property. The targeted PostgreSQL/MPS test passed after that correction.

The [serving experiment](end_to_end_verification.md) records how adapter identity was checked. Earlier full-suite totals and the original requirement assessment remain in Git history.
