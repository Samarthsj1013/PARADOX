from dataclasses import dataclass
from enum import StrEnum


class Availability(StrEnum):
    PLANNED = "planned"
    AVAILABLE = "available"
    UNAVAILABLE = "unavailable"


@dataclass(frozen=True)
class EngineRegistration:
    identity: str
    version: str
    availability: Availability


NAMES = (
    "ingestion",
    "quality",
    "metrics",
    "anomaly",
    "investigation",
    "contribution",
    "hypothesis",
    "statistical_evidence",
    "dependency_graph",
    "ranking",
    "memory",
    "what_if",
    "reports",
)
REGISTRY = tuple(
    EngineRegistration(name, "1.0", Availability.AVAILABLE)
    if name in {"ingestion", "quality", "metrics", "anomaly"}
    else EngineRegistration(name, "unimplemented", Availability.PLANNED)
    for name in NAMES
)
