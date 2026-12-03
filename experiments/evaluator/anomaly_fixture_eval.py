"""Offline deterministic detector exercise; this is not the scenario evaluation.

Matching protocol is fixed in code before running: each incident can match at most
one expected window, and each expected window at most one incident; any other
incident is a false positive. The false-alarm rate uses unique flagged negative
periods divided by negative periods, not the count of overlapping detector alerts.
"""

import json
import random
import sys
from datetime import date, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "backend"))
from app.anomaly.detectors import detect
from app.anomaly.incidents import consolidate


def sample(seed, spikes):
    rng = random.Random(seed)
    start = date(2020, 1, 1)
    return [
        {
            "date": start + timedelta(days=i),
            "value": 180.0 if i in spikes else float(rng.randint(95, 105)),
            "observation_count": 100,
        }
        for i in range(60)
    ]


def main():
    start = date(2020, 1, 1)
    windows = [
        (start + timedelta(days=i), start + timedelta(days=i + 1)) for i in (32, 47)
    ]
    tp = fp = fn = negative_days = false_alarm_days = 0
    delays = []
    per_series = []
    for label, values, expected in [
        ("injected", sample(314159, {32, 47}), windows),
        ("control", sample(271828, set()), []),
    ]:
        alerts = detect(values)
        incidents = consolidate(
            alerts,
            dataset_id=label,
            dataset_version="fixture-1",
            metric_id="value",
            metric_version="1",
            grain="day",
        )
        unmatched = set(range(len(expected)))
        series_tp = series_fp = 0
        for incident in incidents:
            lo, hi = (
                date.fromisoformat(incident["date"]),
                date.fromisoformat(incident["end_date"]),
            )
            matches = [
                i
                for i in sorted(unmatched)
                if lo <= expected[i][1] and hi >= expected[i][0]
            ]
            if matches:
                i = matches[0]
                unmatched.remove(i)
                series_tp += 1
                delays.append(max(0, (lo - expected[i][0]).days))
            else:
                series_fp += 1
        series_fn = len(unmatched)
        negative = {
            item["date"]
            for item in values[8:]
            if not any(lo <= item["date"] <= hi for lo, hi in expected)
        }
        flagged = {date.fromisoformat(alert["date"]) for alert in alerts}
        nfalse = len(negative & flagged)
        tp += series_tp
        fp += series_fp
        fn += series_fn
        negative_days += len(negative)
        false_alarm_days += nfalse
        per_series.append(
            {
                "series": label,
                "tp": series_tp,
                "fp": series_fp,
                "fn": series_fn,
                "incident_count": len(incidents),
                "false_alarm_days": nfalse,
            }
        )
    precision = tp / (tp + fp) if tp + fp else None
    recall = tp / (tp + fn) if tp + fn else None
    f1 = (
        2 * precision * recall / (precision + recall)
        if precision is not None and recall is not None and precision + recall
        else None
    )
    result = {
        "evaluation": "seeded illustrative fixtures; not scenario accuracy",
        "tp": tp,
        "fp": fp,
        "fn": fn,
        "precision": precision,
        "recall": recall,
        "f1": f1,
        "false_alarm_days": false_alarm_days,
        "negative_days": negative_days,
        "false_alarm_rate": false_alarm_days / negative_days,
        "detection_delays_days": delays,
        "series": per_series,
    }
    print(json.dumps(result, indent=2))
    Path(__file__).with_name("phase5_fixture_eval_monitored.json").write_text(
        json.dumps(result, indent=2), encoding="utf-8"
    )


if __name__ == "__main__":
    main()
