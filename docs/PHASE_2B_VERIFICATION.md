# Phase 2B verification and resumable checkpoint

**Phase 2 remains incomplete and is not approved.** The 14 scenarios numbered 1–10 and 13–16 remain unimplemented; scenario 18 has only a short-history case and lacks the required observable anomaly and indistinguishable mechanisms. The marketing/acquisition funnel, experience-driven customer lifecycle, method-specific gateway behavior, comprehensive validation, scenario-specific statistical tests and production-strength isolation also remain open. Phase 3 has not started.

Implemented during this batch: multi-line baskets, paise-based item/order discount allocation, partial returns, a weekly replenishment and chronological stock-depletion ledger, persisted snapshot approval/revocation, manifest/table checksum verification, UCI approval, a bounded approved-table count interface, basic structured validation findings, and additional tests. No analytical engine was marked available. See BUSINESS_PROCESS_SIMULATION and SNAPSHOT_LIFECYCLE for limitations.

| Profile / approved snapshot ID | Orders | Items | Customers | Products | Inventory rows | Payments | Sessions | Shipments | Returns |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Test `149810ee-b691-4742-a026-3d0ac36ef62a` | 500 | 817 | 200 | 50 | 146,200 | 547 | 1,000 | 478 | 34 |
| Demo `c77ca11d-023a-411b-81fe-3854cab86397` | 10,000 | 16,055 | 3,000 | 300 | 877,200 | 10,787 | 20,000 | 9,724 | 744 |
| Full `ff1c53df-ace2-45d0-835d-1bde3545b062` | 100,000 | 161,607 | 20,000 | 1,000 | 2,924,000 | 107,958 | 200,000 | 97,036 | 7,375 |

Each has 8,772 marketing rows. Seed 20261127, configured order window [2023-01-01, 2025-01-01) Asia/Kolkata. Test/demo/full generation to manifest took 1.039/3.626/22.451 seconds; Parquet files totaled 241,929/1,928,713/15,380,481 bytes; recorded generation peak working sets were 164,450,304/268,861,440/586,686,464 bytes. Including persisted validation and approval, total wall times were 2.005/7.415/42.236 seconds and process peaks were 203,243,520/424,202,240/1,116,266,496 bytes. Dictionary-backed inventory dimensions reduced the full generation-stage peak from 1,383,686,144 bytes in the prior multi-item ledger run; these are individual observed runs, not controlled benchmarks.

Full basket counts for 1/2/3/4 lines: 57,637/27,194/11,094/4,075. DuckDB independently found zero line-to-payment mismatches, zero order-discount allocation mismatches, zero ledger balance mismatches and zero negative closing balances; it counted 28 zero-availability inventory days, 18 substituted-demand units, and 2,846 partial-unit returns of 7,375 returns. These are integrity and descriptive checks, not experimental performance.

Test-profile scenarios executed with evaluator seed 42: 11 missing (`2c2a1777-e47a-4b80-9a25-7d0500fcb628`), 12 duplicate (`7890ea4c-1c3b-46be-b047-41c5cd151d80`), 17 no injected disruption (`5fddd495-1e77-4ed9-b513-ed693d5cc6af`), and 18 short history (`4397d80a-617f-4b03-a2d5-e72f9eb19438`). Expected corruption remains visible and is approved only under the limited exception policy. The short-history case is not sufficient to satisfy the full scenario-18 acceptance condition. No full-profile scenarios were verified. The other 14 cases have no executable acceptance test; consult SCENARIO_CATALOG.

Reproducibility tests compare all generated tables for the same small configuration and verify different-seed variation. They do not yet prove separate independent random streams or full-scale replay. Thirty-four obsolete snapshots were revoked without deletion. Tests exercise unknown/unapproved, table-tampered, manifest-tampered, and revoked rejection; same-user direct file access remains possible. Approval records carry a rule version; changing the version requires revalidation.

UCI archive SHA-256 `572e36277c2390fbfde10664750731e0a86f55e33470d91919085f0408e67bfb`; workbook SHA-256 `bcbe73b35f5b7babf197fb0cb983a11f5d9ff929078d4aa53d171b1f2df2e980`. Independent DuckDB count: 1,067,371 rows, 22,950 negative quantities and 243,007 missing customer IDs. Existing snapshot `a03deed4-d80c-4b89-b6f7-b8ee9025033d` is approved under the limited real-source checks; no re-download occurred.

Final checks: backend 27 passed, 1 PostgreSQL test skipped, 85% coverage (854 statements, 128 missed); one existing Starlette/httpx deprecation warning. Ruff lint and format passed for backend and offline helper. Frontend ESLint, type check, 2 Vitest tests and production build passed; Playwright 1 live-browser test passed. PostgreSQL authenticated integration and Docker execution remain unverified. No commits or remote were created.

## Acceptance gate

1. Ten tables: generated. 2. Three profiles: generated and passed implemented checks. 3. Full counts: met. 4. Multi-item baskets: implemented and checked. 5. Required business processes: **incomplete**. 6. All 18 scenario verifications: **incomplete, four preliminary variants only**. 7. Insufficient evidence: **incomplete**. 8. Comprehensive integrity: **incomplete**. 9. Expected defects: preserved for two variants. 10. Unexpected defects: rejected for implemented rules, not comprehensively proven. 11. Reproducibility: partial. 12. Local approval/revocation: implemented within documented limitations. 13. Isolation: guardrails only, not OS security. 14. UCI: verified with scope above. 15. Approved DuckDB read: verified. 16. Regression tests: passed with one skip. 17. Documentation: updated to report the incomplete state. 18. Phase 3: not started.

## Resume precisely

1. Replace the order-first/session-afterwards flow in `backend/app/datasets/synthetic.py` with time-ordered marketing → sessions → acquisition/conversion → order creation, and update customer propensity only from previously available experience. Separate seeded random streams. Preserve exact baseline conditioning but allow scenario volumes to vary.
2. Extend `experiments/scenarios/` with process-level interventions and executable comparative validations for scenarios 1–10 and 13–16; implement a true anomaly with observational ambiguity for 18. Do not put scenario configuration or truth in runtime manifests or imports.
3. Finish `backend/app/datasets/validation.py` rule identifiers, measured affected counts, type/domain/temporal checks, demand and inventory lifecycle checks, and independent scenario-specific validation. Harden registry exception authorization and add PostgreSQL adapter later rather than presenting local controls as production security.
4. Regenerate test/demo/full and all 18 appropriately sized scenario profiles, revoke the superseded snapshots without deleting them, run full regression and security tests, measure complete-process resource use, and update every acceptance criterion with evidence before claiming completion.
