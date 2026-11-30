"""Offline-only corruption variants; evaluator truth never enters runtime manifests."""

import argparse
import json
import os
import shutil
import sys
import uuid
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))
from app.datasets.registry import LocalSnapshotRegistry
from app.datasets.storage import digest
from app.datasets.validation import KEYS, validate

OUTPUT = ROOT / "data" / "processed"
TRUTH = ROOT / "experiments" / "evaluator" / "ground_truth"


def make_variant(base_id: str, kind: str, seed: int = 42) -> tuple[str, dict]:
    if kind not in {"missing", "duplicate", "null", "short_history"}:
        raise ValueError("unsupported offline variant")
    if str(uuid.UUID(base_id)) != base_id:
        raise ValueError("snapshot id must be an opaque UUID")
    base, source = LocalSnapshotRegistry(OUTPUT).open(base_id)
    tables = {name: pd.read_parquet(base / f"{name}.parquet") for name in KEYS}
    original = tables["orders"]
    sample = original.sample(n=max(1, int(len(original) * 0.1)), random_state=seed)
    if kind == "missing":
        tables["orders"] = original.drop(sample.index).reset_index(drop=True)
    elif kind == "duplicate":
        tables["orders"] = pd.concat([original, sample], ignore_index=True)
    elif kind == "short_history":
        start = pd.Timestamp(source["date_end_exclusive"], tz="Asia/Kolkata") - pd.Timedelta(days=7)
        cutoff = start.tz_convert("UTC")
        orders = original[original.ordered_at >= cutoff].copy()
        if len(orders) > 20:
            raise ValueError("short-history case is not sufficiently sparse for this baseline")
        tables["orders"] = orders
        order_ids = set(orders.order_id)
        for name in ("order_items", "payments", "logistics", "returns"):
            tables[name] = tables[name][tables[name].order_id.isin(order_ids)].copy()
        sessions = tables["website_activity"]
        tables["website_activity"] = sessions[
            (sessions.converted_order_id.isin(order_ids))
            | (sessions.converted_order_id.isna() & (sessions.started_at >= cutoff))
        ].copy()
        for name in ("inventory", "marketing"):
            tables[name] = tables[name][
                pd.to_datetime(tables[name].day).dt.date >= start.date()
            ].copy()
        source["date_start"] = start.date().isoformat()
    report = validate(tables)
    if report["status"] != ("passed" if kind in {"null", "short_history"} else "failed"):
        raise ValueError("unexpected validation outcome")
    if kind == "missing":
        prefixes = (
            "order_items.order_id:",
            "payments.order_id:",
            "logistics.order_id:",
            "returns.order_id:",
            "session references unknown converted order",
            "shipment for non-completed order",
            "inventory conservation:",
        )
        if not any(x.startswith("order_items.order_id:") for x in report["issues"]) or not all(
            x.startswith(prefixes) for x in report["issues"]
        ):
            raise ValueError("unexpected corruption beyond missing orders")
    if kind == "duplicate" and report["issues"] != [f"orders: {len(sample)} duplicate keys"]:
        raise ValueError("unexpected corruption beyond duplicated orders")
    sid = str(uuid.uuid4())
    stage, target = OUTPUT / (".staging-" + sid), OUTPUT / sid
    if not OUTPUT.resolve().is_relative_to(ROOT.resolve()) or not TRUTH.resolve().is_relative_to(
        ROOT.resolve()
    ):
        raise ValueError("output outside workspace")
    stage.mkdir(exist_ok=False)
    try:
        entries = {}
        for name, frame in tables.items():
            frame["snapshot_id"] = sid
            path = stage / f"{name}.parquet"
            frame.to_parquet(path, index=False, compression="zstd")
            entries[name] = {
                "rows": len(frame),
                "columns": len(frame.columns),
                "bytes": path.stat().st_size,
                "sha256": digest(path),
            }
        # Observable validation findings may be visible, but no intervention metadata is published.
        manifest = {
            "dataset_id": sid,
            "dataset_version": "0.1.0",
            "dataset_type": "synthetic",
            "schema_version": source.get("schema_version", "1"),
            "date_start": source["date_start"],
            "date_end_exclusive": source["date_end_exclusive"],
            "tables": entries,
            "validation": report,
        }
        (stage / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
        TRUTH.mkdir(parents=True, exist_ok=True)
        truth = {
            "dataset_id": sid,
            "base_dataset_id": base_id,
            "scenario": kind,
            "seed": seed,
            "affected_rows": 0
            if kind == "null"
            else (
                len(original) - len(tables["orders"]) if kind == "short_history" else len(sample)
            ),
            "expected_issue": {
                "missing": "orphaned facts",
                "duplicate": "duplicate order keys",
                "null": "no injected disruption",
                "short_history": "at most seven days of history and 20 orders",
            }[kind],
        }
        truth_path = TRUTH / f"{sid}.json"
        with truth_path.open("x", encoding="utf-8") as handle:
            json.dump(truth, handle, indent=2)
        try:
            os.rename(stage, target)
            LocalSnapshotRegistry(OUTPUT).validate_and_approve(
                sid, expected_issues=frozenset(report["issues"]) if report["issues"] else None
            )
        except BaseException:
            truth_path.unlink(missing_ok=True)
            raise
        return sid, report
    except BaseException:
        if stage.exists() and stage.parent.resolve() == OUTPUT.resolve():
            shutil.rmtree(stage)
        raise


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--base", required=True)
    parser.add_argument(
        "--kind", choices=["missing", "duplicate", "null", "short_history"], required=True
    )
    args = parser.parse_args()
    snapshot, validation = make_variant(args.base, args.kind)
    print(json.dumps({"snapshot": snapshot, "validation": validation}))
