# API specification v1 (planned)

Phase 5 anomaly API: `GET /api/v1/anomaly/detectors` and `GET /api/v1/datasets/{snapshot}/anomalies/capabilities` expose detector and source capabilities. `GET /api/v1/datasets/{snapshot}/anomalies/{metric_id}` accepts bounded dates, grain, mode, optional dimension and segment, and reference window; `/summary`, `/incidents` and `/incidents/{incident_id}` provide related views. These use current approved-snapshot enforcement and FastAPI validation. Event-time simulation has the limitations in ANOMALY_DETECTION_ENGINE; it is not a production or historical-publication guarantee. The historical target specification below is not a claim that all planned endpoints are implemented.

Phase 1 implements `GET /health` (liveness), `GET /ready` (DuckDB and PostgreSQL readiness; 503 when either unavailable), and `GET /api/v1/meta` (identity, version and planned registry). Health and readiness are deliberately unversioned operational endpoints. OpenAPI is available at `/docs`. The module endpoints below remain planned.

All endpoints are `/api/v1`, JSON, UTC ISO timestamps and request IDs. Errors `{code,message,request_id,details}`: 400 invalid, 401 unauthenticated, 403 forbidden, 404 inaccessible, 409 state, 413 oversized, 429 quota, 503 capacity. Every resource enforces tenant/snapshot authorization. Public demo uses a fixed read-only principal and approved snapshot; no SQL, raw paths, expressions or truth endpoint. Pagination default 50, maximum 100. POST runs return 202 `{run_id,status}`; GET run returns typed context, actions, results and provenance. Numerical values carry unit, window, status/null reason and query/calculation provenance. State changes require idempotency and bounded budgets.

| Module | Purpose and interaction | Contract and output |
|---|---|---|
| Executive Command Centre | select metric/time, view summary | GET `/metrics`, `/metrics/{id}/series`: values, baseline, status |
| Data Quality Centre | inspect blockers | GET `/quality`: checks, affected scope and status |
| Anomaly Intelligence | filter and inspect alerts | GET `/anomalies`, `/anomalies/{id}`: residual, baseline, provenance |
| Investigation Workspace | start run and inspect adaptive trace | POST `/investigations` with anomaly_id/budget; GET `/investigations/{id}`: actions/findings/abstention |
| Contribution Analysis | expand eligible dimension | GET `/investigations/{id}/contributions`: signed parts and reconciliation |
| Business Dependency Graph | select node/path | GET `/graph`: typed nodes/edges, version |
| What-If Simulator | choose bounded intervention | POST `/what-if`: conditional estimate, assumptions and bounds |
| Investigation Memory | browse eligible prior cases | GET `/memory`: similarity and time-scoped cases |
| Experiment Laboratory | inspect approved aggregate results | GET `/experiments`: methods and counts; empty until evaluated; no case truth |
| Reports and Audit | view/export traceable results | GET `/investigations/{id}/report` and `/audit`: claims, provenance, versions |

Filters, metric IDs and dimensions are server allowlisted, with date-span, cardinality and response limits. No hardcoded analytical results in the interface. Power BI consumes approved aggregates and reconciles its measures with SQL.

## Phase 3 analytical API

Read-only GET routes now include `/api/v1/datasets`, `/api/v1/datasets/{snapshot}/capabilities`, `/api/v1/metrics`, `/api/v1/metrics/{metric_id}` and metric `/evaluate`, `/series`, `/groups`, `/comparison` operations. Query IDs and provenance are returned inline, not stored durably. OpenAPI describes typed result and parameter contracts. See SQL_ANALYTICS for supported grouping scope and PHASE_3_VERIFICATION for verification and limitations.

## Phase 4 quality API

Read-only routes include `/api/v1/quality/rules`, `/api/v1/datasets/{snapshot}/quality`, and quality `/summary`, `/findings`, `/relations/{relation}`, `/metrics/{metric_id}` and `/gate` routes. Assessment filters and pagination are bounded; `reference_date` is explicit when supplied. Typed schemas and errors are available in OpenAPI. No raw SQL, paths or evaluator truth are exposed.
