$ErrorActionPreference = 'Stop'
Set-Location (Join-Path $PSScriptRoot '..')
$env:PYTHONPATH = 'backend'
& .\.venv\Scripts\python.exe -c "from app.core.config import get_settings; from app.db.storage import connectivity_query, make_metadata_engine, postgres_ready; s=get_settings(); print('DuckDB:', connectivity_query(s.duckdb_path)); e=make_metadata_engine(s.postgres_url); print('PostgreSQL available:', postgres_ready(e)); e and e.dispose()"
