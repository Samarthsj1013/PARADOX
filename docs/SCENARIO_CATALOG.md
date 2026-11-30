# Controlled scenarios — Phase 2 execution

All 18 scenarios have executable observation-based tests. Runtime snapshots have opaque IDs; scenario definitions, intervention configuration and reconstruction seeds are offline in `experiments/scenarios` and `experiments/evaluator/ground_truth`. Scenario data and truth are ignored by Git. The common-cause and observational-equivalence mechanisms are synthetic demonstrations, not evidence about real businesses. See PHASE_2_FINAL_VERIFICATION for results and limitations.

| No. | Scenario | Actual snapshot | Verification |
|---|---|---|---|
| 1 | Regional revenue decline | `46585550-e9c3-4229-898e-14acfe1e1843` | North demand and order decline; scoped control tested |
| 2 | Inventory stockout crisis | `edc6c8c5-e5b8-4314-8548-f5519883385e` | Unfulfilled units increase and placed orders fall |
| 3 | Payment gateway failure | `298f83d5-8393-4b26-b769-bc354997c9c1` | Card failures and cancellations rise |
| 4 | Marketing expenditure reduction | `baade497-0ca4-4bb0-940a-2f316d5fbb83` | Paid sessions and acquisition fall |
| 5 | Customer churn increase | `16592fe8-df1b-4bcf-ac80-1c9b9182b87b` | Loyal cohort repeat purchasing falls in follow-up |
| 6 | Product return surge | `f15a53a0-e565-45d1-b6ff-5e45a70f202e` | Return lines rise |
| 7 | Seasonal demand change | `e8243899-0447-45a2-b028-22cc5962867c` | Seasonal conversion contrast increases |
| 8 | Product pricing change | `0e868ce2-19b4-4a93-a05a-0c2d48b4d41c` | Prices rise and orders fall |
| 9 | Delivery delay increase | `042a2254-a931-4beb-94ed-c0522269af56` | Late deliveries increase |
| 10 | Customer segment composition | `5b60d372-7031-4a24-89f3-ea2639592e1a` | Segment mix and aggregate conversion shift; within-segment rates compared |
| 11 | Missing transaction records | `f4fd2a2e-2f95-4263-877e-1c4d49edc6a8` | Expected missing-order foreign-key and ledger findings |
| 12 | Duplicate ingestion | `bc98e5ae-afd2-4c25-a295-9dd8d378c87a` | 50 duplicate order keys detected |
| 13 | Multiple simultaneous disruptions | `6761dcf1-ef42-4160-9cdd-b51d0b9942b0` | Stock shortage and gateway failure both observed; no additive causal attribution asserted |
| 14 | Misleading correlation | `b23ce013-bc1e-4d2f-a064-f690f7b21c41` | Common seasonal pattern correlates spend and orders despite zero paid effectiveness |
| 15 | Simpson's paradox | `8a7ab487-4e76-42ef-9346-0b6d345cb6c9` | Aggregate conversion declines while both regional rates rise |
| 16 | Recurring incidents | `44645e4f-8094-4980-8b9c-a9bc75feafdc` | Two time-separated card incidents with different severities |
| 17 | No actual anomaly | `1fbe0135-f55b-4308-8057-92c071fd66f1` | Clean control preserves baseline observations |
| 18 | Anomaly with insufficient evidence | `167d35cc-c38c-4937-825e-cbf529b4c31b` | Observable regional decline; intent and unobserved checkout attrition yield identical tables |
