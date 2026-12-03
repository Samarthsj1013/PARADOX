"""Post-inspection temporal/directional matching for scorable scenario proxies.

The rules below were written after the snapshots were explored. They are not a
blind or representative estimate. Day-zero interventions lack a pre-intervention
reference; a temporal match is not proof that an alert detected the intervention.
"""

import json
import sys
from datetime import date, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "backend"))
from app.anomaly.service import analyze
from app.warehouse.core import Warehouse

# Scenario, snapshot, metric, grain, evaluation days, intervention onset, direction.
CASES = [
    (
        2,
        "edc6c8c5-e5b8-4314-8548-f5519883385e",
        "stockout_rate",
        "day",
        60,
        0,
        "increase",
    ),
    (
        4,
        "baade497-0ca4-4bb0-940a-2f316d5fbb83",
        "order_volume",
        "day",
        60,
        0,
        "decrease",
    ),
    (
        6,
        "f15a53a0-e565-45d1-b6ff-5e45a70f202e",
        "return_rate",
        "day",
        60,
        0,
        "increase",
    ),
    (
        8,
        "0e868ce2-19b4-4a93-a05a-0c2d48b4d41c",
        "average_order_value",
        "day",
        60,
        0,
        "increase",
    ),
    (
        10,
        "5b60d372-7031-4a24-89f3-ea2639592e1a",
        "conversion_rate",
        "day",
        60,
        0,
        "decrease",
    ),
    (
        13,
        "6761dcf1-ef42-4160-9cdd-b51d0b9942b0",
        "stockout_rate",
        "day",
        60,
        0,
        "increase",
    ),
    (
        15,
        "8a7ab487-4e76-42ef-9346-0b6d345cb6c9",
        "conversion_rate",
        "week",
        365,
        180,
        "decrease",
    ),
]


def main():
    rows = []
    for number, snapshot, metric, grain, days, onset_days, direction in CASES:
        with Warehouse(snapshot) as warehouse:
            start = date.fromisoformat(warehouse.manifest["date_start"])
            end = min(
                start + timedelta(days=days),
                date.fromisoformat(warehouse.manifest["date_end_exclusive"]),
            )
            result = analyze(warehouse, metric, start, end, grain, "retrospective")
        onset = start + timedelta(days=onset_days)
        eligible = result["status"] not in {
            "insufficient_evidence",
            "quality_blocked",
            "unavailable",
        }
        matches = [
            incident
            for incident in result["incidents"]
            if onset <= date.fromisoformat(incident["date"]) < end
            and any(alert["direction"] == direction for alert in incident["evidence"])
        ]
        matched = matches[0] if eligible and matches else None
        rows.append(
            {
                "case": number,
                "status": result["status"],
                "quality": result["quality"]["status"],
                "eligible": eligible,
                "incident_count": len(result["incidents"]),
                "temporal_directional_matches": int(matched is not None),
                "unmatched_incidents": len(result["incidents"])
                - int(matched is not None),
                "unmatched_expected_windows": int(eligible and matched is None),
                "delay_days": (date.fromisoformat(matched["date"]) - onset).days
                if matched
                else None,
                "day_zero_intervention": onset_days == 0,
            }
        )
    tp = sum(row["temporal_directional_matches"] for row in rows if row["eligible"])
    fp = sum(row["unmatched_incidents"] for row in rows if row["eligible"])
    fn = sum(row["unmatched_expected_windows"] for row in rows if row["eligible"])
    precision = tp / (tp + fp) if tp + fp else None
    recall = tp / (tp + fn) if tp + fn else None
    output = {
        "limitation": "Post-inspection temporal/directional proxy; day-zero scenarios have no pre-intervention reference, and matches do not establish causes.",
        "cases": rows,
        "temporal_directional_matches": tp,
        "unmatched_incidents": fp,
        "unmatched_expected_windows": fn,
        "proxy_precision": precision,
        "proxy_recall": recall,
        "proxy_f1": 2 * precision * recall / (precision + recall)
        if precision and recall
        else 0.0,
    }
    print(json.dumps(output, indent=2))
    Path(__file__).with_name("phase5_multi_scenario_score.json").write_text(
        json.dumps(output, indent=2), encoding="utf-8"
    )


if __name__ == "__main__":
    main()
