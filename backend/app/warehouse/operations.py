"""Safe grouped and time-series operations using server-owned SQL fragments."""

from __future__ import annotations

import calendar
import hashlib
import time
import uuid
from datetime import UTC, date, datetime, timedelta
from zoneinfo import ZoneInfo

from app.warehouse.metrics import METRICS
from app.warehouse.query import evaluate

DIMENSIONS = {
    "region": "o.region",
    "channel": "o.channel",
    "segment": "c.segment",
    "category": "p.category",
    "product": "p.product_id",
}
SORTS = {
    "value_desc": "2 DESC, 1 ASC",
    "value_asc": "2 ASC, 1 ASC",
    "dimension_asc": "1 ASC",
    "dimension_desc": "1 DESC",
}
RATE_SORTS = {
    "value_desc": "CAST(numerator AS DOUBLE) / NULLIF(denominator, 0) DESC, 1 ASC",
    "value_asc": "CAST(numerator AS DOUBLE) / NULLIF(denominator, 0) ASC, 1 ASC",
    "dimension_asc": "1 ASC",
    "dimension_desc": "1 DESC",
}


def _coverage(warehouse, start, end, cutoff):
    manifest = warehouse.manifest
    lower = manifest.get("date_start") or manifest.get("date_min")
    upper = manifest.get("date_end_exclusive")
    if not upper and manifest.get("date_max"):
        upper = (date.fromisoformat(manifest["date_max"][:10]) + timedelta(days=1)).isoformat()
    lower = date.fromisoformat(lower[:10]) if lower else None
    upper = date.fromisoformat(upper[:10]) if upper else None
    as_of_date = cutoff.astimezone(ZoneInfo("Asia/Kolkata")).date()
    if (lower and end <= lower) or (upper and start >= upper) or as_of_date < start:
        return "insufficient_observations", ["The window has no source coverage at the cutoff."]
    if (lower and start < lower) or (upper and end > upper) or as_of_date < end:
        return "partial", ["The window extends beyond source coverage or the as-of cutoff."]
    return "complete", []


def grouped(
    warehouse,
    metric_id,
    start,
    end,
    dimension,
    limit=50,
    filter_dimension=None,
    filter_value=None,
    as_of=None,
    sort="value_desc",
):
    if sort not in SORTS:
        raise ValueError("unsupported sort")
    if warehouse.currency == "GBP":
        return _grouped_uci(
            warehouse,
            metric_id,
            start,
            end,
            dimension,
            limit,
            filter_dimension,
            filter_value,
            as_of,
            sort,
        )
    if metric_id in {"payment_success_rate", "conversion_rate", "stockout_rate"}:
        return _grouped_rate(
            warehouse,
            metric_id,
            start,
            end,
            dimension,
            limit,
            filter_dimension,
            filter_value,
            as_of,
            sort,
        )
    if dimension not in DIMENSIONS or metric_id not in {"gross_sales", "order_volume"}:
        raise ValueError("unsupported metric or dimension")
    if end <= start or (end - start).days > 3660 or not 1 <= limit <= 100:
        raise ValueError("invalid query bounds")
    if (filter_dimension is None) != (filter_value is None):
        raise ValueError("filter dimension and value must be supplied together")
    if filter_dimension is not None and (
        filter_dimension not in DIMENSIONS or len(filter_value) > 128
    ):
        raise ValueError("invalid filter")
    started = time.perf_counter()
    as_of = as_of or datetime.now(UTC)
    if as_of.tzinfo is None:
        raise ValueError("as_of must include a timezone")
    # One row per line; order counts are distinct. No payment, return, or inventory joins.
    dimension_sql = DIMENSIONS[dimension]
    value = (
        "sum(i.quantity*i.unit_price-i.discount)"
        if metric_id == "gross_sales"
        else "count(DISTINCT o.order_id)"
    )
    condition = f" AND {DIMENSIONS[filter_dimension]} = ?" if filter_dimension else ""
    sql = f"""SELECT {dimension_sql} AS dimension_value, {value} AS value,
        count(DISTINCT o.order_id) AS order_count
        FROM fact_orders o JOIN fact_order_items i USING(order_id)
        JOIN dim_customer c USING(customer_id) JOIN dim_product p USING(product_id)
        WHERE o.status <> 'cancelled' AND o.ordered_at >= ? AND o.ordered_at < ?
        AND o.available_at <= ? AND i.available_at <= ?
        AND c.available_at <= ? AND p.available_at <= ? {condition}
        GROUP BY {dimension_sql} ORDER BY {SORTS[sort]} LIMIT ?"""
    params = [start.isoformat(), end.isoformat(), as_of, as_of, as_of, as_of]
    if filter_dimension:
        params.append(filter_value)
    params.append(limit + 1)
    rows = warehouse.connection.execute(sql, params).fetchall()
    status, warnings = _coverage(warehouse, start, end, as_of)
    if len(rows) > limit:
        warnings.append("Result groups were truncated at the requested limit.")
        rows = rows[:limit]
    if dimension in {"product", "category"} and metric_id == "order_volume":
        warnings.append("An order can occur in multiple product groups; counts are not additive.")
    if warehouse.manifest.get("validation", {}).get("status") == "failed":
        warnings.append("Snapshot was approved with observed validation findings.")
        if status in {"complete", "partial"}:
            status = "data_quality_limited"
    return {
        "dataset_id": warehouse.snapshot,
        "metric_id": metric_id,
        "metric_version": METRICS[metric_id].version,
        "status": status,
        "currency": warehouse.currency if metric_id == "gross_sales" else None,
        "grouping": dimension,
        "sort": sort,
        "filters": {filter_dimension: filter_value} if filter_dimension else {},
        "window": {
            "start": start.isoformat(),
            "end_exclusive": end.isoformat(),
            "as_of": as_of.isoformat(),
        },
        "warnings": warnings,
        "rows": [
            {"dimension": str(key), "value": float(amount), "order_count": count}
            for key, amount, count in rows
        ],
        "provenance": {
            "query_id": str(uuid.uuid4()),
            "template_sha256": hashlib.sha256(sql.encode()).hexdigest(),
            "executed_at": datetime.now(UTC).isoformat(),
            "duration_ms": round((time.perf_counter() - started) * 1000, 2),
            "row_count": len(rows),
            "snapshot_checksums": {
                k: v["sha256"]
                for k, v in warehouse.manifest["tables"].items()
                if k in {"orders", "order_items", "customers", "products"}
            },
        },
    }


