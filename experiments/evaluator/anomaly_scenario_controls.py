"""Compare approved scenario metrics against the documented 60-day control.

These offline aggregate contrasts describe observable effects; they are not
chronological detector reference observations or incident-level accuracy scores.
"""

import json
import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "backend"))
from app.warehouse.core import Warehouse
from app.warehouse.operations import grouped
from app.warehouse.query import evaluate

CONTROL = "e90a040c-d9ac-4940-bead-b66cbb354d06"
CASES = [
    (2, "edc6c8c5-e5b8-4314-8548-f5519883385e", "stockout_rate"),
    (3, "298f83d5-8393-4b26-b769-bc354997c9c1", "payment_success_rate"),
    (4, "baade497-0ca4-4bb0-940a-2f316d5fbb83", "order_volume"),
    (6, "f15a53a0-e565-45d1-b6ff-5e45a70f202e", "return_rate"),
    (8, "0e868ce2-19b4-4a93-a05a-0c2d48b4d41c", "average_order_value"),
    (9, "042a2254-a931-4beb-94ed-c0522269af56", "on_time_delivery_rate"),
    (10, "5b60d372-7031-4a24-89f3-ea2639592e1a", "conversion_rate"),
    (13, "6761dcf1-ef42-4160-9cdd-b51d0b9942b0", "stockout_rate"),
    (16, "44645e4f-8094-4980-8b9c-a9bc75feafdc", "payment_success_rate"),
]


def main():
    start, end = date(2024, 1, 1), date(2024, 3, 1)
    with Warehouse(CONTROL) as warehouse:
        control = {
            metric: evaluate(warehouse, metric, start, end) for _, _, metric in CASES
        }
    outcomes = []
    for number, snapshot, metric in CASES:
        with Warehouse(snapshot) as warehouse:
            scenario = evaluate(warehouse, metric, start, end)
        baseline = control[metric]
        outcomes.append(
            {
                "case": number,
                "metric": metric,
                "control_value": baseline["value"],
                "control_status": baseline["status"],
                "scenario_value": scenario["value"],
                "scenario_status": scenario["status"],
                "difference": (
                    scenario["value"] - baseline["value"]
                    if scenario["value"] is not None and baseline["value"] is not None
                    else None
                ),
            }
        )
    window_start, window_end = date(2024, 1, 11), date(2024, 2, 10)

    def north_sales(snapshot):
        with Warehouse(snapshot) as warehouse:
            result = grouped(
                warehouse,
                "gross_sales",
                window_start,
                window_end,
                dimension="region",
                filter_dimension="region",
                filter_value="North",
                limit=1,
            )
            return result["rows"][0]["value"]

    control_north = north_sales(CONTROL)
    regional = [
        {
            "case": number,
            "metric": "gross_sales",
            "segment": {"region": "North"},
            "window": [window_start.isoformat(), window_end.isoformat()],
            "control_value": control_north,
            "scenario_value": north_sales(snapshot),
        }
        for number, snapshot in [
            (1, "46585550-e9c3-4229-898e-14acfe1e1843"),
            (18, "167d35cc-c38c-4937-825e-cbf529b4c31b"),
        ]
    ]
    output = {
        "control": CONTROL,
        "window": [start.isoformat(), end.isoformat()],
        "limitation": "Offline aggregate contrasts, not detector scores or historical in-scenario baselines.",
        "cases": outcomes,
        "regional_cases": regional,
    }
    print(json.dumps(output, indent=2))
    Path(__file__).with_name("phase5_scenario_control_results.json").write_text(
        json.dumps(output, indent=2), encoding="utf-8"
    )


if __name__ == "__main__":
    main()
