"""Quality-gated retrospective detection over warehouse metrics."""

from datetime import date

from app.anomaly.detectors import detect
from app.quality.reliability import metric_gate
from app.quality.rules import assess
from app.warehouse.metrics import METRICS
from app.warehouse.operations import series


def analyze(warehouse, metric_id: str, start: date, end: date, grain: str, mode="chronological"):
    if metric_id not in METRICS:
        raise ValueError("unknown metric")
    if grain not in {"day", "week", "month"}:
        raise ValueError("unsupported grain")
    if end <= start or (end - start).days > 3660:
        raise ValueError("invalid date range")
    if mode not in {"retrospective", "chronological"}:
        raise ValueError("unsupported analysis mode")
    if mode == "chronological":
        return {
            "dataset_id": warehouse.snapshot,
            "dataset_version": warehouse.manifest["dataset_version"],
            "metric_id": metric_id,
            "metric_version": METRICS[metric_id].version,
            "grain": grain,
            "mode": mode,
            "quality": {
                "status": "UNAVAILABLE",
                "reason": "Historical quality scope is not implemented.",
            },
            "observations": [],
            "alerts": [],
            "status": "unavailable",
            "limitations": [
                "Chronological detection requires historical quality and availability checks."
            ],
        }
    quality = metric_gate(assess(warehouse), metric_id, warehouse.dataset_type)
    result = {
        "dataset_id": warehouse.snapshot,
        "dataset_version": warehouse.manifest["dataset_version"],
        "metric_id": metric_id,
        "metric_version": METRICS[metric_id].version,
        "grain": grain,
        "mode": mode,
        "quality": quality,
        "observations": [],
        "alerts": [],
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
        result["observations"].append(
            {
                "date": date.fromisoformat(row["time_window"]["start"]),
                "value": row["value"],
                "status": row["status"],
                "observation_count": row["observation_count"],
            }
        )
    result["alerts"] = detect(result["observations"], grain=grain)
    count = sum(
        item["status"] == "complete" and item["value"] is not None
        for item in result["observations"]
    )
    result["status"] = (
        "anomalies_detected"
        if result["alerts"]
        else "no_anomaly"
        if count >= 9
        else "insufficient_evidence"
    )
    return result
