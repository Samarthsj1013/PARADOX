# Phase 2 final verification

Status: **PASSED** for the Phase 2 acceptance gate. Phase 3 has not started. All business relationships and scenario observations below are synthetic, not evidence of real-world causal effects. No business metric engine or analytical engine was implemented.

## Approved baseline snapshots

Seed 20261127, business dates [2023-01-01, 2025-01-01), Asia/Kolkata. Baseline calibration conditions on seasonal daily quotas drawn from the exogenous candidate-session schedule; choices then proceed chronologically using information available at each decision, with forced selection near the end of a day if necessary to meet that day's quota. This is a conditional simulation rather than an unconstrained estimate of order volume. Interventions use uncalibrated volume.

| Table | Test `14368de0-2fcd-4916-b922-b6d5a57d1283` | Demo `e45bf337-74f5-44d8-827e-bf3c23eff4a6` | Full `bdecb79d-a3c8-46d1-9843-84d85ac8c6be` |
|---|---:|---:|---:|
| Customers | 200 | 3,000 | 20,000 |
| Products | 50 | 300 | 1,000 |
| Orders | 500 | 10,000 | 100,000 |
| Order items | 830 | 16,022 | 160,424 |
| Payments | 537 | 10,691 | 107,134 |
| Inventory | 146,200 | 877,200 | 2,924,000 |
| Marketing | 8,772 | 8,772 | 8,772 |
| Website sessions | 2,389 | 47,549 | 475,654 |
| Shipments | 475 | 9,502 | 94,895 |
| Returns | 45 | 769 | 7,622 |

Generation-to-manifest times were 4.315 / 18.876 / 79.746 seconds; generation-stage process peaks 242,229,248 / 399,437,824 / 988,303,360 bytes; Parquet sizes 248,710 / 2,857,299 / 22,652,249 bytes. End-to-end publication plus approval took 5.629 / 24.087 / 118.184 seconds, with process peaks 287,936,512 / 580,108,288 / 1,464,623,104 bytes. Each profile ran in its own process. Full order timestamps span 2023-01-01 02:34:49 through 2024-12-31 23:54:57 local time. Full baseline uses 100 opening and replenishment units per product-region; intervention controls remain independent.

Independent DuckDB reads of the approved full snapshot found zero line-to-payment, order-discount allocation, inventory conservation/negative-stock, demand accounting, session-to-order, customer acquisition-time, or return-before-delivery mismatches. Persisted validation and approval used rule version `2-final-rules-20261128d`. Returns are not restocked; payment retry resolution is immediate in the simulated timeline. Outcome-driven customer state updates only after actual payment, delivery and return events.

## Scenario evidence

All 18 generated scenario snapshots and their individual test mappings are listed in SCENARIO_CATALOG. A representative matched 60-day control had 579 orders, 546 completed orders, INR 1,350,426.68 completed sales, 72 failed payment attempts, 33 cancellations, 1,129 paid sessions, 970 acquired customers, 39 return lines and 223 late deliveries. Observed comparisons:

| Scenario | Observations |
|---|---|
| 1 regional decline | North completed sales during the intervention window fell from INR 168,594.52 to 30,979.36; other regions are comparison groups. |
| 2 stockout | Unfulfilled units rose 0 to 1,678; placed orders fell 579 to 107; completed sales fell to INR 214,548.68. |
| 3 payment | Card failed-attempt rate rose 0.122 to 0.656; cancellations 33 to 113; completed orders 546 to 468 and sales to INR 1,158,080.75. |
| 4 marketing | Paid sessions fell 1,129 to 352, customers 970 to 660 and placed orders 579 to 361. |
| 5 churn | A 43-customer loyal pre-intervention cohort had 43 retained in the control versus 20 in the intervention over the follow-up window. |
| 6 returns | Return lines rose 39 to 294, fashion return lines 15 to 270, and refunds INR 43,166.54 to 304,550.76; net-sales effects are checked in tests. |
| 7 seasonality | Eligible-session purchase-attempt rates were 0.369 in the spring interval and 0.063 in the autumn interval under the amplified seasonal response. |
| 8 price | Fashion prices increased; mean price rose INR 902.43 to 1,623.78, orders fell 579 to 463 and completed sales rose to INR 1,727,393.55. |
| 9 delivery | Late deliveries rose 223 to 546; return lines rose 39 to 54. |
| 10 mix | New-customer share rose 0.281 to 0.721; aggregate and within-segment conversion are separately tested. |
| 11 missing | 50 missing orders expose orphaned facts and sales-ledger mismatches; expected defects remain observable. |
| 12 duplicate | 50 duplicated order keys are detected; repeated legitimate purchases have distinct keys. |
| 13 simultaneous | Unfulfilled units were 1,629 and card failed-attempt rate 0.613; effects are not assigned additive causal contributions. |
| 14 common cause | Fourteen-day spend/order correlation was 0.941 despite zero paid-channel effectiveness; changing spend leaves generated orders identical. |
| 15 Simpson reversal | Aggregate conversion fell 0.5645 to 0.2150 while North rose 0.6071 to 0.8220 and South rose 0.1220 to 0.1522. |
| 16 recurrence | Card failed-attempt rates were 31/46 and 23/38 in separated incidents, compared with 3/30 and 3/29 in corresponding control windows. |
| 17 null | Clean control preserves all baseline observations; ordinary variation remains. |
| 18 insufficient evidence | North orders fell 163 to 97; two latent propensity/checkout mechanisms produce identical ten-table observations, so available evidence cannot distinguish them. |

