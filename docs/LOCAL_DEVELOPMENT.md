# Local development

Requirements: Python 3.12, Node 22 and npm. From the workspace root in PowerShell (use `npm.cmd` because script execution policies may block npm.ps1):

```powershell
powershell -ExecutionPolicy Bypass -File scripts/setup.ps1
powershell -ExecutionPolicy Bypass -File scripts/backend.ps1
# In a second terminal:
powershell -ExecutionPolicy Bypass -File scripts/frontend.ps1
```

Visit http://127.0.0.1:5173 and API docs at http://127.0.0.1:8000/docs. Development mode does not require PostgreSQL to start; `/ready` reports 503 and `postgresql: not_configured` until a PostgreSQL URL is configured. No SQLite substitution occurs. DuckDB defaults to an in-memory connectivity check; a configured file must already exist for read-only access. `POSTGRES_URL` must use `postgresql+psycopg://`. Copy `.env.example` to `.env` in the workspace root for backend settings and configure secrets in your process environment; never commit them. Vite reads `VITE_API_BASE_URL` from the frontend process environment or a separate `frontend/.env.local`, not from the root `.env`. Paths are relative to the process working directory.

Docker Compose requires a local `POSTGRES_PASSWORD` environment variable. Compose, PostgreSQL service and migration execution are subject to actual verification in PHASE_1_VERIFICATION. Run `powershell -ExecutionPolicy Bypass -File scripts/db-check.ps1` for connectivity.

Dataset commands from the workspace root:

```powershell
Set-Location backend
..\.venv\Scripts\python.exe -m app.datasets.cli --profile test
..\.venv\Scripts\python.exe -m app.datasets.cli --profile demo
..\.venv\Scripts\python.exe -m app.datasets.cli --profile full
..\.venv\Scripts\python.exe -m app.datasets.audit <snapshot-uuid> --profile
..\.venv\Scripts\python.exe -m app.datasets.uci
Set-Location ..
.\.venv\Scripts\python.exe experiments/scenarios/corruption.py --base <snapshot-uuid> --kind missing
.\.venv\Scripts\python.exe experiments/scenarios/corruption.py --base <snapshot-uuid> --kind duplicate
.\.venv\Scripts\python.exe experiments/scenarios/corruption.py --base <snapshot-uuid> --kind null
.\.venv\Scripts\python.exe experiments/scenarios/corruption.py --base <snapshot-uuid> --kind short_history
```

Replace `<snapshot-uuid>` with an actual opaque ID without angle brackets. UCI ingestion expects the official archive in `data/raw/uci`; `powershell -ExecutionPolicy Bypass -File scripts/download-uci.ps1` downloads it without overwriting an existing raw copy. Existing controlled scenarios are documented in SCENARIO_CATALOG. The UCI workbook and all generated datasets stay local and ignored.

Generated snapshots are locally registered and approved after the currently implemented persisted validation. Audit and offline scenario commands reject unregistered or revoked IDs; use current IDs from PHASE_2B_VERIFICATION. Approval is not a production security guarantee.


## Final Phase 2 update

Full synthetic generation is an offline task; public runtime should consume a pre-generated approved read-only demo snapshot. Tests may select alternate loopback ports and CORS origins when default ports are occupied by another application; do not stop unrelated services.

Phase 3 warehouse and metric examples are in SQL_ANALYTICS; the metric explorer uses the live API. No public file upload is enabled.
