"""Bounded anomaly assessment API using approved snapshots."""

from datetime import date
from typing import Any, Literal
from uuid import UUID

import duckdb
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from app.anomaly.detectors import registry
from app.anomaly.service import analyze
from app.warehouse.core import Warehouse
from app.warehouse.metrics import METRICS

router = APIRouter(prefix="/api/v1", tags=["anomaly"])


class Observation(BaseModel):
    date: date
    value: float | None
    status: str
    observation_count: int | None


class AnomalyAssessment(BaseModel):
    dataset_id: str
    dataset_version: str
    metric_id: str
    metric_version: str
    grain: str
    mode: Literal["retrospective", "chronological"]
    quality: dict[str, Any]
    observations: list[Observation]
    alerts: list[dict[str, Any]]
    status: str
    limitations: list[str]


@router.get("/anomaly/detectors")
def detectors():
    return registry()


@router.get("/datasets/{snapshot}/anomalies/{metric_id}", response_model=AnomalyAssessment)
def anomaly_assessment(
    snapshot: UUID,
    metric_id: str,
    start: date,
    end: date,
    grain: Literal["day", "week", "month"] = "day",
    mode: Literal["retrospective", "chronological"] = "chronological",
):
    if metric_id not in METRICS:
        raise HTTPException(status_code=404, detail="Unknown metric")
    try:
        warehouse = Warehouse(str(snapshot))
    except ValueError:
        raise HTTPException(status_code=404, detail="Dataset is not accessible") from None
    try:
        with warehouse:
            return analyze(warehouse, metric_id, start, end, grain, mode)
    except ValueError:
        raise HTTPException(
            status_code=400, detail="Invalid or unsupported analytical request"
        ) from None
    except duckdb.InterruptException:
        raise HTTPException(status_code=503, detail="Analytical time limit exceeded") from None
