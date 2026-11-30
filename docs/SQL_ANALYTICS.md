# SQL analytics

Phase 3 provides SQL analytics over approved snapshots. Use the approved registry, not raw Parquet paths, to initialize a `Warehouse`. `evaluate` accepts a metric ID, half-open date window and optional timezone-aware as-of timestamp. `grouped` permits only documented server-owned dimensions and bound equality filters and allowlisted value or dimension sorting; `series` uses at most 100 day/week/month/quarter/year buckets, and `compare` compares equal-length windows. ISO weeks start Monday. Missing or zero denominators return null with a reason, and UCI unsupported metrics and causal marketing ROI are explicitly unavailable. UCI source timestamps have no source timezone. Gross sales are after line discounts and before returns; net revenue subtracts refunds by return date. Gross profit assumes returned-unit cost recovery even though physical returns are not restocked. Conversion means placement, including orders subsequently cancelled; payment success is attempt-level.

From the workspace root in PowerShell:

```powershell
cd backend
..\.venv\Scripts\python.exe -c "from app.warehouse.core import list_approved; print(list_approved())"
..\.venv\Scripts\python.exe -c "from datetime import date; from app.warehouse.core import Warehouse; from app.warehouse.query import evaluate; w=Warehouse('14368de0-2fcd-4916-b922-b6d5a57d1283'); print(evaluate(w,'gross_sales',date(2023,1,1),date(2025,1,1))); w.close()"
..\.venv\Scripts\python.exe -m pytest -q tests/test_warehouse.py
..\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

With the API running, use `/docs` for typed analytical endpoint parameters. Example grouped query: `GET /api/v1/metrics/gross_sales/groups?snapshot=<approved-uuid>&start=2023-01-01&end=2025-01-01&dimension=region`. Start the frontend in a second terminal with `cd frontend; npm.cmd run dev`. Grouped support currently covers gross sales, order volume, conversion, payment success and stockouts for compatible dimensions; UCI supports country/product groups for its eligible sales and invoice counts. Other grouping combinations return an explicit error.

Conversion and marketing ROI use definition version 2.0; other current definitions use 1.0. Marketing ROI returns unavailable without incremental-profit evidence.