Scenario effects are measured observations at the stated seeds and profiles, not claims about analytical system performance or human users. Selected stochastic relationships, including the subgroup reversal, were checked at more than one seed. Hidden scenario definitions and reconstruction seeds remain in offline evaluator truth. All 18 approved runtime manifests were inspected for scenario labels, seeds, hidden controls and evaluator paths; none were found. Thirty-five previously seed-exposing scenario snapshots were revoked without deletion. Local same-user access is not an OS security boundary.

## Real source and environment

Existing UCI Online Retail II archive SHA-256 `572e36277c2390fbfde10664750731e0a86f55e33470d91919085f0408e67bfb`, workbook SHA-256 `bcbe73b35f5b7babf197fb0cb983a11f5d9ff929078d4aa53d171b1f2df2e980`. Approved snapshot `a03deed4-d80c-4b89-b6f7-b8ee9025033d`: 1,067,371 rows, including 22,950 negative quantities and 243,007 missing customer IDs, across 525,461 and 541,910 rows in its two sheets. GBP and cancellation semantics are preserved; unavailable fields are not invented. No source was redownloaded.

Frontend ESLint, TypeScript, 2 Vitest tests and production build passed. One Playwright smoke test passed using isolated ports because default ports were occupied by unrelated services. Python dependency check passed; authenticated PostgreSQL integration and Docker execution remain unverified infrastructure limitations. No commit, push, deployment, Phase 3 or production-readiness claim was made.

Final backend regression: **62 passed, 1 skipped**, 88% coverage (191.01 seconds); the skip requires authenticated PostgreSQL. Ruff lint and formatting and pip dependency compatibility passed. The FastAPI test client emitted one deprecation warning. All 18 scenario-specific tests passed within the suite.


## Final acceptance criteria

| No. | Criterion | Status |
|---:|---|---|
| 1 | Ten relational tables generated | PASS |
| 2 | Marketing drives acquisition and sessions | PASS |
| 3 | Sessions drive order placement | PASS |
| 4 | Inventory affects purchasing and unfulfilled demand | PASS |
| 5 | Payment failures affect completed orders | PASS |
| 6 | Delivery experience affects returns | PASS |
| 7 | Prior experience affects future purchasing | PASS |
| 8 | Pricing affects demand | PASS |
| 9 | Seasonal demand implemented | PASS |
| 10 | Financial reconciliation passes | PASS |
| 11 | Inventory conservation passes | PASS |
| 12 | All 18 scenarios implemented | PASS |
| 13 | All 18 scenario-specific acceptance tests pass | PASS |
| 14 | Insufficient-evidence scenario validated | PASS |
| 15 | All three clean baseline profiles regenerated | PASS |
| 16 | Full baseline targets satisfied | PASS |
| 17 | Comprehensive validation passes | PASS |
| 18 | Logical reproducibility verified | PASS |
| 19 | Snapshot approval and revocation enforced | PASS |
| 20 | Ground-truth isolation passes within documented boundary | PASS |
| 21 | UCI integrity verified | PASS |
| 22 | DuckDB reads approved datasets | PASS |
| 23 | Backend and frontend regression checks pass | PASS |
| 24 | Documentation reflects implemented functionality | PASS |
| 25 | Phase 3 has not started | PASS |

Scenario rows 1 through 18 above each passed their corresponding observation-based acceptance tests and have approved persisted snapshots listed in SCENARIO_CATALOG. Intentional scenarios 11 and 12 remain approved with explicitly expected validation findings, rather than being classified as clean data. The clean baselines passed validation.
