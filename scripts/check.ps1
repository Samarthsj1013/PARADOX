$ErrorActionPreference = 'Stop'
Set-Location (Join-Path $PSScriptRoot '..')
& .\.venv\Scripts\python.exe -m ruff check backend
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
& .\.venv\Scripts\python.exe -m ruff format --check backend
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
Push-Location backend
try { & ..\.venv\Scripts\python.exe -m pytest --cov=app --cov-report=term-missing; if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE } } finally { Pop-Location }
Push-Location frontend
try { foreach ($command in @('lint', 'typecheck', 'test', 'build')) { npm.cmd run $command; if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE } } } finally { Pop-Location }
