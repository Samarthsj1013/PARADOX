# Project specification

PARADOX investigates KPI anomalies using auditable data, adaptive operations, competing explanations and uncertainty. It is an analytics portfolio platform, not a claim of novelty or automated causal proof. All engines below are proposed. Common input is tenant, immutable snapshot, as-of and versioned configuration; output is typed status, provenance and errors. Failure propagates blocked or partial status; every numeric claim references a query or reproducible calculation. All engines require deterministic replay, null/boundary and authorization tests.

| Engine and purpose | Inputs → outputs; algorithm and dependencies | Failure, testing and measurable acceptance |
|---|---|---|
| 1 Ingestion | source → immutable snapshot; validate schema, idempotent staging and atomic publish | Reject corrupt input; replay a batch without duplicate keys; test partial writes and invalid schemas |
| 2 Quality intelligence | snapshot → checks and gates; uniqueness, FK, completeness, freshness, reconciliation; depends on 1 | Critical defect blocks affected analysis; injected duplicate and missing records produce scoped findings |
| 3 Business metrics | snapshot/window → metric values; versioned SQL and pre-aggregation; 1–2 | Null with reason for undefined grain/denominator; all 15 fixture formulas reconcile |
| 4 Anomaly detection | metric series → baseline and event; seasonal median/MAD and change evidence; 3 | Insufficient history abstains; seeded spike, null and future-leakage tests |
| 5 Autonomous investigation | event/budget → trace/findings; adaptive state/action policy; 2–4, 6–10 | Budget/quality stops; two different evidence states select different next actions |
| 6 Contribution | metric partitions → signed deltas; exact additive, ratio and mix decompositions; 3 | Suppress small cells; fixture sums reconcile within 1e-8 relative tolerance |
| 7 Hypothesis generation | evidence/graph → competing hypotheses; typed templates and disconfirmation; 5, 9 | Untestable hypotheses marked; fixture includes null and contradiction alternatives |
| 8 Statistical evidence | hypothesis/samples → effect, CI, adjusted p; tests/bootstrap and independent confirmation; 3, 7 | Sparse/invalid assumptions return insufficient; simulated null and known-effect tests |
| 9 Dependency graph | typed nodes/edges → permitted paths; versioned NetworkX; 3 | Reject invalid edge types; tests distinguish identities and causal assumptions |
| 10 Evidence ranking | evidence → ranked findings/abstention; transparent rubric; 6–8 | Contradiction lowers score; no causal probability; golden rubric tests |
| 11 Historical memory | eligible previous cases → similar cases; time/tenant/version-filtered retrieval; 5, 10 | No eligible case returns empty; future and cross-tenant records never retrieved |
| 12 What-if | baseline/intervention → conditional estimate; identities or validated model; 3, 9 | Invalid range, unavailable coefficient or zero denominator refuses; identity fixtures reconcile |
| 13 Reports | run/evidence → reproducible report; deterministic rendering with provenance; 5–12 | Missing provenance blocks numerical claim; identical inputs replay equivalent report |

These are design acceptance criteria, not measured performance. See analytical methodology, experimental design, API specification and acceptance criteria for detailed contracts and validation.
