"""Offline observable-scenario screening; no labels are imported by runtime code.

The metric mapping below is fixed before running. This exploratory screen does not
claim incident precision/recall: scenario labels do not define a common observable
onset, duration, expected direction, or adequate reference history for each metric.
"""

import json
import sys
from datetime import date, timedelta
from pathlib import Path
from time import perf_counter

import duckdb

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "backend"))
from app.anomaly.service import analyze
from app.warehouse.core import Warehouse

# Scenario identifiers and observable metrics are evaluator-only.
CASES = [
    (1, "46585550-e9c3-4229-898e-14acfe1e1843", "gross_sales", "region", "North"),
    (2, "edc6c8c5-e5b8-4314-8548-f5519883385e", "stockout_rate", None, None),
    (3, "298f83d5-8393-4b26-b769-bc354997c9c1", "payment_success_rate", None, None),
    (4, "baade497-0ca4-4bb0-940a-2f316d5fbb83", "order_volume", None, None),
    (5, "16592fe8-df1b-4bcf-ac80-1c9b9182b87b", "customer_churn_rate", None, None),
    (6, "f15a53a0-e565-45d1-b6ff-5e45a70f202e", "return_rate", None, None),
    (7, "e8243899-0447-45a2-b028-22cc5962867c", "order_volume", None, None),
    (8, "0e868ce2-19b4-4a93-a05a-0c2d48b4d41c", "average_order_value", None, None),
    (9, "042a2254-a931-4beb-94ed-c0522269af56", "on_time_delivery_rate", None, None),
    (10, "5b60d372-7031-4a24-89f3-ea2639592e1a", "conversion_rate", None, None),
    (11, "f4fd2a2e-2f95-4263-877e-1c4d49edc6a8", "gross_sales", None, None),
    (12, "bc98e5ae-afd2-4c25-a295-9dd8d378c87a", "gross_sales", None, None),
    (13, "6761dcf1-ef42-4160-9cdd-b51d0b9942b0", "stockout_rate", None, None),
    (14, "b23ce013-bc1e-4d2f-a064-f690f7b21c41", "order_volume", None, None),
    (15, "8a7ab487-4e76-42ef-9346-0b6d345cb6c9", "conversion_rate", None, None),
    (16, "44645e4f-8094-4980-8b9c-a9bc75feafdc", "payment_success_rate", None, None),
    (17, "1fbe0135-f55b-4308-8057-92c071fd66f1", "order_volume", None, None),
    (18, "167d35cc-c38c-4937-825e-cbf529b4c31b", "gross_sales", "region", "North"),
]


def main():
    outcomes = []
    for number, snapshot, metric, dimension, segment in CASES:
        started = perf_counter()
        try:
            with Warehouse(snapshot) as warehouse:
                start = date.fromisoformat(warehouse.manifest["date_start"])
                end = min(
                    date.fromisoformat(warehouse.manifest["date_end_exclusive"]),
                    start + timedelta(days=60),
                )
                result = analyze(
                    warehouse,
                    metric,
                    start,
                    end,
                    "day",
                    "retrospective",
                    dimension,
                    segment,
                )
                outcome = {
                    "case": number,
                    "metric": metric,
                    "start": start.isoformat(),
                    "end_exclusive": end.isoformat(),
                    "status": result["status"],
                    "quality": result["quality"]["status"],
                    "incidents": len(result["incidents"]),
                    "incident_dates": [
                        incident["date"] for incident in result["incidents"]
                    ],
                    "observations": len(result["observations"]),
                }
        except (ValueError, RuntimeError, OSError, KeyError, duckdb.Error) as exc:
            outcome = {"case": number, "metric": metric, "error": type(exc).__name__}
        outcome["duration_ms"] = round((perf_counter() - started) * 1000, 2)
        outcomes.append(outcome)
        print(json.dumps(outcome), flush=True)
    destination = Path(__file__).with_name("phase5_screen_results.json")
    destination.write_text(json.dumps(outcomes, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