def _grouped_uci(
    warehouse, metric_id, start, end, dimension, limit, filter_dimension, filter_value, as_of, sort
):
    dimensions = {"country": "country", "product": "stock_code"}
    if (
        metric_id not in {"gross_sales", "net_revenue", "order_volume"}
        or dimension not in dimensions
    ):
        raise ValueError("unsupported metric or dimension")
    if end <= start or (end - start).days > 3660 or not 1 <= limit <= 100:
        raise ValueError("invalid query bounds")
    if (filter_dimension is None) != (filter_value is None):
        raise ValueError("filter dimension and value must be supplied together")
    if filter_dimension and (filter_dimension not in dimensions or len(filter_value) > 128):
        raise ValueError("invalid filter")
    cutoff = as_of or datetime.now(UTC)
    if cutoff.tzinfo is None or cutoff < datetime.fromisoformat(warehouse.manifest["ingested_at"]):
        raise ValueError("source unavailable at cutoff")
    predicate = (
        "unit_price >= 0"
        if metric_id == "net_revenue"
        else "quantity > 0 AND unit_price >= 0 AND invoice NOT LIKE 'C%'"
    )
    value = "count(DISTINCT invoice)" if metric_id == "order_volume" else "sum(quantity*unit_price)"
    condition = f" AND {dimensions[filter_dimension]} = ?" if filter_dimension else ""
    sql = f"""SELECT {dimensions[dimension]}, {value}, count(DISTINCT invoice)
        FROM fact_transactions WHERE invoice_date >= ? AND invoice_date < ? AND {predicate} {condition}
        GROUP BY {dimensions[dimension]} ORDER BY {SORTS[sort]} LIMIT ?"""
    params = [start.isoformat(), end.isoformat()]
    if filter_dimension:
        params.append(filter_value)
    params.append(limit + 1)
    started = time.perf_counter()
    rows = warehouse.connection.execute(sql, params).fetchall()
    status, warnings = _coverage(warehouse, start, end, cutoff)
    if len(rows) > limit:
        warnings.append("Result groups were truncated at the requested limit.")
        rows = rows[:limit]
    warnings.append(
        "UCI invoice timestamps lack a documented timezone; invoice and synthetic order semantics differ."
    )
    warnings.append(
        "Negative-price adjustments and rows missing fields required by the metric are excluded."
    )
    return {
        "dataset_id": warehouse.snapshot,
        "metric_id": metric_id,
        "metric_version": METRICS[metric_id].version,
        "status": status,
        "currency": "GBP" if metric_id != "order_volume" else None,
        "grouping": dimension,
        "sort": sort,
        "filters": {filter_dimension: filter_value} if filter_dimension else {},
        "window": {
            "start": start.isoformat(),
            "end_exclusive": end.isoformat(),
            "as_of": cutoff.isoformat(),
        },
        "warnings": warnings,
        "rows": [
            {
                "dimension": str(key) if key is not None else "unknown",
                "value": float(amount),
                "order_count": count,
            }
            for key, amount, count in rows
        ],
        "provenance": {
            "query_id": str(uuid.uuid4()),
            "template_sha256": hashlib.sha256(sql.encode()).hexdigest(),
            "executed_at": datetime.now(UTC).isoformat(),
            "duration_ms": round((time.perf_counter() - started) * 1000, 2),
            "row_count": len(rows),
            "snapshot_checksums": {
                "transactions": warehouse.manifest["tables"]["transactions"]["sha256"]
            },
        },
    }


