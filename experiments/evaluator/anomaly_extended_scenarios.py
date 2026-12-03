"""Evaluate scenario windows and segments not covered by the first 60-day screen.

These retrospective descriptive runs do not assign causal attribution or estimate
blind detection accuracy. The cases and windows were chosen after exploration.
"""

import json
import sys
from datetime import date, timedelta
from pathlib import Path
from time import perf_counter

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "backend"))
from app.anomaly.service import analyze
from app.warehouse.core import Warehouse

CASES = [
    (
        5,
        "16592fe8-df1b-4bcf-ac80-1c9b9182b87b",
        "customer_churn_rate",
        220,
        "week",
        None,
        None,
    ),
    (
        7,
        "e8243899-0447-45a2-b028-22cc5962867c",
        "order_volume",
        365,
        "week",
        None,
        None,
    ),
    (
        14,
        "b23ce013-bc1e-4d2f-a064-f690f7b21c41",
        "order_volume",
        365,
        "week",
        None,
        None,
    ),
    (
        15,
        "8a7ab487-4e76-42ef-9346-0b6d345cb6c9",
        "conversion_rate",
        365,
        "week",
        None,
        None,
    ),
    (
        16,
        "44645e4f-8094-4980-8b9c-a9bc75feafdc",
        "payment_success_rate",
        60,
        "day",
        "payment_method",
        "card",
    ),
]


def main():
    outcomes = []
    for number, snapshot, metric, days, grain, dimension, segment in CASES:
        with Warehouse(snapshot) as warehouse:
            start = date.fromisoformat(warehouse.manifest["date_start"])
            end = min(
                start + timedelta(days=days),
                date.fromisoformat(warehouse.manifest["date_end_exclusive"]),
            )
            started = perf_counter()
            result = analyze(
                warehouse,
                metric,
                start,
                end,
                grain,
                "retrospective",
                dimension,
                segment,
            )
        outcomes.append(
            {
                "case": number,
                "metric": metric,
                "grain": grain,
                "segment": result["segment"],
                "start": start.isoformat(),
                "end_exclusive": end.isoformat(),
                "quality": result["quality"]["status"],
                "status": result["status"],
                "observation_count": len(result["observations"]),
                "complete_observations": sum(
                    observation["status"] == "complete"
                    for observation in result["observations"]
                ),
                "incident_dates": [
                    incident["date"] for incident in result["incidents"]
                ],
                "elapsed_ms": round((perf_counter() - started) * 1000, 2),
            }
        )
    output = {
        "limitation": "Exploratory retrospective windows chosen after inspection; no causal or blind accuracy claim.",
        "cases": outcomes,
    }
    print(json.dumps(output, indent=2))
    Path(__file__).with_name("phase5_extended_scenario_results.json").write_text(
        json.dumps(output, indent=2), encoding="utf-8"
    )


if __name__ == "__main__":
    main()
