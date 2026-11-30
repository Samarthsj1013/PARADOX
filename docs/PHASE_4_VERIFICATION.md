# Phase 4 verification

Status: **PASSED**. All 29 acceptance criteria have recorded verification evidence. Phase 5 has not started. Existing Phase 2 datasets were not regenerated.

The quality engine has 66 versioned rule templates, including 40 business SQL templates. It checks observed completeness, keys and exact duplicates, source schemas and types, financial and inventory consistency, chronology, reporting coverage and descriptive statistical changes. Findings have traceable source checksums, counts and limitations. PASS means no relevant detected defects in the evaluated snapshot, not proof of universal correctness; metric gates preserve original values. No numerical quality score or overlapping-row total is fabricated. See DATA_QUALITY_ENGINE and QUALITY_RULE_CATALOG for the contract and limits.

## Actual approved snapshots

| Snapshot | Checks | Confirmed defects | Suspicious changes | Source limitations | Unavailable | Assessment ms | Gross gate |
|---|---:|---:|---:|---:|---:|---:|---|
| Test baseline | 130 | 0 | 0 | 0 | 0 | 916.39 | PASS |
| Demo baseline | 130 | 0 | 0 | 0 | 0 | 2396.35 | PASS |
| Full baseline | 130 | 0 | 0 | 0 | 0 | 8193.94 | PASS |
| UCI | 7 | 0 | 0 | 2 | 1 | 180.08 | WARNING |
| Missing records | 130 | 6 | 0 | 0 | 0 | 856.08 | BLOCKED |
| Duplicate ingestion | 130 | 2 | 0 | 0 | 0 | 723.78 | BLOCKED |
| Inventory disruption | 130 | 0 | 1 | 0 | 7 | 485.57 | WARNING |
| Payment disruption | 130 | 0 | 0 | 0 | 0 | 481.42 | PASS |
| Marketing reduction | 130 | 0 | 0 | 0 | 0 | 485.70 | PASS |
| No anomaly | 130 | 0 | 0 | 0 | 0 | 699.17 | PASS |

The missing-record snapshot showed 89 orphan order items, 54 orphan payments, 48 orphan shipments, six orphan returns, 50 broken session links and 87 inventory sales mismatches. The duplicate snapshot showed 50 duplicate order keys and 50 exact duplicate rows; findings overlap and must not be added as distinct records. A subsequent dependency correction made gross sales, retention, payment success and stockout gates all BLOCKED on the missing-record snapshot. Inventory, payment, marketing and clean controls showed no confirmed corruption in these checks. The inventory control had seven low-sample statistical checks unavailable and a suspicious freshness observation, not confirmed corruption. These are limited controlled scenarios, not universal detection accuracy.

UCI retained 1,067,371 rows, including 243,007 missing customer IDs and 22,950 negative quantities. Five negative-price adjustment rows and missing IDs are source limitations; UCI timestamps have no stated timezone. Gross sales and identified-customer retention return WARNING for their respective limitations; payment, inventory and causal marketing ROI are UNAVAILABLE. INR and GBP are not combined.

A separate sequential process measured test/demo/full/UCI assessment times of 820.81/2549.60/8182.23/170.78 ms. Its cumulative peak working sets were 243,195,904 / 477,245,440 / 1,006,505,984 / 1,006,505,984 bytes, respectively. These include Arrow and other process memory outside DuckDB's limit and are local observations, not guarantees.

## Regression evidence

Final backend regression with the quality engine available: 102 passed, one PostgreSQL-dependent skip, 89% coverage, in 227.83 seconds; one Starlette deprecation warning. Frontend ESLint, TypeScript, four Vitest tests and production build passed; all three live Playwright tests passed against the API and approved test snapshot. Ruff lint and formatting and pip dependency checks passed. Authenticated PostgreSQL and Docker remain unverified infrastructure limitations.

## Acceptance status