def _grouped_rate(
    warehouse, metric_id, start, end, dimension, limit, filter_dimension, filter_value, as_of, sort
):
    if end <= start or (end - start).days > 3660 or not 1 <= limit <= 100:
        raise ValueError("invalid query bounds")
    if (filter_dimension is None) != (filter_value is None):
        raise ValueError("filter dimension and value must be supplied together")
    cutoff = as_of or datetime.now(UTC)
    if cutoff.tzinfo is None:
        raise ValueError("as_of must include a timezone")
    specs = {
        "stockout_rate": (
            {"region": "x.region", "category": "p.category", "product": "p.product_id"},
            "fact_inventory x JOIN dim_product p ON x.product_id=p.product_id AND p.available_at <= ?",
            "x.day >= ?::DATE AND x.day < ?::DATE AND x.available_at <= ?",
            "x.available_units = 0",
            [cutoff, start.isoformat(), end.isoformat(), cutoff],
            ["inventory", "products"],
        ),
        "payment_success_rate": (
            {
                "region": "o.region",
                "channel": "o.channel",
                "segment": "c.segment",
                "payment_method": "x.gateway",
            },
            "fact_payments x JOIN fact_orders o ON x.order_id=o.order_id AND o.available_at <= ? JOIN dim_customer c ON o.customer_id=c.customer_id AND c.available_at <= ?",
            "x.attempted_at >= ? AND x.attempted_at < ? AND x.available_at <= ?",
            "x.status = 'success'",
            [cutoff, cutoff, start.isoformat(), end.isoformat(), cutoff],
            ["payments", "orders", "customers"],
        ),
        "conversion_rate": (
            {"region": "x.region", "channel": "x.channel", "segment": "c.segment"},
            "fact_website_activity x LEFT JOIN fact_orders o ON x.converted_order_id=o.order_id AND o.available_at <= ? LEFT JOIN dim_customer c ON x.customer_id=c.customer_id AND c.available_at <= ?",
            "x.started_at >= ? AND x.started_at < ? AND x.available_at <= ?",
            "o.order_id IS NOT NULL",
            [cutoff, cutoff, start.isoformat(), end.isoformat(), cutoff],
            ["website_activity", "orders", "customers"],
        ),
    }
    dimensions, relation, predicate, success, params, sources = specs[metric_id]
    if dimension not in dimensions or (filter_dimension and filter_dimension not in dimensions):
        raise ValueError("unsupported dimension")
    if filter_value is not None and len(filter_value) > 128:
        raise ValueError("filter value is too long")
    condition = f" AND {dimensions[filter_dimension]} = ?" if filter_dimension else ""
    if filter_dimension:
        params.append(filter_value)
    params.append(limit + 1)
    sql = f"""SELECT {dimensions[dimension]} AS dimension_value,
        count(*) FILTER (WHERE {success}) numerator, count(*) denominator
        FROM {relation} WHERE {predicate} {condition}
        GROUP BY {dimensions[dimension]} ORDER BY {RATE_SORTS[sort]} LIMIT ?"""
    started = time.perf_counter()
    rows = warehouse.connection.execute(sql, params).fetchall()
    validation = warehouse.manifest.get("validation")
    status, warnings = _coverage(warehouse, start, end, cutoff)
    if len(rows) > limit:
        warnings.append("Result groups were truncated at the requested limit.")
        rows = rows[:limit]
    if isinstance(validation, dict) and validation.get("status") != "passed":
        warnings.append("Snapshot was approved with observed validation findings.")
        if status in {"complete", "partial"}:
            status = "data_quality_limited"
    if metric_id == "stockout_rate":
        completeness = evaluate(warehouse, metric_id, start, end, cutoff)
        for warning in completeness["warnings"]:
            if "inventory observations are missing" in warning:
                warnings.append(warning)
                if status in {"complete", "partial"}:
                    status = "data_quality_limited"
    return {
        "dataset_id": warehouse.snapshot,
        "metric_id": metric_id,
        "metric_version": METRICS[metric_id].version,
        "status": status,
        "currency": None,
        "grouping": dimension,
        "sort": sort,
        "filters": {filter_dimension: filter_value} if filter_dimension else {},
        "window": {
            "start": start.isoformat(),
            "end_exclusive": end.isoformat(),
            "as_of": cutoff.isoformat(),
        },
        "warnings": warnings,
        "rows": [
            {
                "dimension": str(key) if key is not None else "unknown",
                "value": num / den,
                "numerator": num,
                "denominator": den,
                "order_count": None,
            }
            for key, num, den in rows
        ],
        "provenance": {
            "query_id": str(uuid.uuid4()),
            "template_sha256": hashlib.sha256(sql.encode()).hexdigest(),
            "executed_at": datetime.now(UTC).isoformat(),
            "duration_ms": round((time.perf_counter() - started) * 1000, 2),
            "row_count": len(rows),
            "snapshot_checksums": {
                k: v["sha256"] for k, v in warehouse.manifest["tables"].items() if k in sources
            },
        },
    }


