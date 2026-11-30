# Data Quality Intelligence Engine

The local quality engine inspects registry-approved immutable snapshots through the existing bounded DuckDB warehouse. Findings come from observations, not offline scenario labels. It does not repair, delete or alter source records. Schema drift is checked against declared synthetic-v2 and UCI-v1 field contracts; unknown versions are unavailable. Nulls allowed by the source, UCI cancellations and negative quantities, legitimate stockouts and failed payments are not automatically defects.

Findings identify their rule and version, source snapshot and relation, fields, classification, severity, observation and affected counts when measurable, scope, evidence, source checksums, template identifier, thresholds and limitations. Examples are deliberately empty. Check-level results can overlap: the summary counts checks by dimension and status and independently counts critical findings. It is not a numerical quality score or a probability and does not sum overlapping affected rows.

Metric gates use source capability and versioned metric field dependencies. PASS means relevant baseline schema, key and type checks ran and no relevant findings were detected in the evaluated snapshot; it is not proof that all possible defects are absent. Relevant confirmed integrity violations BLOCK, unavailable required checks return UNAVAILABLE, and suspicious changes, source limitations or unavailable optional statistics produce WARNING. Orphan children can block metrics dependent on their missing parent. Scope is snapshot-wide: segment- and time-window-specific impact is not established. Original metric values are not changed.

Synthetic expected inventory days use the manifest observation window. Freshness uses an explicitly supplied reference date or the synthetic window end, never the current system date; UCI without a supplied reporting reference is unavailable. Events later than the reference do not count. `available_at` is observation availability, not evidence of per-record ingestion delay. Sparse reporting days and stale-looking periods are warnings, not confirmed missing records. UCI source timestamps have an unspecified timezone; missing customer IDs affect identity-based metrics and five negative-price adjustments are source limitations.

Statistical checks compare the two halves of the recorded synthetic observation window. At least 30 orders per period are required; absolute proportion changes of 20 percentage points or order-rate changes of 50% are warnings, not corruption or causal conclusions. The payment-failure comparison uses at least 30 attempts per half and a 20-percentage-point threshold. Samples, denominators, periods and thresholds are included in findings; a warning about a comparison does not claim an affected source-row count. These simple checks are descriptive and do not implement business anomaly detection.

The quality API exposes rule discovery, assessment, summary, filtered findings, relation views and metric gates under `/api/v1`. Filters and result counts are bounded; critical findings precede paginated passing checks. The existing registry verifies approval and checksums. DuckDB external access is disabled, query resources are bounded by the warehouse timeout and memory settings; Arrow memory and registry hashing are outside DuckDB's memory and timer limits. Local same-user filesystem access is not an operating-system security boundary. No durable PostgreSQL quality history is claimed.

The `QualityEngine` uses the established local EngineInput/EngineOutput contract. It requires local tenant, metric version when a metric is requested, at least 256 query budget units and a timezone-aware as-of time after the snapshot was approved, generated or ingested and all synthetic observations became available. Earlier as-of requests are rejected rather than evaluated using future observations. This conservative adapter evaluates complete approved snapshots, not historical slices.

From PowerShell in the workspace root:

```powershell
Set-Location backend
..\.venv\Scripts\python.exe -m pytest -q tests/test_quality.py
..\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
# In another terminal: cd frontend; npm.cmd run dev
# See /docs for typed quality endpoints and use an approved snapshot UUID.
```

See QUALITY_RULE_CATALOG for the versioned rule registry and PHASE_4_VERIFICATION for actual measurements and acceptance status.
