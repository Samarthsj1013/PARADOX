"""Validated responses for quality assessment endpoints."""

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict


class QualityCheck(BaseModel):
    model_config = ConfigDict(extra="allow")
    rule_id: str
    rule_version: str
    relation: str
    status: Literal["pass", "finding", "unavailable"]
    classification: Literal[
        "confirmed_defect", "suspicious_change", "expected_source_limitation", "unavailable"
    ]
    affected_count: int | None = None
    observation_count: int | None = None
    affected_proportion: float | None = None
    detail: Any = None


class QualityReport(BaseModel):
    dataset_id: str
    dataset_version: str
    rule_set_version: str
    parameters: dict[str, Any] = {}
    observation_window: dict[str, Any] = {}
    evaluated_at: str
    duration_ms: float
    checks: list[QualityCheck]
    evaluated_relations: list[str] = []
    applied_thresholds: dict[str, str] = {}
    summary: dict[str, Any]
    limitations: list[str]
    total_checks: int
    summary_scope: Literal["entire_snapshot"] = "entire_snapshot"


class QualityGate(BaseModel):
    metric_id: str
    status: Literal["PASS", "WARNING", "BLOCKED", "UNAVAILABLE"]
    findings: list[QualityCheck]
    reason: str
    limitations: list[str]
    scope: dict[str, Any] = {}
    dataset_id: str | None = None
    rule_set_version: str | None = None
    evaluated_at: str | None = None


class QualitySummary(BaseModel):
    dataset_id: str
    dataset_version: str
    rule_set_version: str
    parameters: dict[str, Any]
    observation_window: dict[str, Any]
    evaluated_at: str
    duration_ms: float
    evaluated_relations: list[str] = []
    applied_thresholds: dict[str, str] = {}
    summary: dict[str, Any]
    limitations: list[str]


class QualityRule(BaseModel):
    id: str
    version: str
    dimension: str
    description: str
    datasets: tuple[str, ...]
    required_fields: dict[str, list[str]]
    severity_policy: str
    classification: str
    threshold: str
    limitations: str
    relations: list[str]
    detection_method: str
    affected_metrics: list[str]
