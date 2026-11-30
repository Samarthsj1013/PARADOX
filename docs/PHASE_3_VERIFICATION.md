# Phase 3 verification

Status: **INCOMPLETE — verification in progress**. Phase 4 has not started. The working checkpoint is PHASE_3_CHECKPOINT. The preliminary observations below are not yet a final acceptance decision.

Approved snapshot reads and schema-aware staging were exercised on test, demo, full and UCI. For 2024-01-01 to 2025-01-01, SQL gross sales were INR 674,937.15 / 12,527,686.24 / 122,744,658.94 respectively; regional and category group totals each reconciled to the corresponding total. Net revenue was INR 650,367.11 / 12,023,306.08 / 118,225,329.73. On 2024-02-01 to 2024-12-01 mature retention was 55/75, 1,056/1,326 and 8,622/9,394. For 2010-12-01 to 2011-12-01 UCI gross sales were GBP 10,466,744.514 and identified-customer retention 0.6356607310; missing customer IDs are excluded, not imputed. UCI source timestamps have no stated timezone. Five negative-price bad-debt adjustment rows are excluded from eligible sales with a warning. Gross profit and inventory metrics are unavailable for UCI.

A paired stock-constrained snapshot gave INR 214,548.68 gross sales and a 0.8318056 stockout rate versus INR 1,350,426.68 and 0.0001389 in its matched control. Two intentionally damaged approved snapshots returned data_quality_limited status with warnings, rather than silently repairing their observations.

In one sequential-process measurement, initialization was 258 / 177 / 265 / 113 ms for test/demo/full/UCI. The 2024 synthetic and 2010-12 through 2011-11 UCI revenue queries took 49 / 79 / 125 / 91 ms cold and 21 / 32 / 122 / 79 ms warm; twelve monthly buckets took 243 / 296 / 897 / 350 ms. Synthetic regional and category groups each returned four rows and reconciled; UCI country grouping returned 38 rows. UCI product output was limited to 50 rows and therefore is not an exhaustive reconciliation. Process peak working set in that sequential run reached 199,700,480 / 275,550,208 / 557,817,856 / 589,471,744 bytes cumulatively. These are local observations, not deployment guarantees.

An independent fixture checked multi-item sales 43, refunds 26, net revenue 17, gross profit 8, two eligible orders, AOV 21.5, payment attempt success 0.5, order-placement conversion 0.75 and return rate 0.5, with cancelled orders and multiple attempts. Additional checks cover selected ratio groups, SQL identifiers, filters, source adapters, replay, registry approval/revocation and timezone boundaries. The 30-second DuckDB timer does not cover registry hashing or untrusted external caller code. PostgreSQL authenticated integration and Docker execution are not verified; no durable PostgreSQL audit log is claimed.

Frontend lint, TypeScript, three Vitest tests and build passed. A real Chrome smoke test on isolated ports selected the approved test snapshot and displayed its actual INR 1,268,848.81 gross sales and monthly series. The final complete backend suite passed 70 tests, with one PostgreSQL-dependent skip and 87% coverage. Both live-API Playwright tests passed.


## Capabilities and independent reconciliation

The registry contains all 15 definitions. Synthetic supports gross sales, net revenue, gross profit, gross margin, order volume, average order value, conversion, payment success, return rate, customer retention, customer churn, blended customer acquisition cost, stockout rate and on-time delivery. UCI supports gross sales, net revenue, order volume, average order value and identified-customer retention and churn. Marketing ROI is explicitly unavailable without incremental-profit evidence on either source. Conversion and marketing ROI are version 2.0; the other definitions are version 1.0. INR and GBP are never combined.

An independent pandas calculation from the full approved snapshot for 2024 found gross sales INR 122,744,658.94, refunds INR 4,519,329.21 and net revenue INR 118,225,329.73, matching SQL. It found 47,309 non-cancelled eligible orders; SQL also reported 49,882 placed and 2,573 cancelled. Group totals reconcile for exhaustive region and category breakdowns; non-additive ratios are computed from their aggregate numerators and denominators.

