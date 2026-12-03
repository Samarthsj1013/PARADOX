"""Quality-gated retrospective detection over warehouse metrics."""

import hashlib
import json
from datetime import date, datetime, time
from zoneinfo import ZoneInfo

from app.anomaly.detectors import detect, registry
from app.anomaly.history import event_time_series
from app.anomaly.incidents import consolidate
from app.anomaly.quality_history import HistoricalUnavailable, historical_quality_scope
from app.quality.reliability import metric_gate
from app.quality.rules import assess
from app.warehouse.metrics import METRICS
from app.warehouse.operations import grouped, series

CHRONOLOGICAL_METRICS = {"gross_sales", "order_volume", "payment_success_rate", "stockout_rate"}
MINIMUM_SUPPORT = {
    "conversion_rate": 30,
    "payment_success_rate": 30,
    "stockout_rate": 30,
    "return_rate": 30,
    "on_time_delivery_rate": 30,
    "customer_retention_rate": 30,
    "customer_churn_rate": 30,
}


def _enrich_alerts(alerts, warehouse, metric_id, grain, mode, segment, reference_window):
    definitions = {definition["id"]: definition for definition in registry()}
    for alert in alerts:
        identity = {
            "dataset_id": warehouse.snapshot,
            "dataset_version": warehouse.manifest["dataset_version"],
            "metric_id": metric_id,
            "metric_version": METRICS[metric_id].version,
            "grain": grain,
            "mode": mode,
            "segment": segment,
            "date": alert["date"],
            "detector": alert["detector"],
            "detector_version": alert["version"],
            "reference_window": reference_window,
        }
        encoded = json.dumps(identity, sort_keys=True, separators=(",", ":"))
        alert["anomaly_id"] = hashlib.sha256(encoded.encode()).hexdigest()
        alert["context"] = identity
        alert["detector_definition"] = definitions[alert["detector"]]
        alert["provenance"] = {
            "mode": mode,
            "currency": warehouse.currency
            if METRICS[metric_id].unit.startswith("currency")
            else None,
            "source_checksums": {
                name: metadata["sha256"]
                for name, metadata in warehouse.manifest.get("tables", {}).items()
                if (name in METRICS[metric_id].tables or name == "transactions")
                and "sha256" in metadata
            },
        }


def _sufficient_history(observations, metric_id, reference_window):
    for index, item in enumerate(observations):
        if item["status"] != "complete" or item["value"] is None:
            continue
        prior = [
            row
            for row in observations[max(0, index - reference_window) : index]
            if row["status"] == "complete" and row["value"] is not None
        ]
        if len(prior) < 8:
            continue
        if metric_id != "order_volume":
            return True
        support = [row["observation_count"] for row in prior]
        if all(count is not None and count >= 0 for count in support) and sum(support) >= 30:
            return True
    return False


