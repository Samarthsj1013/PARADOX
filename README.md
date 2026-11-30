# PARADOX

Autonomous Data Investigation and Evidence-Driven Root Cause Intelligence Platform. Phase 1 provides a local FastAPI and React foundation. Phase 2 dataset engineering includes approved synthetic baseline snapshots, the official UCI workbook and all 18 controlled scenarios; the Phase 2 acceptance gate has passed. Phase 3 warehouse and SQL analytics are implemented; see docs/PHASE_3_VERIFICATION.md for results and limitations. Anomaly detection, autonomous investigation and deployment do not exist. This is not production-ready.

Start with [specification](docs/PROJECT_SPECIFICATION.md), [architecture](docs/ARCHITECTURE.md), [data model](docs/DATA_MODEL.md), [metrics](docs/METRIC_DEFINITIONS.md), and [algorithm](docs/INVESTIGATION_ALGORITHM.md). See [status](docs/IMPLEMENTATION_STATUS.md) and [references](docs/REFERENCES.md). The seven-day schedule is a target, not a promise.

For setup and PowerShell commands see [local development](docs/LOCAL_DEVELOPMENT.md), [testing](docs/TESTING.md) and [Phase 1 verification](docs/PHASE_1_VERIFICATION.md). The API exposes `/health`, `/ready` and `/api/v1/meta`; readiness correctly reports missing PostgreSQL instead of pretending it is available. Run the backend and frontend in separate terminals.

Dataset scope, final counts, limitations and acceptance evidence are documented in [final Phase 2 verification](docs/PHASE_2_FINAL_VERIFICATION.md), [synthetic generation](docs/SYNTHETIC_DATA_GENERATION.md), and [scenario catalog](docs/SCENARIO_CATALOG.md).

Earlier remediation results are historical; use only approved snapshots through the local registry.

Phase 3 local warehouse usage and current limitations are in [SQL analytics](docs/SQL_ANALYTICS.md) and [warehouse architecture](docs/WAREHOUSE_ARCHITECTURE.md).

Phase 4 quality assessment and its current verification status are described in [DATA_QUALITY_ENGINE](docs/DATA_QUALITY_ENGINE.md) and [PHASE_4_VERIFICATION](docs/PHASE_4_VERIFICATION.md). The quality interface uses approved snapshots and reports observed findings and metric-specific gates.
