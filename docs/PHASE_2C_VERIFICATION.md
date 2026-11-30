# Phase 2C verification and resumable checkpoint

> Historical descriptions immediately below predate Phase 2C.1; see the Phase 2C.1 update at the end for the current generator.

**Incomplete; Phase 2 is not approved. Phase 3 has not started.** The production snapshot generator remains order-first. No test, demo or full baseline was regenerated or revoked in this batch, because the new process is not integrated. Existing Phase 2B results remain historical results, not Phase 2C verification.

An experimental standalone `app.datasets.campaigns` daily process produces campaign-specific paid impressions and sessions and a simulated acquisition count. Exposure has a square-root response to daily spend; paid sessions are sampled from impressions, organic traffic is independent, and acquisition counts are sampled from sessions. Parameters include campaign active dates, channel, region, daily spend and effectiveness, organic traffic and acquisition probability. Separate deterministic streams per campaign and process support matched-seed comparisons. This is an illustrative simulation, not empirical evidence of incrementality. It produces aggregates, not customer identities or individual sessions, and organic counts are currently generated per campaign: they must not be summed across campaigns as a unique regional organic audience.

Focused verification: three campaign tests passed. For a 181-day campaign with seed 42, a change in daily spend from 100 to 400 yielded 36,035 to 72,176 impressions, 1,358 to 2,759 paid sessions and 1,277 to 1,638 simulated acquisitions; organic sessions were 3,731 in both runs. These are isolated process observations, not results from regenerated snapshots.

Acceptance: campaign mechanism **partial, standalone only**; traffic-to-order, acquisition lifecycle, unfulfilled demand, payment intervention, logistics and return intervention, experience feedback, price and seasonal intervention, end-to-end chronological consistency and full simulation reproducibility **not implemented or verified**. Existing 2B financial and inventory checks remain in place but are not new 2C evidence. New snapshot approval, regeneration, and resource measurements **not performed**. No intervention parameters were added to runtime manifests. No UCI download occurred.

## Resume precisely

1. Replace the experimental per-campaign organic accounting with a unique region/channel organic traffic process; connect campaign exposure and session events to individual customer acquisition, keeping campaign identities out of public truth or configuration artifacts where appropriate.
2. Replace `synthetic.generate` order-first logic with a bounded chronological session/event process; calibrate the baseline to its exact requested placed-order count without constraining interventions. Implement stockout, unfulfilled and substitution outcomes, replenishment delays, payment method and retry outcomes, shipment/return events, and update future customer propensity only when each prior outcome is available.
3. Add pricing, seasonal, segment and recency response hooks with separate streams. Preserve paise financial allocation, inventory conservation, return limits and snapshot rules. Test all required relationships using observed events, matched controls and sufficient follow-up.
4. Regenerate and validate all three baselines, verify UCI approval under any changed validation version, revoke superseded snapshots without deletion, measure real resource usage and run the full required backend and frontend regression suite. Update all requested documentation and acceptance results only from actual evidence.

Regression checks in this partial batch: backend pytest 30 passed, 1 PostgreSQL integration test skipped, 86% coverage; Ruff lint and format checks passed; pip check found no broken requirements. Frontend Vitest 2 passed, ESLint and TypeScript checks passed, production build succeeded, and Playwright smoke test 1 passed against a locally running API. One existing Starlette/httpx deprecation warning remains. These checks do not establish the missing Phase 2C acceptance items.

## Phase 2C.1 — chronological generator integration (2026-11-28)

The existing `synthetic.generate` now calls `generate_funnel`, which uses `campaigns.simulate_campaigns` for paid exposure, sessions and acquisition counts, alongside independent region-level organic traffic. It materializes individual timestamped sessions, selects individual acquisition sessions, creates customer records at those timestamps, assigns returning sessions only to already acquired customers in the same region, and generates order-placement decisions from eligible sessions. Every placed order, including a subsequently cancelled payment, is linked to its initiating session: conversion means **order placement**, not completed payment. The existing basket, payment, inventory, logistics and return generation runs after placement. Campaign/process and downstream streams are seeded separately.

`FunnelConfig` controls spend multiplier, conversion and acquisition probabilities and baseline calibration; it is supplied to `generate` or `storage.publish` and is not added to the manifest. Calibrated baseline generation conditions on exact requested customer and order counts by selecting acquisition and eligible conversion sessions from the simulated candidate pool. The non-calibrated mode uses the sampled acquisition events and independent session-level Bernoulli conversion, so marketing interventions can change volume. Calibration is a fixed-count simulation design, not an estimate of real-world marketing effects. A baseline fails explicitly if insufficient eligible sessions exist. Customers are assigned to returning sessions by same-region availability; experience feedback and stockout-driven purchase failures remain unimplemented. The purchase decision is formed before the existing inventory substitution ledger, and this batch does not model lost demand. Paid campaign effectiveness is channel-specific. Organic traffic is generated once per region/day, rather than once per campaign.

