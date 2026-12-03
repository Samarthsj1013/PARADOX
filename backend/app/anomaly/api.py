"""Bounded anomaly assessment API using approved snapshots."""

from datetime import date
from typing import Any, Literal
from uuid import UUID

import duckdb
from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, ConfigDict

from app.anomaly.detectors import registry
from app.anomaly.service import CHRONOLOGICAL_METRICS, analyze
from app.warehouse.api import capabilities as warehouse_capabilities
from app.warehouse.core import Warehouse
from app.warehouse.metrics import METRICS

router = APIRouter(prefix="/api/v1", tags=["anomaly"])


class Observation(BaseModel):
    date: date
    value: float | None
    status: str
    observation_count: int | None
    quality_status: str | None = None
    quality_reason: str | None = None


class AnomalyQuality(BaseModel):
    model_config = ConfigDict(extra="allow")

    status: Literal["PASS", "WARNING", "BLOCKED", "UNAVAILABLE"]
    reason: str | None = None


class Alert(BaseModel):
    date: date
    detector: str
    version: str
    observed: float
    baseline: float
    absolute_deviation: float
    relative_deviation: float | None
    direction: Literal["increase", "decrease", "unchanged"]
    reference_count: int
    quality_status: Literal["PASS", "WARNING", "BLOCKED", "UNAVAILABLE"]
    quality_reason: str | None = None
    reference_quality_warnings: list[str] = []
    observation_count: int | None
    anomaly_id: str
    context: dict[str, Any]
    detector_definition: dict[str, Any]
    provenance: dict[str, Any]


class Incident(BaseModel):
    incident_id: str
    dataset_id: str
    dataset_version: str
    metric_id: str
    metric_version: str
    grain: str
    mode: Literal["retrospective", "chronological"] | None = None
    segment: dict[str, str]
    configuration: dict[str, int] = {}
    date: date
    severity: Literal["unknown", "low", "medium", "high"]
    end_date: date
    severity_basis: str
    severity_thresholds: dict[str, float]
    evidence: list[Alert]


class AnomalyAssessment(BaseModel):
    dataset_id: str
    dataset_version: str
    metric_id: str
    metric_version: str
    grain: str
    mode: Literal["retrospective", "chronological"]
    segment: dict[str, str] = {}
    configuration: dict[str, int] = {}
    quality: AnomalyQuality
    observations: list[Observation]
    alerts: list[Alert]
    incidents: list[Incident]
    status: str
    limitations: list[str]


class AnomalySummary(BaseModel):
    dataset_id: str
    metric_id: str
    status: str
    mode: str
    quality: AnomalyQuality
    observation_count: int
    alert_count: int
    incident_count: int
    limitations: list[str]


class AnomalyMetricCapability(BaseModel):
    retrospective: bool
    chronological: bool
    retrospective_dimensions: list[str]
    chronological_dimensions: list[str]


class AnomalyCapabilities(BaseModel):
    dataset_id: str
    dataset_version: str
    metrics: dict[str, AnomalyMetricCapability]


@router.get("/anomaly/detectors")
def detectors():
    return registry()


@router.get("/datasets/{snapshot}/anomalies/capabilities", response_model=AnomalyCapabilities)
def anomaly_capabilities(snapshot: UUID):
    source = warehouse_capabilities(snapshot)
    synthetic = source["currency"] == "INR"
    metrics = {}
    for metric_id, supported in source["metrics"].items():
        chronological = supported and synthetic and metric_id in CHRONOLOGICAL_METRICS
        dimensions = METRICS[metric_id].describe()["supported_dimensions"]
        retrospective_dimensions = (
            dimensions
            if synthetic
            else (
                ["country", "product"]
                if metric_id in {"gross_sales", "net_revenue", "order_volume"}
                else []
            )
        )
        metrics[metric_id] = {
            "retrospective": supported,
            "chronological": chronological,
            "retrospective_dimensions": retrospective_dimensions if supported else [],
            "chronological_dimensions": dimensions if chronological else [],
        }
    return {
        "dataset_id": source["dataset_id"],
        "dataset_version": source["dataset_version"],
        "metrics": metrics,
    }


