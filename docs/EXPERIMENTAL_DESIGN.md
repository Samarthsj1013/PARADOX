# Experimental design

Phase 5 includes both the earlier exploratory 18-case screen and a separately frozen independent evaluation. The supported independent cohort uses three fresh seeds, ten reference weeks, five intervention weeks and matched controls; its one-to-one rules, actual misses and limitations are in PHASE_5_VERIFICATION. The earlier single-case matching example was defined after inspection and is not a blind estimate; day-zero interventions often lack within-scenario reference history. Evaluator truth must not enter runtime detection.

> Historical descriptions below are superseded by the final Phase 2 update at the end of this document and PHASE_2_FINAL_VERIFICATION.

This table is the target experiment design, not evidence that scenarios have been implemented. Actual implementation status is in SCENARIO_CATALOG; only missing-record, duplicate-record, no-intervention and short-history test-profile variants currently exist.

Phase 2B regenerated those four variants against the multi-item stock-ledger baseline. Fourteen scenarios remain unimplemented, and the short-history variant does not yet establish the required anomalous but observationally ambiguous case.

Scenario parameters include seed, scope, onset, duration and intensity. Observable evidence is available to runtime; hidden intervention and paired no-intervention counterfactual exist only in the offline evaluator. For interacting interventions use predeclared Shapley allocation over intervention subsets or report an interaction residual; no unique causal allocation is assumed.

| Scenario | Example parameters | Observable evidence | Hidden evaluation truth |
|---|---|---|---|
| 1 Regional revenue decline | region, 28d, demand −30% | regional sales and volume fall | demand intervention and counterfactual delta |
| 2 Inventory stockout | category/region, 14d, supply −70% | availability and product sales fall | supply intervention |
| 3 Payment gateway | gateway, 7d, failure +25 percentage points | failed attempts rise | gateway intervention |
| 4 Marketing reduction | channel/region, 28d, spend −40% | spend and sessions fall | simulated spend response |
| 5 Customer churn | segment, 90d, repeat propensity −25% | mature-cohort retention declines | propensity intervention |
| 6 Return surge | category, 30d, return propensity +20 points | returns/refunds rise | return intervention |
| 7 Seasonal demand | festival, 21d multiplier | comparable seasonal pattern | seasonality, no disruption |
| 8 Price change | category, 28d, price +15% | price and unit changes | price intervention and response |
| 9 Delivery delay | region, 21d, transit +4d | overdue/late shipments rise | transit intervention |
| 10 Segment composition | weights change 20 points, 28d | aggregate shift with stable strata | mix intervention |
| 11 Missing transactions | drop 15% of rows, 7d | reconciliation/freshness failure | data-loss injection |
| 12 Duplicate ingestion | replay 10% of source batch | key/reconciliation failure | duplicate injection |
| 13 Simultaneous disruptions | stockout and gateway, 14d | evidence in both streams | two interventions and interaction |
| 14 Misleading correlation | common calendar driver, 60d | correlated series without independent intervention | common driver, no direct causal link |
| 15 Simpson's paradox | reversed segment composition, 30d | aggregate and within-stratum trends oppose | mix and stratum rates |
| 16 Recurring incidents | gateway incident twice, 90d apart | similar earlier completed case | recurrence and eligible prior case |
| 17 No actual anomaly | baseline only | usual stochastic variation | null; false alarms remain possible |
| 18 Insufficient evidence | sparse cells or short history | wide intervals or missing inputs | insufficient information; abstain |

Hold out random seeds by train/validation/test; use rolling as-of cutoffs, no future baseline or memory, and negative-access tests for truth leakage. Paired counterfactuals share random numbers. Vary scope, intensity and onset. Fix protocol before evaluation and bootstrap uncertainty by independent seed.

Arms: A conventional BI exposes same tables/plots without automated investigation; human accuracy/time is not measured without a real consenting study. B fixed rule tree; C statistical fixed sequence without memory; D adaptive without memory; E full adaptive with eligible memory. Use identical snapshots, windows, metrics, hardware, authorization and cache policy, with maximum 20 SQL queries and 30 seconds per incident; record actual usage. Memory time counts; compare E/D on eligible prior-case subset and report coverage.

Metrics: anomaly precision TP/(TP+FP), recall TP/(TP+FN), F1, false alarms per eligible null window, detection delay from onset (report misses); Top-1/Top-3 factor hits, mean reciprocal rank (zero when absent), absolute and normalized contribution error against oracle, false attribution as unsupported named causes / named causes; wall time, SQL count; evidence completeness as claims with provenance and required uncertainty / claims (zero-claim cases separately); appropriate abstention among truth-defined insufficient cases and inappropriate abstention separately; memory efficiency as paired E−D query/time change, accuracy change and retrieval coverage. Report denominators, confidence intervals, failures and sensitivity. No fabricated human or system results.


## Final Phase 2 update

Phase 2 now provides shared offline scenario definitions in experiments/scenarios/process.py and corruption/control variants in corruption.py. Earlier status paragraphs above are historical. Tests inspect observations; the common-cause and subgroup-reversal examples are synthetic, and scenario 18 makes two latent mechanisms observationally equivalent. See PHASE_2_FINAL_VERIFICATION.