Two non-calibrated, matched-seed test-profile snapshots (seed 20261127, same default dates) were generated, validated and opened through the registry. Spend is simulated INR. Metrics below are from persisted Parquet files.

| Measure | Lower spend (`16053480-7736-4143-931a-1bec2d362777`) | Higher spend (`ca399335-b354-4887-b726-526f1883e07d`) |
|---|---:|---:|
| Marketing spend | 409.36 | 3,742.72 |
| Paid sessions | 1,124 | 3,381 |
| Organic sessions | 1,265 | 1,265 |
| Acquired customers | 954 | 1,881 |
| Converted sessions / placed orders | 528 | 1,025 |
| Non-converted sessions | 1,861 | 3,621 |
| Products | 50 | 50 |
| Order items | 865 | 1,652 |
| Payment attempts | 567 | 1,129 |
| Inventory rows | 146,200 | 146,200 |
| Marketing rows | 8,772 | 8,772 |
| Shipments | 512 | 989 |
| Returns | 44 | 64 |

Both snapshots passed existing relational validation and snapshot approval; independently checked order-to-session count, linked customer identity, session-before-order time, customer acquisition-before-session time, payment amount reconciliation and daily inventory conservation each had zero mismatches. The tests also verify each acquired customer's first session equals its creation time, baseline fixed counts, reproducibility, and an actual integrated marketing comparison. These are simulated mechanisms and observations, not proof of real-world incrementality. No full baseline was generated and Phase 2 remains incomplete; Phase 3 has not started.

Phase 2C.1 regression results: complete backend suite 32 passed, 1 PostgreSQL integration test skipped, 86% coverage; Ruff lint and formatting passed. A separate default calibrated test-profile generation produced exactly 500 orders and 200 acquired customers from 2,389 sessions. One existing Starlette/httpx deprecation warning remains. Phase 2C.1 integration gate passed; the broader Phase 2C acceptance gate remains open.

## Phase 2C.2 — inventory-driven purchasing verification (2026-11-28)

Two test-profile schema-v2 snapshots used seed 20261127 and identical funnel, request and payment configurations. The normal run used 12 opening units per product-region and replenishment of up to 12 every seven days; the constrained run used 2 opening units and zero replenishment. Both retained the same substitution and partial-acceptance probabilities. These are simulated controls, not real-world causal estimates. The table reports persisted snapshot observations.

| Measure | Normal `36e874df-d6a6-4702-8f26-5df352e1afaa` | Constrained `091dddf0-8e76-4777-ad8a-389b76f12fdc` |
|---|---:|---:|
| Website sessions | 2,389 | 2,389 |
| Eligible purchasing attempts | 528 | 528 |
| Requested units | 1,715 | 1,715 |
| Initial physical inventory | 2,400 | 400 |
| Available inventory, sum of daily SKU-region observations | 1,749,301 | 51,516 |
| Original-SKU stockout line observations | 0 | 761 |
| Sessions observing a stockout | 0 | 471 |
| Allocated units before payment | 1,715 | 419 |
| Actual completed-order sold units | 1,667 | 400 |
| Substituted units | 0 | 188 |
| Unfulfilled units | 0 | 1,296 |
| Inventory-abandoned sessions | 0 | 352 |
| Placed orders | 528 | 176 |
| Completed orders | 512 | 168 |
| Completed-order sales value, INR | 1,377,358.42 | 382,518.60 |
| Replenishment units | 1,661 | 0 |
| Inventory conservation mismatches | 0 | 0 |
| Negative closing inventory records | 0 | 0 |
| Payment amount reconciliation mismatches | 0 | 0 |

The daily-availability sum repeats units across days and is not a count of distinct physical units. Allocated units include placed orders with failed payment; physical stock outflow and completed sales exclude them. All ten tables passed existing validation and both snapshots were opened through the local approval registry. Focused tests exercise same-day stock depletion, partial availability, substitution, abandonment, no use of future replenishment, conserved balances, nonnegative stock, demand reconciliation, matched-seed purchasing effects and deterministic replay. Existing tests cover multi-item financial reconciliation and approval behavior.

Complete backend suite: 34 passed, 1 PostgreSQL integration test skipped, 87% coverage, with one existing Starlette/httpx deprecation warning. Ruff lint and formatting passed. Phase 2C.2 acceptance: chronological inventory and purchasing **passed**; explicit unfulfilled demand **passed**; configurable replenishment and substitution **passed**; conservation, finance and snapshot approval **passed**; controlled persisted comparison **passed**. Full-profile regeneration, future scenario catalog implementation and customer experience feedback remain outside this batch. Payment attempts resolve at order time in this simplified model, returns are not restocked, substitution can select any in-stock regional product, and baseline calibration fixes purchase attempts rather than guaranteeing order counts under scarcity. Phase 2C.2 completion gate **passed**; broader Phase 2C and Phase 2 remain incomplete. Phase 3 has not started.

Session outcome availability is recorded one second after session start, at the simulated decision time; neither persisted comparison contained early-available session outcomes.
