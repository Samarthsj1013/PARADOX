"""Read-only analytical HTTP endpoints; no arbitrary SQL or paths."""

from datetime import date, datetime
from uuid import UUID

import duckdb
from fastapi import APIRouter, HTTPException, Query

from app.datasets.registry import LocalSnapshotRegistry
from app.datasets.storage import OUTPUT
from app.warehouse.contracts import Comparison, GroupResult, MetricResult
from app.warehouse.core import Warehouse, list_approved
from app.warehouse.metrics import FIELDS, METRICS
from app.warehouse.operations import compare, grouped, series
from app.warehouse.query import evaluate

router = APIRouter(prefix="/api/v1", tags=["warehouse"])


@router.get("/datasets")
def datasets(limit: int = Query(50, ge=1, le=100), offset: int = Query(0, ge=0, le=10_000)):
    return list_approved(limit=limit, offset=offset)


@router.get("/datasets/{snapshot}/capabilities")
def capabilities(snapshot: UUID):
    try:
        _, manifest = LocalSnapshotRegistry(OUTPUT).open(str(snapshot))
        if manifest["dataset_type"] == "external_tabular":
            return {
                "dataset_id": str(snapshot),
                "dataset_version": manifest["dataset_version"],
                "currency": None,
                "metrics": {key: False for key in METRICS},
            }
        with Warehouse(str(snapshot)) as warehouse:
            supported = (
                {
                    metric
                    for metric, fields_by_table in FIELDS.items()
                    if all(
                        set(fields).issubset(warehouse.columns.get(table, set()))
                        for table, fields in fields_by_table.items()
                    )
                }
                if warehouse.currency == "INR"
                else {
                    "gross_sales",
                    "net_revenue",
                    "order_volume",
                    "average_order_value",
                    "customer_retention_rate",
                    "customer_churn_rate",
                }
            )
            supported.discard("marketing_roi")
            return {
                "dataset_id": str(snapshot),
                "dataset_version": warehouse.manifest["dataset_version"],
                "currency": warehouse.currency,
                "metrics": {key: key in supported for key in METRICS},
            }
    except ValueError:
        raise HTTPException(status_code=404, detail="Dataset is not accessible") from None


@router.get("/metrics")
def metrics():
    return [item.describe() for item in METRICS.values()]


@router.get("/metrics/{metric_id}")
def metric_definition(metric_id: str):
    if metric_id not in METRICS:
        raise HTTPException(status_code=404, detail="Unknown metric")
    return METRICS[metric_id].describe()


def run(snapshot, metric_id, start, end, operation, **kwargs):
    if metric_id not in METRICS:
        raise HTTPException(status_code=404, detail="Unknown metric")
    try:
        warehouse = Warehouse(str(snapshot))
    except ValueError:
        raise HTTPException(status_code=404, detail="Dataset is not accessible") from None
    try:
        with warehouse:
            return operation(warehouse, metric_id, start, end, **kwargs)
    except duckdb.InterruptException:
        raise HTTPException(
            status_code=503, detail="Analytical query time limit exceeded"
        ) from None
    except ValueError:
        raise HTTPException(
            status_code=400, detail="Invalid or unsupported analytical query"
        ) from None


@router.get("/metrics/{metric_id}/evaluate", response_model=MetricResult)
def metric_value(
    metric_id: str, snapshot: UUID, start: date, end: date, as_of: datetime | None = None
):
    return run(snapshot, metric_id, start, end, evaluate, as_of=as_of)


@router.get("/metrics/{metric_id}/series", response_model=list[MetricResult])
def metric_series(
    metric_id: str,
    snapshot: UUID,
    start: date,
    end: date,
    grain: str = "month",
    as_of: datetime | None = None,
):
    return run(snapshot, metric_id, start, end, series, grain=grain, as_of=as_of)


@router.get("/metrics/{metric_id}/groups", response_model=GroupResult)
def metric_groups(
    metric_id: str,
    snapshot: UUID,
    start: date,
    end: date,
    dimension: str,
    limit: int = Query(50, ge=1, le=100),
    filter_dimension: str | None = None,
    filter_value: str | None = Query(None, max_length=128),
    as_of: datetime | None = None,
    sort: str = "value_desc",
):
    return run(
        snapshot,
        metric_id,
        start,
        end,
        grouped,
        dimension=dimension,
        limit=limit,
        filter_dimension=filter_dimension,
        filter_value=filter_value,
        as_of=as_of,
        sort=sort,
    )


@router.get("/metrics/{metric_id}/comparison", response_model=Comparison)
def metric_comparison(
    metric_id: str,
    snapshot: UUID,
    start: date,
    end: date,
    as_of: datetime | None = None,
    mode: str = "previous",
):
    return run(snapshot, metric_id, start, end, compare, as_of=as_of, mode=mode)