| # | Criterion | Status and limitation |
|---|---|---|
| 1 | Versioned registry | Pass: rule discovery exposes version, applicability, required fields, method, thresholds, severity, limitations and affected metrics; focused registry test passed. |
| 2 | Completeness | Pass: required identifiers and values, missing order baskets, documented parent relationships and expected inventory reporting days are checked; unobservable missing activity remains uncertain. |
| 3 | Grain-aware duplicates | Pass: declared relation keys distinguish exact duplicate rows from conflicting observations; multi-item baskets and payment retries retain their own grains. |
| 4 | Schema and validity | Pass: versioned synthetic-v2 and UCI-v1 field contracts detect missing/unexpected fields; source-specific numeric, finite, timestamp, category and range checks preserve UCI cancellation semantics. |
| 5 | Referential integrity | Pass: documented parent keys, return-item links, nullable session-customer links and unique session-to-order links are checked with independent fixtures. |
| 6 | Temporal integrity | Pass: event availability, acquisition, payment, order, session, shipment, promise, delivery and return chronology are checked; focused fixtures and the approved test snapshot passed. |
| 7 | Financial and business consistency | Pass: payment-attempt and outcome reconciliation, order status, basket and discount allocation, return/refund bounds, and shipment status are checked with defect fixtures. |
| 8 | Inventory integrity | Pass: stock balance, nonnegative units, continuity, order-day availability, completed sales outflows and demand/session reconciliation are checked against validator semantics. |
| 9 | Historical freshness | Pass: explicit or snapshot-relative reference dates, expected inventory days, last event and observed availability lag are reported; unsupported per-record ingestion delay and missing UCI reference are unavailable. |
| 10 | Statistical warnings | Pass: missingness, row rates, duplicate frequency, channel composition, discount distribution, reporting coverage and payment-failure comparisons use documented period/sample thresholds and never assert corruption. |
| 11 | Traceable findings | Pass: structured findings include dataset/version, fields, status, severity, counts, window, safe empty examples, dependencies, source checksums, rule template, thresholds and evaluation time. |
| 12 | Transparent summary | Pass: per-dimension check counts and independent critical-finding counts are reported without an aggregate score or summing overlapping affected rows; accounting is fixture-tested. |
| 13 | Critical findings visible | Pass: summary retains an independent critical count, critical findings sort before pagination, and the UI displays severity and partial-result counts. |
| 14 | Metric reliability | Pass: gates map registry requirements, source capability and supported dimensions; field-specific unrelated defects are excluded, parent-orphan evidence blocks parent-dependent metrics, and snapshot-only scope is disclosed. |
| 15 | Quality gates | Pass: PASS requires relevant baseline checks; WARNING covers limitations and optional statistical gaps; BLOCKED and UNAVAILABLE include triggering findings and explicit reasons. |
| 16 | Missing records | Pass for observable integrity defects in tested scenario. |
| 17 | Duplicate ingestion | Pass for duplicate order keys in tested scenario. |
| 18 | Genuine disruptions | Pass for the tested snapshots: inventory, payment and marketing disruptions and the clean control produced no confirmed corruption; low-sample and freshness warnings remain visible. |
| 19 | UCI semantics | Pass: all 1,067,371 rows, 243,007 missing customer IDs, 22,950 negative quantities, five negative-price adjustments and GBP are observed; metric gates distinguish source capabilities and identity limitations. |
| 20 | Actual approved datasets | Pass for four baselines and six specified scenarios on current implementation. |
| 21 | Snapshot approval | Pass: quality API accepts an approved isolated snapshot and rejects unknown, unapproved, tampered and revoked snapshots through the registry. |
| 22 | Ground-truth isolation | Pass within documented local boundaries: quality runtime AST check excludes evaluator imports and truth paths; same-user OS-level isolation is not claimed. |
| 23 | API endpoints | Pass: typed rules, assessment, summary, filtered findings, relation and metric-gate routes use bounded queries and reject invalid filters; actual approved snapshot and focused API fixtures passed. |
| 24 | Data Quality frontend | Pass: approved dataset/metric selection, dimensions, critical count, severity, affected counts, gate and loading/error/empty states use live API; live browser regression passed. |
| 25 | Engine registry status | Pass: ingestion, metrics and quality are available; the remaining ten engines are planned. Registry and engine contract tests passed. |
| 26 | Performance | Pass: all ten snapshots timed; cumulative process peak working set measured on test/demo/full/UCI, including Arrow memory outside DuckDB limit. |
| 27 | Regression | Pass: final backend run 102 passed, one PostgreSQL skip, 89% coverage; frontend lint, typecheck, four unit tests, production build and three live browser tests passed; Ruff and pip checks passed. |
| 28 | Documentation | Pass: engine methodology, rule catalog, API, security, metrics, testing and implementation documents describe actual behavior and limitations. |
| 29 | Phase 5 | Pass: not started. |
