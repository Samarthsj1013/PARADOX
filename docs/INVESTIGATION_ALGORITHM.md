# Autonomous investigation algorithm v1

Input: context, anomaly, approved operations and budget (default 20 executed SQL statements, 30 seconds, depth 3). Output: action trace, reasons, parameters, query IDs, evidence, alternatives and stop reason. Failed statements count; cache hits are logged separately. Hard timeout interrupts the run.

1. Validate tenant, snapshot, as-of and quality. Critical failure yields a blocked quality finding. Initialize null, seasonality, quality and domain alternatives from the typed graph.
2. Query a bounded current versus baseline summary. Generate eligible next actions from evidence: strong regional contribution → region drilldown; payment failure → gateway comparison; missingness → reconciliation; mix reversal → stratum comparison. Each action states which hypotheses it may support or refute.
3. Select deterministically by a versioned heuristic: unresolved hypothesis coverage + contradiction potential + contribution coverage − query cost; break ties by operation ID. This is not measured information gain. Remove repeated/invalid operations and cap group cardinality. Update state and recompute actions after each result. Stop on budget, timeout, no valid operation or adequate coverage without unresolved material contradiction.
4. Reserve independent validation where possible, label discovery exploratory, correct a predeclared confirmatory family, evaluate contradictions and untestable alternatives, then apply ranking and abstention. Historical retrieval may propose actions but cannot override quality or validation.
5. Persist versions, templates, parameters and outputs. Empty data, zero denominators and failures carry reasons. No action reads ground truth or future data.

Tests must demonstrate distinct second actions for distinct evidence states, deterministic replay, budget enforcement, blocked quality, contradictory-evidence abstention, and future/tenant/truth isolation. A fixed identical sequence for every incident fails acceptance.
