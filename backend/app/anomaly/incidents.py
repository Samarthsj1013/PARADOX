"""Deterministic consolidation of adjacent same-direction detector evidence."""

import hashlib
import json
from datetime import date

from app.warehouse.operations import _advance


def consolidate(
    alerts,
    *,
    dataset_id,
    dataset_version,
    metric_id,
    metric_version,
    grain,
    segment=None,
    configuration=None,
    mode=None,
):
    """Combine same-day and adjacent same-direction observations for one segment.

    Severity is a descriptive within-metric relative deviation, not a probability.
    A zero baseline has unknown relative materiality and is not given a severity.
    """
    groups = {}
    for alert in alerts:
        groups.setdefault(alert["date"], []).append(alert)
    windows = []
    for day, evidence in sorted(groups.items()):
        directions = frozenset(item.get("direction", "unknown") for item in evidence)
        if (
            windows
            and _advance(date.fromisoformat(windows[-1]["end_date"]), grain).isoformat() == day
            and windows[-1]["directions"] == directions
        ):
            windows[-1]["end_date"] = day
            windows[-1]["evidence"].extend(evidence)
        else:
            windows.append(
                {"date": day, "end_date": day, "directions": directions, "evidence": list(evidence)}
            )
    incidents = []
    for window in windows:
        evidence = sorted(
            window["evidence"], key=lambda item: (item["date"], item["detector"], item["version"])
        )
        identity = {
            "dataset_id": dataset_id,
            "dataset_version": dataset_version,
            "metric_id": metric_id,
            "metric_version": metric_version,
            "grain": grain,
            "segment": segment or {},
            "configuration": configuration or {},
            "date": window["date"],
        }
        if mode is not None:
            identity["mode"] = mode
        key = json.dumps(identity, sort_keys=True, separators=(",", ":"))
        magnitudes = [
            abs(item["relative_deviation"])
            for item in evidence
            if item["relative_deviation"] is not None
        ]
        magnitude = max(magnitudes, default=None)
        severity = (
            "unknown"
            if magnitude is None
            else "high"
            if magnitude >= 1.0
            else "medium"
            if magnitude >= 0.5
            else "low"
        )
        incidents.append(
            {
                "incident_id": hashlib.sha256(key.encode()).hexdigest(),
                **identity,
                "end_date": window["end_date"],
                "severity": severity,
                "severity_basis": "maximum absolute relative deviation among detector baselines",
                "severity_thresholds": {"medium": 0.5, "high": 1.0},
                "evidence": evidence,
            }
        )
    return incidents
