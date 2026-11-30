"""Adapter to the established local engine contract for snapshot-wide quality."""

import json
from datetime import datetime
from time import perf_counter
from uuid import uuid4

import duckdb

from app.engines.contracts import EngineInput, EngineOutput, EvidenceReference, ExecutionStatus
from app.quality.reliability import metric_gate
from app.quality.rules import assess
from app.warehouse.core import Warehouse
from app.warehouse.metrics import METRICS


class QualityEngine:
    identity = "quality"
    version = "1.0"

    def execute(self, request: EngineInput) -> EngineOutput:
        started = perf_counter()
        status, result, evidence, error = ExecutionStatus.FAILED, {}, [], None
        try:
            context = request.context
            if context.tenant_id != "local" or context.as_of.utcoffset() is None:
                raise ValueError("Invalid local tenant or as-of timestamp")
            if set(request.parameters) - {"metric_id"}:
                raise ValueError("Unsupported quality parameters")
            metric = request.parameters.get("metric_id")
            if metric is not None and (
                not isinstance(metric, str)
                or metric not in METRICS
                or METRICS[metric].version != context.metric_version
            ):
                raise ValueError("Unsupported metric or version")
            # The current full assessment executes many bounded SQL statements.
            # Reserve a conservative cap rather than silently exceeding the caller's budget.
            if context.budget.max_queries < 256:
                raise ValueError("Quality assessment query budget is insufficient")
            with Warehouse(
                context.snapshot_id, timeout_seconds=min(30, context.budget.timeout_seconds)
            ) as warehouse:
                approval_record = json.loads(
                    warehouse.registry._entry(context.snapshot_id).read_text(encoding="utf-8")
                )
                approval_time = datetime.fromisoformat(approval_record["updated_at"])
                if approval_time.utcoffset() is None or context.as_of < approval_time:
                    raise ValueError("Snapshot was not approved as of the requested time")
                published = warehouse.manifest.get("generated_at") or warehouse.manifest.get(
                    "ingested_at"
                )
                if (
                    not published
                    or datetime.fromisoformat(published).utcoffset() is None
                    or context.as_of < datetime.fromisoformat(published)
                ):
                    raise ValueError("Snapshot was not yet available as of the requested time")
                for relation, columns in warehouse.columns.items():
                    if "available_at" in columns:
                        latest = warehouse.connection.execute(
                            f"SELECT max(available_at) FROM stg_{relation}"
                        ).fetchone()[0]
                        if latest is not None and latest > context.as_of:
                            raise ValueError(
                                "Snapshot includes observations after the requested time"
                            )
                report = assess(warehouse)
                gate = metric_gate(report, metric, warehouse.dataset_type) if metric else None
                calculation_id = str(uuid4())
                result = {
                    "report": report,
                    "gate": gate,
                    "calculation_id": calculation_id,
                    "as_of": context.as_of.isoformat(),
                }
                status = (
                    ExecutionStatus.BLOCKED
                    if gate and gate["status"] == "BLOCKED"
                    else ExecutionStatus.PARTIAL
                    if gate and gate["status"] in {"WARNING", "UNAVAILABLE"}
                    else ExecutionStatus.COMPLETE
                )
                evidence = [
                    EvidenceReference(
                        calculation_id=calculation_id,
                        snapshot_id=context.snapshot_id,
                        metric_version=context.metric_version,
                    )
                ]
        except (ValueError, TypeError, KeyError, OSError, duckdb.Error):
            error = "Quality request failed validation, access, as-of boundary or resource limits."
        return EngineOutput(
            status=status,
            duration_ms=round((perf_counter() - started) * 1000, 2),
            result=result,
            evidence=evidence,
            error=error,
        )