def _chronological(
    warehouse, metric_id, start, end, grain, dimension=None, segment=None, reference_window=28
):
    """Simulate event-time decisions from a currently approved synthetic snapshot."""
    rows = event_time_series(warehouse, metric_id, start, end, grain)
    if len(rows) > 60:
        raise ValueError("too many historical observations")
    observations = []
    gates = []
    for row in rows:
        cutoff_day = date.fromisoformat(row["time_window"]["end_exclusive"])
        cutoff = datetime.combine(cutoff_day, time.min, tzinfo=ZoneInfo("Asia/Kolkata"))
        if dimension:
            original_manifest = warehouse.manifest
            try:
                warehouse.manifest = {**original_manifest, "validation": {"status": "passed"}}
                groups = grouped(
                    warehouse,
                    metric_id,
                    date.fromisoformat(row["time_window"]["start"]),
                    cutoff_day,
                    dimension=dimension,
                    limit=1,
                    filter_dimension=dimension,
                    filter_value=segment,
                    as_of=cutoff,
                )
            finally:
                warehouse.manifest = original_manifest
            selected = groups["rows"][0] if groups["rows"] else None
            row["value"] = selected["value"] if selected else None
            row["observation_count"] = (
                selected.get("denominator", selected.get("order_count")) if selected else 0
            )
            if selected is None or (row["observation_count"] or 0) < 30:
                row["status"] = "insufficient_observations"
            elif groups["status"] != "complete":
                row["status"] = groups["status"]
        with historical_quality_scope(warehouse, cutoff):
            report = assess(warehouse, inventory_closed_before=cutoff_day, metric_scope=metric_id)
            gate = metric_gate(report, metric_id, warehouse.dataset_type)
        status = row["status"]
        if gate["status"] in {"BLOCKED", "UNAVAILABLE"}:
            status = "quality_blocked" if gate["status"] == "BLOCKED" else "unavailable"
        elif row["observation_count"] is not None and row[
            "observation_count"
        ] < MINIMUM_SUPPORT.get(metric_id, 0):
            status = "insufficient_observations"
        observations.append(
            {
                "date": date.fromisoformat(row["time_window"]["start"]),
                "value": row["value"] if status not in {"quality_blocked", "unavailable"} else None,
                "status": status,
                "observation_count": row["observation_count"],
                "quality_status": gate["status"],
                "quality_reason": gate.get("reason"),
            }
        )
        gates.append(gate)
    alerts = detect(
        observations,
        grain=grain,
        window=reference_window,
        minimum_reference_support=30 if metric_id == "order_volume" else 0,
    )
    by_date = {item["date"].isoformat(): item for item in observations}
    for alert in alerts:
        observation = by_date[alert["date"]]
        alert["quality_status"] = observation["quality_status"]
        alert["quality_reason"] = observation["quality_reason"]
        alert["observation_count"] = observation["observation_count"]
        index = next(
            i for i, item in enumerate(observations) if item["date"].isoformat() == alert["date"]
        )
        alert["reference_quality_warnings"] = [
            item["date"].isoformat()
            for item in observations[max(0, index - reference_window) : index]
            if item["status"] == "complete" and item["quality_status"] == "WARNING"
        ]
    selected_segment = {dimension: segment} if dimension else {}
    _enrich_alerts(
        alerts, warehouse, metric_id, grain, "chronological", selected_segment, reference_window
    )
    incidents = consolidate(
        alerts,
        dataset_id=warehouse.snapshot,
        dataset_version=warehouse.manifest["dataset_version"],
        metric_id=metric_id,
        metric_version=METRICS[metric_id].version,
        grain=grain,
        segment=selected_segment,
        configuration={"reference_window": reference_window},
        mode="chronological",
    )
    sufficient = _sufficient_history(observations, metric_id, reference_window)
    status = (
        "anomalies_detected"
        if alerts
        else "no_anomaly"
        if sufficient
        else "quality_blocked"
        if observations and all(item["status"] == "quality_blocked" for item in observations)
        else "unavailable"
        if observations and all(item["status"] == "unavailable" for item in observations)
        else "insufficient_evidence"
    )
    return {
        "dataset_id": warehouse.snapshot,
        "dataset_version": warehouse.manifest["dataset_version"],
        "metric_id": metric_id,
        "metric_version": METRICS[metric_id].version,
        "grain": grain,
        "mode": "chronological",
        "segment": selected_segment,
        "configuration": {"reference_window": reference_window},
        "quality": gates[-1] if gates else {"status": "UNAVAILABLE"},
        "observations": observations,
        "alerts": alerts,
        "incidents": incidents,
        "status": status,
        "limitations": [
            "Synthetic event-time simulation using recorded row availability; the snapshot was not necessarily published or approved at the historical cutoff.",
            "Quality gates are evaluated at each bucket end; source state is assumed accurate at its recorded availability timestamp.",
            "Detection is descriptive and does not identify causes or statistical significance.",
        ],
    }