def _advance(day, grain):
    if grain == "day":
        return day + timedelta(days=1)
    if grain == "week":
        return day + timedelta(days=7)
    if grain in {"month", "quarter", "year"}:
        months = {"month": 1, "quarter": 3, "year": 12}[grain]
        index = day.year * 12 + day.month - 1 + months
        year, month = divmod(index, 12)
        return date(year, month + 1, min(day.day, calendar.monthrange(year, month + 1)[1]))
    raise ValueError("unsupported time grain")


def series(warehouse, metric, start, end, grain, as_of=None):
    if end <= start or (end - start).days > 3660:
        raise ValueError("invalid date range")
    if grain not in {"day", "week", "month", "quarter", "year"}:
        raise ValueError("unsupported time grain")
    if grain == "week":
        current = start - timedelta(days=start.weekday())
    elif grain == "month":
        current = date(start.year, start.month, 1)
    elif grain == "quarter":
        current = date(start.year, (start.month - 1) // 3 * 3 + 1, 1)
    elif grain == "year":
        current = date(start.year, 1, 1)
    else:
        current = start
    buckets = []
    while current < end:
        next_day = _advance(current, grain)
        lo, hi = max(start, current), min(end, next_day)
        buckets.append((lo, hi, lo != current or hi != next_day))
        if len(buckets) > 100:
            raise ValueError("too many time buckets")
        current = next_day
    cutoff = as_of or datetime.now(UTC)
    results = []
    for lo, hi, partial in buckets:
        result = evaluate(warehouse, metric, lo, hi, cutoff)
        if partial:
            result["warnings"].append("This is a partial calendar period.")
            if result["status"] == "complete":
                result["status"] = "partial"
        results.append(result)
    return results


def _shift_months(day, months):
    index = day.year * 12 + day.month - 1 + months
    year, month = divmod(index, 12)
    return date(year, month + 1, min(day.day, calendar.monthrange(year, month + 1)[1]))


def compare(warehouse, metric, start, end, as_of=None, mode="previous"):
    if end <= start or (end - start).days > 3660:
        raise ValueError("invalid date range")
    if mode == "previous":
        previous_start, previous_end = start - (end - start), start
    elif mode in {"month_over_month", "year_over_year"}:
        months = -1 if mode == "month_over_month" else -12
        previous_start, previous_end = _shift_months(start, months), _shift_months(end, months)
    else:
        raise ValueError("unsupported comparison mode")
    cutoff = as_of or datetime.now(UTC)
    current = evaluate(warehouse, metric, start, end, cutoff)
    previous = evaluate(warehouse, metric, previous_start, previous_end, cutoff)
    a, b = current["value"], previous["value"]
    return {
        "current": current,
        "previous": previous,
        "absolute_change": a - b if a is not None and b is not None else None,
        "percentage_change": (a - b) / abs(b) * 100
        if a is not None and b not in (None, 0)
        else None,
        "reason": "Missing or zero comparison value" if a is None or b in (None, 0) else None,
    }
