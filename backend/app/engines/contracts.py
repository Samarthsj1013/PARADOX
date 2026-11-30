from datetime import datetime
from enum import StrEnum
from typing import Any, Protocol

from pydantic import BaseModel, Field


class ExecutionStatus(StrEnum):
    COMPLETE = "complete"
    PARTIAL = "partial"
    BLOCKED = "blocked"
    FAILED = "failed"


class ResourceBudget(BaseModel):
    max_queries: int = Field(default=20, ge=1)
    timeout_seconds: int = Field(default=30, ge=1)


class ExecutionContext(BaseModel):
    tenant_id: str
    snapshot_id: str
    as_of: datetime
    metric_version: str
    policy_version: str
    budget: ResourceBudget
    audit_metadata: dict[str, str] = Field(default_factory=dict)


class EvidenceReference(BaseModel):
    calculation_id: str
    snapshot_id: str
    metric_version: str


class EngineInput(BaseModel):
    context: ExecutionContext
    parameters: dict[str, Any] = Field(default_factory=dict)


class EngineOutput(BaseModel):
    status: ExecutionStatus
    duration_ms: float = Field(ge=0)
    evidence: list[EvidenceReference] = Field(default_factory=list)
    result: dict[str, Any] = Field(default_factory=dict)
    error: str | None = None


class Engine(Protocol):
    identity: str
    version: str

    def execute(self, request: EngineInput) -> EngineOutput: ...
