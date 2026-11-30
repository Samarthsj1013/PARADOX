"""Public response contracts for analytical results."""

from typing import Any, Literal

from pydantic import BaseModel


class MetricResult(BaseModel):
    metric_id: str
    metric_version: str
    dataset_id: str
    dataset_version: str
    unit: str
    currency: str | None
    time_window: dict[str, str]
    filters: dict[str, Any]
    grouping: list[str]
    assumptions: list[str]
    warnings: list[str]
    status: Literal[
        "complete", "partial", "unavailable", "insufficient_observations", "data_quality_limited"
    ]
    value: float | None
    numerator: float | None
    denominator: float | None
    observation_count: int | None
    population: dict[str, int] | None
    unavailable_reason: str | None
    provenance: dict[str, Any]


class GroupRow(BaseModel):
    dimension: str
    value: float
    order_count: int | None = None
    numerator: float | None = None
    denominator: float | None = None


class GroupResult(BaseModel):
    dataset_id: str
    metric_id: str
    metric_version: str
    status: Literal["complete", "partial", "insufficient_observations", "data_quality_limited"]
    currency: str | None
    grouping: str
    sort: str
    filters: dict[str, str]
    window: dict[str, str]
    warnings: list[str]
    rows: list[GroupRow]
    provenance: dict[str, Any]


class Comparison(BaseModel):
    current: MetricResult
    previous: MetricResult
    absolute_change: float | None
    percentage_change: float | None
    reason: str | None
