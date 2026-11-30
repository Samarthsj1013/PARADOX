"""Bounded read access to approved snapshot tables; no arbitrary SQL."""

import duckdb

from app.datasets.registry import LocalSnapshotRegistry


def count_rows(registry: LocalSnapshotRegistry, snapshot: str, table: str) -> int:
    directory, manifest = registry.open(snapshot)
    if table not in manifest["tables"]:
        raise ValueError("table is not part of the approved snapshot")
    path = directory / f"{table}.parquet"
    with duckdb.connect() as connection:
        return connection.execute("SELECT COUNT(*) FROM read_parquet(?)", [str(path)]).fetchone()[0]
