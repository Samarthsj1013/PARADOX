# Testing

From the workspace root, `powershell -ExecutionPolicy Bypass -File scripts/check.ps1` runs backend lint/format/test/coverage and frontend lint/type/test/build. PostgreSQL integration test requires `POSTGRES_TEST_URL`; otherwise it is explicitly skipped. Run `npm.cmd run e2e` from frontend with a running backend and installed Playwright browser; the smoke test opens the real frontend and checks actual backend metadata. To use an installed Chrome instead of a Playwright-managed browser, set `$env:PLAYWRIGHT_CHROME_PATH = 'C:\Program Files\Google\Chrome\Application\chrome.exe'` in that terminal. `npm.cmd audit` checks frontend dependencies. CI definitions have not necessarily run remotely; see PHASE_1_VERIFICATION for actual results.

The static import test checks runtime Python imports against the experimental namespace. Backend container context is restricted to application and migrations. This is a guardrail, not proof against all dynamic imports or future deployment packaging mistakes; strengthen it when evaluator files exist.

Dataset-specific tests: from `backend`, run `..\.venv\Scripts\python.exe -m pytest tests/test_datasets.py`. Full backend suite and coverage use the command above. Tests use tiny deterministic fixtures and a locally constructed representative UCI workbook; they do not download the actual source. All 18 scenarios have observation-based acceptance tests; see SCENARIO_CATALOG and PHASE_2_FINAL_VERIFICATION.

Phase 2B tests include discount and payment reconciliation, inventory conservation, local approval/revocation, tamper rejection, and a static container-copy check. Actual latest counts and remaining scenario gaps are in PHASE_2B_VERIFICATION.


## Final Phase 2 update

Backend tests cover integrated scenarios, chronological feedback, observed intervention effects, optional-control isolation, partial-refund limits, seeded replay, registry approval and expected corruptions. See PHASE_2_FINAL_VERIFICATION for run counts and infrastructure-dependent skips.

Phase 3 focused tests: from backend run `..\.venv\Scripts\python.exe -m pytest -q tests/test_warehouse.py`. See PHASE_3_CHECKPOINT for actual results and remaining checks.

## Quality verification

From `backend`, run `..\.venv\Scripts\python.exe -m pytest -q tests/test_quality.py`. The frontend live quality test is `frontend/tests/quality.spec.ts` and requires the live API and an approved test snapshot. See PHASE_4_VERIFICATION for actual results.
