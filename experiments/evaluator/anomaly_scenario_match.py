"""Exploratory, reproducible scenario matching; not a blind holdout evaluation.

Case 15 has an observable aggregate conversion shift at its recorded traffic-shift
day. Its intervention window ends at the scenario end. One incident can match that
window; additional incidents are unmatched, including duplicates inside the window.
The scenario and its outputs were inspected before this protocol was written, so
these numbers are not an unbiased final evaluation or a claim about other cases.
"""

import json
import sys
from datetime import date, timedelta
from pathlib import Path
from time import perf_counter

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "backend"))
from app.anomaly.service import analyze
from app.warehouse.core import Warehouse

SNAPSHOT = "8a7ab487-4e76-42ef-9346-0b6d345cb6c9"


def main():
    truth_path = Path(__file__).parent / "ground_truth" / f"{SNAPSHOT}.json"
    truth = json.loads(truth_path.read_text(encoding="utf-8"))
    with Warehouse(SNAPSHOT) as warehouse:
        start = date.fromisoformat(warehouse.manifest["date_start"])
        end = min(
            start + timedelta(days=truth["end_day"]),
            date.fromisoformat(warehouse.manifest["date_end_exclusive"]),
        )
        onset = start + timedelta(days=truth["controls"]["traffic_shift_day"])
        started = perf_counter()
        result = analyze(
            warehouse, "conversion_rate", start, end, "week", "retrospective"
        )
        elapsed_ms = round((perf_counter() - started) * 1000, 2)

    matched = None
    false_positives = []
    duplicate_in_window = 0
    for incident in result["incidents"]:
        lo, hi = (
            date.fromisoformat(incident["date"]),
            date.fromisoformat(incident["end_date"]),
        )
        overlaps = lo < end and hi + timedelta(days=7) > onset
        if overlaps and matched is None:
            matched = incident
        else:
            false_positives.append(incident)
            duplicate_in_window += int(overlaps)
    tp, fn, fp = int(matched is not None), int(matched is None), len(false_positives)
    eligible_negative = {
        observation["date"]
        for observation in result["observations"][8:]
        if observation["status"] == "complete"
        and observation["date"] + timedelta(days=7) <= onset
    }
    flagged_negative = {
        date.fromisoformat(alert["date"])
        for alert in result["alerts"]
        if date.fromisoformat(alert["date"]) in eligible_negative
    }
    precision = tp / (tp + fp) if tp + fp else None
    recall = tp / (tp + fn) if tp + fn else None
    f1 = 2 * precision * recall / (precision + recall) if precision and recall else 0.0
    output = {
        "protocol": "Exploratory single-case retrospective matching after scenario inspection; not blind or representative.",
        "case": 15,
        "metric": "conversion_rate",
        "grain": "week",
        "quality": result["quality"]["status"],
        "status": result["status"],
        "window": [onset.isoformat(), end.isoformat()],
        "tp": tp,
        "fp_unmatched_incidents": fp,
        "unmatched_inside_window": duplicate_in_window,
        "fn": fn,
        "precision": precision,
        "recall": recall,
        "f1": f1,
        "false_alarm_periods": len(flagged_negative),
        "eligible_negative_periods": len(eligible_negative),
        "false_alarm_rate": len(flagged_negative) / len(eligible_negative)
        if eligible_negative
        else None,
        "detection_delay_days": max(
            0, (date.fromisoformat(matched["date"]) - onset).days
        )
        if matched
        else None,
        "incident_dates": [incident["date"] for incident in result["incidents"]],
        "elapsed_ms": elapsed_ms,
        "limitations": result["limitations"],
    }
    print(json.dumps(output, indent=2))
    Path(__file__).with_name("phase5_scenario_match_results.json").write_text(
        json.dumps(output, indent=2), encoding="utf-8"
    )


if __name__ == "__main__":
    main()
