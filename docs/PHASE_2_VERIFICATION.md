# Phase 2 verification — incomplete

**Superseded by PHASE_2B_VERIFICATION.** The results and snapshot IDs below record the earlier implementation; the corresponding snapshots are now revoked. Phase 2 remains incomplete.

Phase 2 is **not complete**. Four of 18 scenarios exist and have been exercised; the remaining 14, full temporal/financial/schema validation, complete business-process relationships, exhaustive isolation controls and independent scenario acceptance remain outstanding. Phase 3 has not started. All 13 analytical engines remain planned. The counts and results below are measured, not performance of any analytics engine.

Final corrected baselines use seed 20261127 and configured order window [2023-01-01, 2025-01-01) Asia/Kolkata. Earlier flawed snapshots were revoked, not deleted; see DATASET_VALIDATION. Parquet storage excludes manifest and local raw source; peak working set is whole-process Windows measurement.

| Profile | Opaque snapshot ID | Actual order timestamp range, Asia/Kolkata | Generation time | Parquet bytes | Peak working set bytes |
|---|---|---|---:|---:|---:|
| Test | `08c98caa-fab8-43e3-b440-eb9f83aecb4c` | 2023-01-01 07:42:20 – 2024-12-27 17:38:30 | 1.732 s | 222,978 | 153,632,768 |
| Demo | `6a2a7137-9fd6-42f4-914c-4a529bbe73da` | 2023-01-01 01:52:57 – 2024-12-31 23:59:57 | 5.695 s | 1,566,737 | 435,982,336 |
| Full | `cffbe6a2-e0c5-426f-b964-32c016ea1f59` | 2023-01-01 00:00:05 – 2024-12-31 23:46:57 | 31.473 s | 12,678,861 | 1,325,953,024 |

Peak measurements are process-wide and not isolated incremental usage. The demo generator's measured working set is close to a 512 MB hosting tier; generation should be performed offline and hosting resources measured separately.

| Table | Test | Demo | Full |
|---|---:|---:|---:|
| customers | 200 | 3,000 | 20,000 |
| products | 50 | 300 | 1,000 |
| orders | 500 | 10,000 | 100,000 |
| order_items | 500 | 10,000 | 100,000 |
| payments | 540 | 10,769 | 108,093 |
| inventory | 146,200 | 877,200 | 2,924,000 |
| marketing | 8,772 | 8,772 | 8,772 |
| website_activity | 1,000 | 20,000 | 200,000 |
| logistics | 486 | 9,729 | 96,940 |
| returns | 23 | 431 | 4,488 |

The official UCI archive was downloaded 2026-11-27, SHA-256 `572e36277c2390fbfde10664750731e0a86f55e33470d91919085f0408e67bfb`. Workbook SHA-256 `bcbe73b35f5b7babf197fb0cb983a11f5d9ff929078d4aa53d171b1f2df2e980`. Actual ingestion took 147.973 seconds and wrote 10,375,179 bytes of Parquet; DuckDB counted 1,067,371 rows, including 22,950 negative quantities. The original two-sheet workbook and attribution are described in REAL_WORLD_DATASET.

Backend: 20 passed, 1 PostgreSQL-dependent test skipped, 84% coverage (606 statements, 99 missed), with one existing Starlette/httpx deprecation warning. Ruff lint and format checks passed for backend and offline scenario code. The local frontend regression passed ESLint, TypeScript, 2 Vitest tests and production build; Playwright passed 1 live-browser test. PostgreSQL integration remains skipped without credentials; Docker Engine remains unavailable. All generated data, source data, truth and profiles are ignored by Git. No commit, push or Phase 3 work was performed.

Acceptance status: ten tables generated (**partial**, target process relationships and complete constraints still missing); test/demo/full baselines generated (**pass**, for implemented checks); full count targets (**pass**); 18 scenarios (**fail: 4 of 18**); clean-baseline integrity (**pass for implemented checks only**); expected corruption (**pass for the two implemented cases**); seeded logical reproducibility (**pass on small in-memory test, not full-scale repeated replay**); runtime manifests and isolation (**partial; no labels in tested manifests, no OS identity separation**); Parquet/DuckDB (**pass**); UCI ingestion (**pass**, source schema and row preservation); capability limits (**documented**); regression tests (**pass with one infrastructure skip**); documentation (**updated but phase incomplete**); existing engineering smoke (**pass**); Phase 3 (**not started**).
