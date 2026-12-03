"""Cutoff-scoped quality input for sources with per-row availability timestamps.

The caller owns the warehouse connection and must not run concurrent queries on it.
This is an event-time simulation helper, not evidence that a snapshot was approved
or accessible at the simulated time.
"""

from contextlib import contextmanager
from datetime import datetime
from zoneinfo import ZoneInfo

from app.warehouse.core import SYNTHETIC_TABLES


class HistoricalUnavailable(ValueError):
    """The source cannot support a historical availability decision."""


@contextmanager
def historical_quality_scope(warehouse, cutoff: datetime):
    if cutoff.utcoffset() is None:
        raise ValueError("cutoff requires a timezone")
    if warehouse.dataset_type != "synthetic" or set(warehouse.columns) != SYNTHETIC_TABLES:
        raise HistoricalUnavailable("historical source availability is unsupported")
    if any("available_at" not in columns for columns in warehouse.columns.values()):
        raise HistoricalUnavailable("source is missing per-row availability")
    connection = warehouse.connection
    for relation in sorted(SYNTHETIC_TABLES):
        if connection.execute(
            f"SELECT count(*) FROM stg_{relation} WHERE available_at IS NULL"
        ).fetchone()[0]:
            raise HistoricalUnavailable("source has rows with unknown availability")
    renamed = []
    views = []
    manifest = warehouse.manifest
    cutoff_created = False
    try:
        connection.execute("CREATE TEMP TABLE _anomaly_cutoff (value TIMESTAMPTZ)")
        cutoff_created = True
        connection.execute("INSERT INTO _anomaly_cutoff VALUES (?)", [cutoff])
        for relation in sorted(SYNTHETIC_TABLES):
            connection.execute(f"ALTER VIEW stg_{relation} RENAME TO _anomaly_source_{relation}")
            renamed.append(relation)
            connection.execute(
                f"CREATE TEMP VIEW stg_{relation} AS SELECT * FROM _anomaly_source_{relation} "
                "WHERE available_at <= (SELECT value FROM _anomaly_cutoff)"
            )
            views.append(relation)
        # Coverage and statistical checks must not use future reporting windows.
        warehouse.manifest = dict(manifest)
        old_end = manifest.get("date_end_exclusive")
        historical_end = cutoff.astimezone(ZoneInfo("Asia/Kolkata")).date().isoformat()
        warehouse.manifest["date_end_exclusive"] = (
            min(old_end, historical_end) if old_end else historical_end
        )
        yield warehouse
    finally:
        warehouse.manifest = manifest
        for relation in reversed(views):
            connection.execute(f"DROP VIEW stg_{relation}")
        for relation in reversed(renamed):
            connection.execute(f"ALTER VIEW _anomaly_source_{relation} RENAME TO stg_{relation}")
        if cutoff_created:
            connection.execute("DROP TABLE _anomaly_cutoff")
