"""Read-only quality assessment endpoints over approved snapshots."""

from datetime import date
from typing import Literal
from uuid import UUID

import duckdb
from fastapi import APIRouter, HTTPException, Query

from app.quality.contracts import QualityGate, QualityReport, QualityRule, QualitySummary
from app.quality.reliability import metric_gate
from app.quality.rules import RULES, assess, describe_rule
from app.warehouse.core import Warehouse

router = APIRouter(prefix="/api/v1", tags=["quality"])


@router.get("/quality/rules", response_model=list[QualityRule])
def quality_rules():
    return [describe_rule(rule) for rule in RULES]


@router.get("/datasets/{snapshot}/quality", response_model=QualityReport)
def quality_report(
    snapshot: UUID,
    limit: int = Query(100, ge=1, le=200),
    offset: int = Query(0, ge=0, le=10000),
    relation: str | None = None,
    reference_date: date | None = None,
    status: Literal["pass", "finding", "unavailable"] | None = None,
    classification: Literal[
        "confirmed_defect", "suspicious_change", "expected_source_limitation", "unavailable"
    ]
    | None = None,
    severity: Literal["critical", "warning", "info"] | None = None,
):
    try:
        with Warehouse(str(snapshot)) as warehouse:
            if relation is not None and relation not in warehouse.columns:
                raise HTTPException(status_code=400, detail="Unknown relation")
            report = assess(warehouse, reference_date=reference_date)
    except duckdb.InterruptException:
        raise HTTPException(
            status_code=503, detail="Quality assessment time limit exceeded"
        ) from None
    except ValueError:
        raise HTTPException(status_code=404, detail="Dataset is not accessible") from None
    checks = report.pop("checks")
    if relation is not None:
        checks = [check for check in checks if check["relation"] == relation]
    if status is not None:
        checks = [check for check in checks if check["status"] == status]
    if classification is not None:
        checks = [check for check in checks if check["classification"] == classification]
    if severity is not None:
        checks = [check for check in checks if check.get("severity") == severity]
    checks.sort(
        key=lambda check: (
            0
            if check.get("severity") == "critical" and check["status"] == "finding"
            else 1
            if check["status"] == "finding"
            else 2
            if check["status"] == "unavailable"
            else 3
        )
    )
    report["total_checks"] = len(checks)
    report["checks"] = checks[offset : offset + limit]
    return report


@router.get("/datasets/{snapshot}/quality/metrics/{metric_id}", response_model=QualityGate)
def quality_metric(snapshot: UUID, metric_id: str, reference_date: date | None = None):
    try:
        with Warehouse(str(snapshot)) as warehouse:
            return metric_gate(
                assess(warehouse, reference_date=reference_date), metric_id, warehouse.dataset_type
            )
    except duckdb.InterruptException:
        raise HTTPException(
            status_code=503, detail="Quality assessment time limit exceeded"
        ) from None
    except ValueError:
        raise HTTPException(status_code=404, detail="Dataset or metric is not accessible") from None


@router.get("/datasets/{snapshot}/quality/summary", response_model=QualitySummary)
def quality_summary(snapshot: UUID, reference_date: date | None = None):
    return quality_report(
        snapshot,
        limit=1,
        offset=0,
        relation=None,
        reference_date=reference_date,
        status=None,
        classification=None,
        severity=None,
    )


@router.get("/datasets/{snapshot}/quality/findings", response_model=QualityReport)
def quality_findings(
    snapshot: UUID,
    limit: int = Query(100, ge=1, le=200),
    offset: int = Query(0, ge=0, le=10000),
    relation: str | None = None,
    classification: Literal[
        "confirmed_defect", "suspicious_change", "expected_source_limitation", "unavailable"
    ]
    | None = None,
    severity: Literal["critical", "warning", "info"] | None = None,
):
    return quality_report(
        snapshot,
        limit=limit,
        offset=offset,
        relation=relation,
        reference_date=None,
        status="finding",
        classification=classification,
        severity=severity,
    )


@router.get("/datasets/{snapshot}/quality/relations/{relation}", response_model=QualityReport)
def quality_relation(
    snapshot: UUID,
    relation: str,
    limit: int = Query(100, ge=1, le=200),
    offset: int = Query(0, ge=0, le=10000),
):
    return quality_report(
        snapshot,
        limit=limit,
        offset=offset,
        relation=relation,
        reference_date=None,
        status=None,
        classification=None,
        severity=None,
    )


@router.get("/datasets/{snapshot}/quality/gate", response_model=QualityGate)
def quality_gate(snapshot: UUID, metric_id: str, reference_date: date | None = None):
    return quality_metric(snapshot, metric_id, reference_date)
