"""Adapters from established engine contracts to the implemented local capabilities."""

from datetime import date
from time import perf_counter

import duckdb

from app.datasets.ingestion import Source, ingest
from app.engines.contracts import EngineInput, EngineOutput, EvidenceReference, ExecutionStatus
from app.warehouse.core import Warehouse
from app.warehouse.metrics import METRICS
from app.warehouse.query import evaluate


class MetricEngine:
    identity = "metrics"
    version = "1.0"

    def execute(self, request: EngineInput) -> EngineOutput:
        started = perf_counter()
        status = ExecutionStatus.FAILED
        result = {}
        evidence = []
        error = None
        try:
            context = request.context
            params = request.parameters
            if context.tenant_id != "local":
                raise ValueError("Only the local development tenant is supported")
            if set(params) != {"metric_id", "start", "end"}:
                raise ValueError("Metric, start and end are required")
            metric_id = params["metric_id"]
            if (
                not isinstance(metric_id, str)
                or metric_id not in METRICS
                or context.metric_version != METRICS[metric_id].version
            ):
                raise ValueError("Unsupported metric definition version")
            if context.budget.max_queries < (2 if params["metric_id"] == "stockout_rate" else 1):
                raise ValueError("Query budget is insufficient")
            with Warehouse(
                context.snapshot_id, timeout_seconds=min(30, context.budget.timeout_seconds)
            ) as warehouse:
                result = evaluate(
                    warehouse,
                    str(params["metric_id"]),
                    date.fromisoformat(params["start"]),
                    date.fromisoformat(params["end"]),
                    context.as_of,
                )
            status = (
                ExecutionStatus.COMPLETE
                if result["status"] == "complete"
                else ExecutionStatus.PARTIAL
            )
            evidence = [
                EvidenceReference(
                    calculation_id=result["provenance"]["query_id"],
                    snapshot_id=context.snapshot_id,
                    metric_version=context.metric_version,
                )
            ]
        except (ValueError, TypeError, KeyError, duckdb.Error):
            error = "Metric request failed validation, access or resource limits."
        return EngineOutput(
            status=status,
            duration_ms=round((perf_counter() - started) * 1000, 2),
            evidence=evidence,
            result=result,
            error=error,
        )


class IngestionEngine:
    identity = "ingestion"
    version = "1.0"

    def __init__(self, sources: dict[str, Source]):
        self.sources = dict(sources)

    def execute(self, request: EngineInput) -> EngineOutput:
        started = perf_counter()
        status = ExecutionStatus.FAILED
        result = {}
        error = None
        try:
            if request.context.tenant_id != "local" or set(request.parameters) != {"source_id"}:
                raise ValueError("Invalid local ingestion request")
            source_id = request.parameters["source_id"]
            if not isinstance(source_id, str) or source_id not in self.sources:
                raise ValueError("Source is not configured")
            path, manifest = ingest(self.sources[source_id])
            result = {
                "dataset_id": path.name,
                "dataset_version": manifest["dataset_version"],
                "row_count": manifest["tables"]["records"]["rows"],
                "validation": manifest["validation"]["status"],
            }
            status = ExecutionStatus.COMPLETE
        except (ValueError, TypeError, KeyError, OSError):
            error = "Ingestion request failed validation, access or publication."
        return EngineOutput(
            status=status,
            duration_ms=round((perf_counter() - started) * 1000, 2),
            result=result,
            error=error,
        )
