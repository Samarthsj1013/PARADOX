"""Read-only snapshot inspection, with checksums verified before validation."""

import argparse
import json
import uuid

import duckdb
import pandas as pd

from app.datasets.registry import LocalSnapshotRegistry
from app.datasets.storage import OUTPUT
from app.datasets.validation import KEYS, validate


def inspect(snapshot: str, include_profile: bool = False) -> dict:
    if str(uuid.UUID(snapshot)) != snapshot:
        raise ValueError("snapshot must be an opaque UUID")
    directory, manifest = LocalSnapshotRegistry(OUTPUT).open(snapshot)
    if manifest["dataset_type"] != "synthetic" or set(manifest["tables"]) != set(KEYS):
        raise ValueError("expected ten-table synthetic snapshot")
    tables = {name: pd.read_parquet(directory / f"{name}.parquet") for name in KEYS}
    report = {"validation": validate(tables), "checksums": "passed"}
    if include_profile:
        report["tables"] = {}
        for name, frame in tables.items():
            report["tables"][name] = {
                "rows": len(frame),
                "columns": len(frame.columns),
                "nulls": {c: int(v) for c, v in frame.isna().sum().items() if v},
                "duplicate_primary_keys": int(frame.duplicated(KEYS[name]).sum()),
                "unique_primary_keys": len(frame.drop_duplicates(KEYS[name])),
                "bytes": manifest["tables"][name]["bytes"],
            }
            numerics = {}
            for column in frame.select_dtypes(include="number").columns:
                values = frame[column].dropna()
                if not values.empty:
                    numerics[column] = {
                        "min": float(values.min()),
                        "median": float(values.median()),
                        "max": float(values.max()),
                    }
            for column in {
                "list_price",
                "unit_price",
                "unit_cost",
                "discount",
                "spend",
                "amount",
                "refund_amount",
            } & set(frame.columns):
                values = frame[column].dropna().astype(float)
                if not values.empty:
                    numerics[column] = {
                        "min": float(values.min()),
                        "median": float(values.median()),
                        "max": float(values.max()),
                    }
            categories = {}
            for column in (
                "region",
                "channel",
                "acquisition_channel",
                "segment",
                "category",
                "status",
                "gateway",
            ):
                if column in frame:
                    categories[column] = {
                        str(k): int(v) for k, v in frame[column].value_counts(dropna=False).items()
                    }
            times = {}
            for column in frame.select_dtypes(include=["datetime", "datetimetz"]).columns:
                values = frame[column].dropna()
                if not values.empty:
                    times[column] = {"min": str(values.min()), "max": str(values.max())}
            report["tables"][name].update(
                {
                    "numeric_distributions": numerics,
                    "categories": categories,
                    "date_coverage": times,
                }
            )
        with duckdb.connect() as connection:
            report["duckdb_order_count"] = connection.execute(
                "SELECT count(*) FROM read_parquet(?)", [str(directory / "orders.parquet")]
            ).fetchone()[0]
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("snapshot")
    parser.add_argument("--profile", action="store_true")
    args = parser.parse_args()
    print(json.dumps(inspect(args.snapshot, args.profile)))
