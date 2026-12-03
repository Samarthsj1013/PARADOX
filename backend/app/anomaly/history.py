"""Historical event-time metric buckets; these are not historical quality assessments."""

from datetime import datetime, time, timedelta
from zoneinfo import ZoneInfo

from app.warehouse.operations import _advance
from app.warehouse.query import evaluate


def event_time_series(warehouse, metric, start, end, grain):
    """Evaluate each complete bucket at its end, subject to source availability metadata.

    This does not establish when a snapshot was published or approved, and must not be
    exposed as chronological detection without a quality assessment at the same cutoff.
    """
    if end <= start or (end - start).days > 3660 or grain not in {"day", "week", "month"}:
        raise ValueError("invalid time window")
    if grain == "week":
        current = start - timedelta(days=start.weekday())
    elif grain == "month":
        current = start.replace(day=1)
    else:
        current = start
    results = []
    while current < end:
        following = _advance(current, grain)
        lo, hi = max(start, current), min(end, following)
        if len(results) == 100:
            raise ValueError("too many time buckets")
        cutoff = datetime.combine(hi, time.min, tzinfo=ZoneInfo("Asia/Kolkata"))
        # A snapshot-wide validation outcome may reflect defects first observed
        # after this cutoff. Historical quality is assessed separately.
        original_manifest = warehouse.manifest
        try:
            warehouse.manifest = {**original_manifest, "validation": {"status": "passed"}}
            row = evaluate(warehouse, metric, lo, hi, cutoff)
        finally:
            warehouse.manifest = original_manifest
        if lo != current or hi != following:
            row["warnings"].append("This is a partial calendar period.")
            if row["status"] == "complete":
                row["status"] = "partial"
        results.append(row)
        current = following
    return results