The controlled CSV, Excel, JSON, Parquet and server-configured SQL and API adapters were exercised with local sources, including checksums, approved publication, replay and failed-write cleanup. No live external API was verified. Inline provenance records the snapshot, versions, parameters, query identity, timing, row counts and warnings; it is not a durable PostgreSQL audit history. Ingestion and metrics are available through the existing local engine contracts; the other 11 engines remain planned.

Security and operational limits: public queries use bound values and allowlisted operations and identifiers; DuckDB external access is disabled, with two threads, 512 MB DuckDB memory and a 30-second interruption timer. Registry hashing, Arrow/process memory and configured source callbacks lie outside those limits. Local registry enforcement does not isolate other processes running as the same operating-system user. Grouping is available only for documented metric/dimension combinations; unsupported combinations are rejected. Authenticated PostgreSQL and Docker execution remain unverified infrastructure limitations.

## Acceptance audit

| # | Status | Criterion | Evidence |
|---|---|---|---|
| 1 | PASS | Approved snapshots accessible | Registry-gated warehouse opened test, demo, full and UCI. |
| 2 | PASS | Unapproved and revoked snapshots rejected | Registry access regression. |
| 3 | PASS | Staging and dimensional models | DuckDB staging and fact/dimension views exercised. |
| 4 | PASS | Grains documented | DIMENSIONAL_MODEL records keys, cardinality and joins. |
| 5 | PASS | Aggregation inflation prevented | Independent multi-item, payment-retry and return golden fixture. |
| 6 | PASS | Ingestion adapters | Local CSV, Excel, JSON, Parquet, controlled SQL and API fixtures. |
| 7 | PASS | Fifteen versioned definitions | Registry contains all 15. |
| 8 | PASS | SQL-derived values | Synthetic and UCI query results above. |
| 9 | PASS | Unsupported statuses | UCI capability checks and explicit ROI unavailability. |
| 10 | PASS | Golden correctness | Independently calculated financial and ratio assertions pass. |
| 11 | PASS | Dataset-specific capabilities | Separate synthetic and UCI eligibility and source checks. |
| 12 | PASS | Currency separation | Source-specific INR and GBP results; no conversion. |
| 13 | PASS | Structured queries | Server-owned templates and bounded parameters. |
| 14 | PASS | Time series | Daily through yearly operations, tested monthly results. |
| 15 | PASS | Grouped queries | Supported dimension groups, filters, limits and sorting tested. |
| 16 | PASS | Period comparison | Previous, month-over-month and year-over-year operations tested. |
| 17 | PASS | Query safety and controls | Injection/path rejection and the controls and boundaries above. |
| 18 | PASS | Provenance | Inline execution records; no durable audit claim. |
| 19 | PASS | API | Dataset, capabilities, definitions, evaluation, series, groups and comparison routes exercised. |
| 20 | PASS | Actual datasets | All three approved synthetic profiles and approved UCI queried. |
| 21 | PASS | Financial reconciliation | Independent full-source and golden checks above. |
| 22 | PASS | Ground-truth isolation | Runtime import and isolation regression checks. |
| 23 | PASS | Performance | Local measured timings, result counts and process memory above. |
| 24 | PASS | Backend and frontend regression | Final full-suite result recorded above; frontend lint, typecheck, Vitest, build and live browser checks. |
| 25 | PASS | Documentation | Warehouse, dimensional model, SQL analytics, API, security and related guides updated. |
| 26 | PASS | Phase 4 not started | No Phase 4 implementation undertaken. |

Additional full-snapshot measurements for 2024-02-01 to 2024-12-01, in one local process and while other tests were running: region grouping 213.0 ms, category grouping 188.0 ms, multi-fact net revenue 185.0 ms, retention 48.6 ms, and stockout aggregation 80.3 ms. These timings are observations, not latency guarantees.