def analyze(
    warehouse,
    metric_id: str,
    start: date,
    end: date,
    grain: str,
    mode="chronological",
    dimension=None,
    segment=None,
    reference_window=28,
):
    if metric_id not in METRICS:
        raise ValueError("unknown metric")
    if grain not in {"day", "week", "month"}:
        raise ValueError("unsupported grain")
    if end <= start or (end - start).days > 3660:
        raise ValueError("invalid date range")
    if mode not in {"retrospective", "chronological"}:
        raise ValueError("unsupported analysis mode")
    if not isinstance(reference_window, int) or not 8 <= reference_window <= 60:
        raise ValueError("invalid reference window")
    if (dimension is None) != (segment is None) or (segment is not None and len(segment) > 128):
        raise ValueError("invalid segment filter")
    if mode == "chronological":
        if dimension and dimension not in METRICS[metric_id].describe()["supported_dimensions"]:
            raise ValueError("unsupported dimension for metric")
        if (
            warehouse.dataset_type == "synthetic"
            and hasattr(warehouse, "columns")
            and metric_id in CHRONOLOGICAL_METRICS
        ):
            try:
                return _chronological(
                    warehouse, metric_id, start, end, grain, dimension, segment, reference_window
                )
            except HistoricalUnavailable:
                pass
        return {
            "dataset_id": warehouse.snapshot,
            "dataset_version": warehouse.manifest["dataset_version"],
            "metric_id": metric_id,
            "metric_version": METRICS[metric_id].version,
            "grain": grain,
            "mode": mode,
            "configuration": {"reference_window": reference_window},
            "quality": {
                "status": "UNAVAILABLE",
                "reason": "Historical event-time simulation is unsupported for this metric or source.",
            },
            "observations": [],
            "alerts": [],
            "incidents": [],
            "status": "unavailable",
            "limitations": [
                "Chronological detection requires historical quality and availability checks."
            ],
        }
    quality = metric_gate(assess(warehouse), metric_id, warehouse.dataset_type)
    if dimension and dimension not in quality.get("scope", {}).get("supported_dimensions", []):
        raise ValueError("unsupported dimension for metric")
    result = {
        "dataset_id": warehouse.snapshot,
        "dataset_version": warehouse.manifest["dataset_version"],
        "metric_id": metric_id,
        "metric_version": METRICS[metric_id].version,
        "grain": grain,
        "mode": mode,
        "segment": {dimension: segment} if dimension else {},
        "configuration": {"reference_window": reference_window},
        "quality": quality,
        "observations": [],
        "alerts": [],
        "incidents": [],
        "status": "insufficient_evidence",
        "limitations": [
            "Quality is evaluated snapshot-wide, not as of individual observations.",
            "Metric values use the current availability cutoff; results are retrospective.",
            "Detection is descriptive and does not identify causes or statistical significance.",
        ],
    }
    if quality["status"] in {"BLOCKED", "UNAVAILABLE"}:
        result["status"] = "quality_blocked" if quality["status"] == "BLOCKED" else "unavailable"
        return result
    rows = series(warehouse, metric_id, start, end, grain)
    for row in rows:
        if dimension:
            bounds = row["time_window"]
            groups = grouped(
                warehouse,
                metric_id,
                date.fromisoformat(bounds["start"]),
                date.fromisoformat(bounds["end_exclusive"]),
                dimension=dimension,
                limit=1,
                filter_dimension=dimension,
                filter_value=segment,
            )
            selected = groups["rows"][0] if groups["rows"] else None
            row["value"] = selected["value"] if selected else None
            row["observation_count"] = (
                selected.get("denominator", selected.get("order_count")) if selected else 0
            )
            if selected is None or (row["observation_count"] or 0) < 30:
                row["status"] = "insufficient_observations"
            elif groups["status"] != "complete":
                row["status"] = groups["status"]
        elif row["observation_count"] is not None and row[
            "observation_count"
        ] < MINIMUM_SUPPORT.get(metric_id, 0):
            row["status"] = "insufficient_observations"
        result["observations"].append(
            {
                "date": date.fromisoformat(row["time_window"]["start"]),
                "value": row["value"],
                "status": row["status"],
                "observation_count": row["observation_count"],
            }
        )
    result["alerts"] = detect(
        result["observations"],
        grain=grain,
        window=reference_window,
        minimum_reference_support=30 if metric_id == "order_volume" else 0,
    )
    by_date = {item["date"].isoformat(): item for item in result["observations"]}
    for alert in result["alerts"]:
        alert["quality_status"] = quality["status"]
        alert["quality_reason"] = quality.get("reason")
        alert["reference_quality_warnings"] = []
        alert["observation_count"] = by_date[alert["date"]]["observation_count"]
    _enrich_alerts(
        result["alerts"], warehouse, metric_id, grain, mode, result["segment"], reference_window
    )
    result["incidents"] = consolidate(
        result["alerts"],
        dataset_id=warehouse.snapshot,
        dataset_version=warehouse.manifest["dataset_version"],
        metric_id=metric_id,
        metric_version=METRICS[metric_id].version,
        grain=grain,
        segment=result["segment"],
        configuration={"reference_window": reference_window},
        mode="retrospective",
    )
    sufficient = _sufficient_history(result["observations"], metric_id, reference_window)
    result["status"] = (
        "anomalies_detected"
        if result["alerts"]
        else "no_anomaly"
        if sufficient
        else "insufficient_evidence"
    )
    return result
