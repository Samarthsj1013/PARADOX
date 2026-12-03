"""Frozen independent evaluation; run prepare before evaluate, never at import."""

import argparse
import hashlib
import importlib.util
import json
import sys
from dataclasses import replace
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))
from app.anomaly.detectors import registry
from app.anomaly.service import analyze
from app.datasets.config import GenerationConfig
from app.datasets.storage import publish
from app.datasets.synthetic import FunnelConfig
from app.warehouse.core import Warehouse
from app.warehouse.operations import grouped

HERE = Path(__file__).resolve().parent
PROTOCOL = HERE / "phase5_independent_protocol.md"
STATE = HERE / "ground_truth" / "phase5_independent_state.json"
RESULTS = HERE / "ground_truth" / "phase5_independent_results.json"
SEEDS = (81001, 81002, 81003)
ORDERS = 4000
CUSTOMERS = 1000
REGIONAL_MULTIPLIER = 0.15
START = date(2024, 1, 1)
END = date(2024, 5, 6)
ONSET = START + timedelta(days=70)
INTERVENTION_END = START + timedelta(days=105)
EXPECTED = {
    "rolling_mad": "1.0",
    "seasonal_weekday": "1.0",
    "sustained_shift": "1.0",
    "change_point": "1.2",
}
THRESHOLDS = {
    "rolling_mad": (8, 4.0, 1),
    "seasonal_weekday": (4, 4.0, 1),
    "sustained_shift": (8, 0.5, 3),
    "change_point": (8, 0.5, 4),
}


def protocol_hash():
    return hashlib.sha256(PROTOCOL.read_bytes()).hexdigest()