@router.get("/datasets/{snapshot}/anomalies/{metric_id}", response_model=AnomalyAssessment)
def anomaly_assessment(
    snapshot: UUID,
    metric_id: str,
    start: date,
    end: date,
    grain: Literal["day", "week", "month"] = "day",
    mode: Literal["retrospective", "chronological"] = "chronological",
    dimension: str | None = Query(None, max_length=32),
    segment: str | None = Query(None, max_length=128),
    reference_window: int = Query(28, ge=8, le=60),
):
    if metric_id not in METRICS:
        raise HTTPException(status_code=404, detail="Unknown metric")
    try:
        warehouse = Warehouse(str(snapshot))
    except ValueError:
        raise HTTPException(status_code=404, detail="Dataset is not accessible") from None
    try:
        with warehouse:
            return analyze(
                warehouse, metric_id, start, end, grain, mode, dimension, segment, reference_window
            )
    except ValueError:
        raise HTTPException(
            status_code=400, detail="Invalid or unsupported analytical request"
        ) from None
    except duckdb.InterruptException:
        raise HTTPException(status_code=503, detail="Analytical time limit exceeded") from None


@router.get("/datasets/{snapshot}/anomalies/{metric_id}/summary", response_model=AnomalySummary)
def anomaly_summary(
    snapshot: UUID,
    metric_id: str,
    start: date,
    end: date,
    grain: Literal["day", "week", "month"] = "day",
    mode: Literal["retrospective", "chronological"] = "chronological",
    dimension: str | None = Query(None, max_length=32),
    segment: str | None = Query(None, max_length=128),
    reference_window: int = Query(28, ge=8, le=60),
):
    result = anomaly_assessment(
        snapshot, metric_id, start, end, grain, mode, dimension, segment, reference_window
    )
    return {
        "dataset_id": result["dataset_id"],
        "metric_id": result["metric_id"],
        "status": result["status"],
        "mode": result["mode"],
        "quality": result["quality"],
        "observation_count": len(result["observations"]),
        "alert_count": len(result["alerts"]),
        "incident_count": len(result["incidents"]),
        "limitations": result["limitations"],
    }


@router.get("/datasets/{snapshot}/anomalies/{metric_id}/incidents", response_model=list[Incident])
def anomaly_incidents(
    snapshot: UUID,
    metric_id: str,
    start: date,
    end: date,
    grain: Literal["day", "week", "month"] = "day",
    mode: Literal["retrospective", "chronological"] = "chronological",
    dimension: str | None = Query(None, max_length=32),
    segment: str | None = Query(None, max_length=128),
    reference_window: int = Query(28, ge=8, le=60),
    limit: int = Query(50, ge=1, le=100),
):
    result = anomaly_assessment(
        snapshot, metric_id, start, end, grain, mode, dimension, segment, reference_window
    )
    return result["incidents"][:limit]


@router.get(
    "/datasets/{snapshot}/anomalies/{metric_id}/incidents/{incident_id}", response_model=Incident
)
def anomaly_incident(
    snapshot: UUID,
    metric_id: str,
    incident_id: str,
    start: date,
    end: date,
    grain: Literal["day", "week", "month"] = "day",
    mode: Literal["retrospective", "chronological"] = "chronological",
    dimension: str | None = Query(None, max_length=32),
    segment: str | None = Query(None, max_length=128),
    reference_window: int = Query(28, ge=8, le=60),
):
    if len(incident_id) != 64 or any(char not in "0123456789abcdef" for char in incident_id):
        raise HTTPException(status_code=400, detail="Invalid incident identifier")
    result = anomaly_assessment(
        snapshot, metric_id, start, end, grain, mode, dimension, segment, reference_window
    )
    incident = next(
        (item for item in result["incidents"] if item["incident_id"] == incident_id), None
    )
    if incident is None:
        raise HTTPException(status_code=404, detail="Incident not found")
    return incident
