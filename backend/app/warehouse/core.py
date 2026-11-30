"""Read-only analytical access to approved snapshot Parquet."""

from __future__ import annotations

import time
from pathlib import Path
from threading import Timer

import duckdb
import pyarrow.dataset as ds

from app.datasets.registry import LocalSnapshotRegistry
from app.datasets.storage import OUTPUT

SYNTHETIC_TABLES = frozenset(
    {
        "customers",
        "products",
        "orders",
        "order_items",
        "payments",
        "inventory",
        "marketing",
        "website_activity",
        "logistics",
        "returns",
    }
)


def list_approved(root: Path = OUTPUT, *, limit: int = 50, offset: int = 0) -> list[dict]:
    """Discover only currently valid registry approvals, without exposing paths or manifests."""
    if not 1 <= limit <= 100 or not 0 <= offset <= 10_000:
        raise ValueError("invalid discovery bounds")
    registry = LocalSnapshotRegistry(root)
    results = []
    for entry in sorted((root / ".registry").glob("*.json")):
        try:
            _, manifest = registry.open(entry.stem)
        except (ValueError, OSError):
            continue
        results.append(
            {
                "dataset_id": entry.stem,
                "dataset_type": manifest["dataset_type"],
                "dataset_version": manifest["dataset_version"],
            }
        )
        if len(results) == offset + limit:
            break
    return results[offset : offset + limit]


class Warehouse:
    """A request-scoped, in-memory DuckDB over registry-vetted Arrow datasets.

    Arrow objects are constructed only from known table names inside a verified snapshot.
    DuckDB filesystem/network access and extension installation are disabled.
    """

    def __init__(self, snapshot: str, root: Path = OUTPUT, *, timeout_seconds: float = 30):
        started = time.perf_counter()
        if not 0 < timeout_seconds <= 30:
            raise ValueError("invalid warehouse timeout")
        self.registry = LocalSnapshotRegistry(root)
        directory, self.manifest = self.registry.open(snapshot)
        self.snapshot = snapshot
        self.dataset_type = self.manifest["dataset_type"]
        names = set(self.manifest["tables"])
        if self.dataset_type == "synthetic" and names == SYNTHETIC_TABLES:
            self.currency = "INR"
        elif self.dataset_type == "real_uci_online_retail_ii" and names == {"transactions"}:
            self.currency = "GBP"
        else:
            raise ValueError("unsupported snapshot schema")
        self.connection = duckdb.connect(
            config={"enable_external_access": "false", "threads": "2", "memory_limit": "512MB"}
        )
        self._deadline = Timer(timeout_seconds, self.connection.interrupt)
        self._deadline.daemon = True
        self._deadline.start()
        self.columns = {}
        try:
            self.connection.execute("SET TimeZone='Asia/Kolkata'")
            for name in sorted(names):
                dataset = ds.dataset(directory / f"{name}.parquet", format="parquet")
                self.columns[name] = set(dataset.schema.names)
                self.connection.register("stg_" + name, dataset)
            self._views()
        except BaseException:
            self._deadline.cancel()
            self.connection.close()
            raise
        self.initialization_ms = round((time.perf_counter() - started) * 1000, 2)

    def _views(self):
        c = self.connection
        if self.dataset_type == "synthetic":
            for source in (
                "orders",
                "order_items",
                "payments",
                "inventory",
                "marketing",
                "website_activity",
                "logistics",
                "returns",
            ):
                c.execute(f"CREATE TEMP VIEW fact_{source} AS SELECT * FROM stg_{source}")
            c.execute("CREATE TEMP VIEW dim_customer AS SELECT * FROM stg_customers")
            c.execute("CREATE TEMP VIEW dim_product AS SELECT * FROM stg_products")
            c.execute("CREATE TEMP VIEW dim_category AS SELECT DISTINCT category FROM stg_products")
            c.execute("CREATE TEMP VIEW dim_region AS SELECT DISTINCT region FROM stg_customers")
            c.execute("CREATE TEMP VIEW dim_segment AS SELECT DISTINCT segment FROM stg_customers")
            c.execute("CREATE TEMP VIEW dim_channel AS SELECT DISTINCT channel FROM stg_marketing")
            c.execute(
                "CREATE TEMP VIEW dim_payment_method AS SELECT DISTINCT gateway FROM stg_payments"
            )
        else:
            c.execute("CREATE TEMP VIEW fact_transactions AS SELECT * FROM stg_transactions")
            c.execute(
                "CREATE TEMP VIEW dim_product AS SELECT DISTINCT stock_code FROM stg_transactions WHERE stock_code IS NOT NULL"
            )
            c.execute(
                "CREATE TEMP VIEW dim_customer AS SELECT DISTINCT customer_id FROM stg_transactions WHERE customer_id IS NOT NULL"
            )
        # ISO weeks begin Monday. The end-inclusive extra calendar date also covers source maxima.
        c.execute("""CREATE TEMP VIEW dim_date AS
            SELECT day::DATE AS day, date_trunc('week',day)::DATE AS week,
                   date_trunc('month',day)::DATE AS month, date_trunc('quarter',day)::DATE AS quarter,
                   year(day)::INTEGER AS year, isodow(day)::INTEGER AS day_of_week
            FROM generate_series(DATE '1900-01-01', DATE '2100-12-31', INTERVAL 1 DAY) AS t(day)""")

    def close(self):
        self._deadline.cancel()
        self.connection.close()

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.close()