def save(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix(".tmp")
    temp.write_text(json.dumps(value, indent=2, default=str), encoding="utf-8")
    temp.replace(path)


def state():
    if STATE.exists():
        result = json.loads(STATE.read_text(encoding="utf-8"))
        if result["protocol_sha256"] != protocol_hash():
            raise ValueError("frozen protocol has changed")
        return result
    return {"protocol_sha256": protocol_hash(), "snapshots": {}}


def corruption_module():
    path = ROOT / "experiments" / "scenarios" / "corruption.py"
    spec = importlib.util.spec_from_file_location("phase5_corruption", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def prepare():
    data = state()
    base = FunnelConfig(calibrate_baseline=False)
    controls = {
        "control": base,
        "regional": replace(
            base,
            demand_region="North",
            demand_multiplier=REGIONAL_MULTIPLIER,
            intervention_start_day=70,
            intervention_end_day=105,
        ),
        "payment": replace(
            base,
            disrupted_gateway="card",
            disrupted_failure_probability=0.95,
            intervention_start_day=70,
            intervention_end_day=105,
        ),
    }
    corrupt = corruption_module()
    for seed in SEEDS:
        snapshots = data["snapshots"].setdefault(str(seed), {})
        config = GenerationConfig(
            orders=ORDERS,
            customers=CUSTOMERS,
            products=40,
            start=START,
            end=END,
            seed=seed,
        )
        for kind, control in controls.items():
            if kind not in snapshots:
                path, _ = publish(config, control, include_seed_metadata=False)
                snapshots[kind] = path.name
                save(STATE, data)
                print(f"prepared seed={seed} case={kind}", flush=True)
        for kind in ("missing", "duplicate"):
            if kind not in snapshots:
                snapshot, _ = corrupt.make_variant(
                    snapshots["control"], kind, seed=seed
                )
                snapshots[kind] = snapshot
                save(STATE, data)
                print(f"prepared seed={seed} case={kind}", flush=True)


def score_incidents(incidents, onset, end, direction):
    matches = []
    for incident in incidents:
        for evidence in incident["evidence"]:
            day = date.fromisoformat(evidence["date"])
            if onset <= day < end and evidence["direction"] == direction:
                matches.append((day, incident["incident_id"]))
    matches.sort()
    matched = matches[0] if matches else None
    return {
        "tp": int(matched is not None),
        "fp": len(incidents) - int(matched is not None),
        "fn": int(matched is None),
        "delay_days": (matched[0] - onset).days if matched else None,
    }


def assess(snapshot, metric, dimension=None, segment=None, end=END):
    with Warehouse(snapshot) as warehouse:
        return analyze(
            warehouse,
            metric,
            START,
            end,
            "week",
            "retrospective",
            dimension,
            segment,
            28,
        )


def intervention_value(snapshot, metric, dimension, segment):
    with Warehouse(snapshot) as warehouse:
        result = grouped(
            warehouse,
            metric,
            ONSET,
            INTERVENTION_END,
            dimension=dimension,
            filter_dimension=dimension,
            filter_value=segment,
            limit=1,
        )
        return result["rows"][0]["value"] if result["rows"] else None


def evaluate():
    definitions = registry()
    actual = {item["id"]: item["version"] for item in definitions}
    if actual != EXPECTED:
        raise ValueError("detector versions do not match the frozen protocol")
    if {
        item["id"]: (item["minimum_history"], item["threshold"], item["persistence"])
        for item in definitions
    } != THRESHOLDS:
        raise ValueError("detector thresholds do not match the frozen protocol")
    data = state()
    if any(
        set(data["snapshots"].get(str(seed), {}))
        != {"control", "regional", "payment", "missing", "duplicate"}
        for seed in SEEDS
    ):
        raise ValueError("all snapshots must be prepared before evaluation")
    cases = [
        ("regional", "gross_sales", "region", "North", "decrease"),
        ("payment", "payment_success_rate", "payment_method", "card", "decrease"),
    ]
    rows = []
    for seed in SEEDS:
        snapshots = data["snapshots"][str(seed)]
        for kind, metric, dimension, segment, direction in cases:
            for label, snapshot in (
                (kind, snapshots[kind]),
                ("control_" + kind, snapshots["control"]),
            ):
                result = assess(snapshot, metric, dimension, segment)
                eligible = result["status"] not in {
                    "quality_blocked",
                    "unavailable",
                    "insufficient_evidence",
                }
                score = (
                    score_incidents(
                        result["incidents"], ONSET, INTERVENTION_END, direction
                    )
                    if eligible and label == kind
                    else {
                        "tp": 0,
                        "fp": len(result["incidents"]) if eligible else 0,
                        "fn": 0,
                        "delay_days": None,
                    }
                )
                complete = [
                    item
                    for item in result["observations"]
                    if item["status"] == "complete"
                ]
                negative = {
                    item["date"]
                    for item in complete[8:]
                    if label.startswith("control_")
                    or not ONSET <= item["date"] < INTERVENTION_END
                }
                flagged = {
                    date.fromisoformat(alert["date"]) for alert in result["alerts"]
                } & negative
                rows.append(
                    {
                        "seed": seed,
                        "case": label,
                        "status": result["status"],
                        "quality": result["quality"]["status"],
                        "eligible": eligible,
                        "incidents": len(result["incidents"]),
                        "intervention_value": intervention_value(
                            snapshot, metric, dimension, segment
                        ),
                        **score,
                        "false_alarm_periods": len(flagged) if eligible else 0,
                        "negative_periods": len(negative) if eligible else 0,
                    }
                )
        short = assess(
            snapshots["control"],
            "gross_sales",
            "region",
            "North",
            START + timedelta(days=49),
        )
        rows.append(
            {
                "seed": seed,
                "case": "insufficient",
                "status": short["status"],
                "quality": short["quality"]["status"],
            }
        )
        for kind in ("missing", "duplicate"):
            result = assess(snapshots[kind], "gross_sales")
            rows.append(
                {
                    "seed": seed,
                    "case": kind,
                    "status": result["status"],
                    "quality": result["quality"]["status"],
                }
            )
        save(
            RESULTS,
            {
                "protocol_sha256": data["protocol_sha256"],
                "rows": rows,
                "complete": False,
            },
        )
        print(f"evaluated seed={seed}", flush=True)
    tp = sum(row.get("tp", 0) for row in rows)
    fp = sum(row.get("fp", 0) for row in rows)
    fn = sum(row.get("fn", 0) for row in rows)
    precision = tp / (tp + fp) if tp + fp else None
    recall = tp / (tp + fn) if tp + fn else None
    negative = sum(row.get("negative_periods", 0) for row in rows)
    false_periods = sum(row.get("false_alarm_periods", 0) for row in rows)
    summary = {
        "tp": tp,
        "fp": fp,
        "fn": fn,
        "precision": precision,
        "recall": recall,
        "f1": 2 * precision * recall / (precision + recall)
        if precision is not None and recall is not None and precision + recall
        else None,
        "false_alarm_periods": false_periods,
        "negative_periods": negative,
        "false_alarm_rate": false_periods / negative if negative else None,
        "delays_days": [
            row["delay_days"] for row in rows if row.get("delay_days") is not None
        ],
        "quality_blocked": sum(row["status"] == "quality_blocked" for row in rows),
        "insufficient_evidence": sum(
            row["status"] == "insufficient_evidence" for row in rows
        ),
    }
    save(
        RESULTS,
        {
            "protocol_sha256": data["protocol_sha256"],
            "rows": rows,
            "summary": summary,
            "complete": True,
        },
    )
    print(json.dumps(summary, indent=2), flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=("prepare", "evaluate"))
    args = parser.parse_args()
    {"prepare": prepare, "evaluate": evaluate}[args.action]()
