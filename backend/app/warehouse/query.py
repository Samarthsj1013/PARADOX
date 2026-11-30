"""Bounded metric evaluation using server-owned SQL and bound values."""

from __future__ import annotations

import hashlib
import math
import time
import uuid
from datetime import UTC, date, datetime, timedelta
from zoneinfo import ZoneInfo

from app.warehouse.metrics import FIELDS, METRICS

# Each metric scans facts at their own grain; payment retries and returns never multiply sales.
SQL = {
    "gross_sales": """SELECT sum(i.quantity*i.unit_price-i.discount), count(DISTINCT o.order_id)
        FROM fact_orders o JOIN fact_order_items i USING(order_id)
        WHERE o.status <> 'cancelled' AND o.ordered_at >= $start AND o.ordered_at < $end
        AND o.available_at <= $asof AND i.available_at <= $asof""",
    "order_volume": """SELECT count(DISTINCT order_id) FILTER (WHERE status <> 'cancelled'),
        count(DISTINCT order_id), count(DISTINCT order_id) FILTER (WHERE status = 'completed'),
        count(DISTINCT order_id) FILTER (WHERE status = 'cancelled') FROM fact_orders
        WHERE ordered_at >= $start AND ordered_at < $end AND available_at <= $asof""",
    "payment_success_rate": """SELECT count(*) FILTER (WHERE status='success'), count(*),
        count(DISTINCT order_id) FILTER (WHERE status='success'), count(DISTINCT order_id) FROM fact_payments
        WHERE attempted_at >= $start AND attempted_at < $end AND available_at <= $asof""",
    "conversion_rate": """SELECT count(*) FILTER (WHERE o.order_id IS NOT NULL), count(*)
        FROM fact_website_activity w LEFT JOIN fact_orders o ON w.converted_order_id=o.order_id AND o.available_at <= $asof
        WHERE w.started_at >= $start AND w.started_at < $end AND w.available_at <= $asof""",
    "stockout_rate": """SELECT count(*) FILTER (WHERE available_units=0), count(*) FROM fact_inventory
        WHERE day >= $start::DATE AND day < $end::DATE AND available_at <= $asof""",
    "on_time_delivery_rate": """WITH shipments AS (
        SELECT order_id, bool_and(delivered_at <= promised_at) FILTER (WHERE delivered_at <= $asof) AS ontime,
        count(*)=count(delivered_at) FILTER (WHERE delivered_at <= $asof) AS fully_delivered,
        min(shipped_at) AS first_shipped, max(delivered_at) FILTER (WHERE delivered_at <= $asof) AS last_delivered
        FROM fact_logistics WHERE available_at <= $asof AND shipped_at <= $asof GROUP BY order_id)
        SELECT count(*) FILTER (WHERE fully_delivered AND ontime AND last_delivered >= $start AND last_delivered < $end),
        count(*) FILTER (WHERE fully_delivered AND last_delivered >= $start AND last_delivered < $end),
        count(*) FILTER (WHERE NOT fully_delivered AND first_shipped >= $start AND first_shipped < $end)
        FROM shipments""",
    "customer_acquisition_cost": """WITH firsts AS (
        SELECT customer_id,min(ordered_at) first_order FROM fact_orders
        WHERE status <> 'cancelled' AND available_at <= $asof GROUP BY customer_id)
        SELECT (SELECT sum(spend) FROM fact_marketing WHERE day >= $start::DATE AND day < $end::DATE AND available_at <= $asof),
        (SELECT count(*) FROM firsts WHERE first_order >= $start AND first_order < $end)""",
    "return_rate": """WITH lines AS (
        SELECT o.order_id,i.line_no,i.quantity,o.ordered_at FROM fact_orders o
        JOIN fact_order_items i USING(order_id) WHERE o.status <> 'cancelled'
        AND o.ordered_at >= $start AND o.ordered_at < $end AND o.ordered_at + INTERVAL 30 DAY <= $asof
        AND o.available_at <= $asof AND i.available_at <= $asof),
        returned AS (SELECT l.order_id,l.line_no,sum(r.quantity) qty FROM lines l
        JOIN fact_returns r ON l.order_id=r.order_id AND l.line_no=r.line_no
        AND r.returned_at >= l.ordered_at AND r.returned_at < l.ordered_at + INTERVAL 30 DAY
        AND r.available_at <= $asof GROUP BY l.order_id,l.line_no)
        SELECT sum(coalesce(r.qty,0)),sum(l.quantity) FROM lines l LEFT JOIN returned r USING(order_id,line_no)""",
}
FINANCIAL = """WITH sales AS (
    SELECT sum(i.quantity*i.unit_price-i.discount) sales, sum(i.quantity*i.unit_cost) cost,
    count(DISTINCT o.order_id) orders FROM fact_orders o JOIN fact_order_items i USING(order_id)
    WHERE o.status <> 'cancelled' AND o.ordered_at >= $start AND o.ordered_at < $end
      AND o.available_at <= $asof AND i.available_at <= $asof),
    refunds AS (SELECT sum(r.refund_amount) refunded, sum(r.quantity*i.unit_cost) recovered
    FROM fact_returns r JOIN fact_order_items i USING(order_id,line_no)
    JOIN fact_orders o USING(order_id) WHERE o.status <> 'cancelled'
      AND r.returned_at >= $start AND r.returned_at < $end
      AND r.available_at <= $asof AND i.available_at <= $asof AND o.available_at <= $asof)
    SELECT sales, cost, orders, refunded, recovered FROM sales CROSS JOIN refunds"""
RETENTION = """WITH previous AS (SELECT DISTINCT customer_id FROM fact_orders
    WHERE status <> 'cancelled' AND ordered_at >= $previous AND ordered_at < $start AND available_at <= $asof),
    current_period AS (SELECT DISTINCT customer_id FROM fact_orders
    WHERE status <> 'cancelled' AND ordered_at >= $start AND ordered_at < $end AND available_at <= $asof)
    SELECT count(*) FILTER (WHERE c.customer_id IS NOT NULL),count(*)
    FROM previous p LEFT JOIN current_period c USING(customer_id)"""
UCI = {
    "gross_sales": """SELECT sum(quantity*unit_price), count(DISTINCT invoice) FROM fact_transactions
        WHERE quantity > 0 AND unit_price >= 0 AND invoice NOT LIKE 'C%'
        AND invoice_date >= $start AND invoice_date < $end""",
    "net_revenue": """SELECT sum(quantity*unit_price), count(*) FROM fact_transactions
        WHERE unit_price >= 0 AND invoice_date >= $start AND invoice_date < $end""",
    "order_volume": """SELECT count(DISTINCT invoice),count(*) FROM fact_transactions
        WHERE quantity > 0 AND invoice NOT LIKE 'C%' AND invoice_date >= $start AND invoice_date < $end""",
}
UCI_RETENTION = """WITH previous AS (
    SELECT DISTINCT customer_id FROM fact_transactions WHERE customer_id IS NOT NULL AND quantity > 0
    AND invoice NOT LIKE 'C%' AND invoice_date >= $previous AND invoice_date < $start),
    current_period AS (SELECT DISTINCT customer_id FROM fact_transactions WHERE customer_id IS NOT NULL
    AND quantity > 0 AND invoice NOT LIKE 'C%' AND invoice_date >= $start AND invoice_date < $end)
    SELECT count(*) FILTER (WHERE c.customer_id IS NOT NULL), count(*)
    FROM previous p LEFT JOIN current_period c USING(customer_id)"""
RATIOS = {
    "gross_margin",
    "average_order_value",
    "conversion_rate",
    "payment_success_rate",
    "return_rate",
    "customer_retention_rate",
    "customer_churn_rate",
    "customer_acquisition_cost",
    "stockout_rate",
    "on_time_delivery_rate",
}


def evaluate(warehouse, metric_id: str, start: date, end: date, as_of: datetime | None = None):
    if metric_id not in METRICS:
        raise ValueError("unknown metric")
    if end <= start or (end - start).days > 3660:
        raise ValueError("invalid date range")
    if as_of is None:
        as_of = datetime.now(UTC)
    if as_of.tzinfo is None:
        raise ValueError("as_of must include a timezone")
    definition = METRICS[metric_id]
    started = time.perf_counter()
    result = {
        "metric_id": metric_id,
        "metric_version": definition.version,
        "dataset_id": warehouse.snapshot,
        "dataset_version": warehouse.manifest["dataset_version"],
        "unit": definition.unit,
        "currency": warehouse.currency if definition.unit.startswith("currency") else None,
        "time_window": {
            "start": start.isoformat(),
            "end_exclusive": end.isoformat(),
            "as_of": as_of.isoformat(),
        },
        "filters": {},
        "grouping": [],
        "assumptions": [definition.limitation] if definition.limitation else [],
        "warnings": [],
        "status": "complete",
        "value": None,
        "numerator": None,
        "denominator": None,
        "observation_count": None,
        "population": None,
        "unavailable_reason": None,
    }
    validation = warehouse.manifest.get("validation")
    if isinstance(validation, dict) and validation.get("status") != "passed":
        result["warnings"].append("Snapshot was approved with observed validation findings.")
    as_of_date = as_of.astimezone(ZoneInfo("Asia/Kolkata")).date()
    if as_of_date < end:
        result["warnings"].append("The requested window extends beyond the as-of cutoff.")
    coverage_start = warehouse.manifest.get("date_start") or warehouse.manifest.get("date_min")
    coverage_end = warehouse.manifest.get("date_end_exclusive")
    if not coverage_end and warehouse.manifest.get("date_max"):
        coverage_end = (
            date.fromisoformat(warehouse.manifest["date_max"][:10]) + timedelta(days=1)
        ).isoformat()
    partial_coverage = bool(
        (coverage_start and start < date.fromisoformat(coverage_start[:10]))
        or (coverage_end and end > date.fromisoformat(coverage_end[:10]))
    )
    if partial_coverage:
        result["warnings"].append("The requested window extends beyond source coverage.")
    outside_coverage = bool(
        (coverage_start and end <= date.fromisoformat(coverage_start[:10]))
        or (coverage_end and start >= date.fromisoformat(coverage_end[:10]))
        or as_of_date < start
    )
    params = {
        "start": start.isoformat(),
        "end": end.isoformat(),
        "asof": as_of,
        "previous": (start - (end - start)).isoformat(),
    }
    statement = None
    if metric_id == "marketing_roi":
        result.update(
            status="unavailable",
            unavailable_reason="Incremental profit attribution is not available.",
        )
    elif (
        warehouse.currency == "INR"
        and hasattr(warehouse, "columns")
        and any(
            not set(fields).issubset(warehouse.columns.get(table, set()))
            for table, fields in FIELDS[metric_id].items()
        )
    ):
        result.update(
            status="unavailable",
            unavailable_reason="Required source fields are absent from the snapshot schema.",
        )
    elif outside_coverage:
        result.update(
            status="insufficient_observations",
            unavailable_reason="The requested window has no source coverage at the cutoff.",
        )
    elif metric_id in {"customer_retention_rate", "customer_churn_rate"} and (
        as_of_date < end
        or (coverage_start and (start - (end - start)) < date.fromisoformat(coverage_start[:10]))
        or (coverage_end and end > date.fromisoformat(coverage_end[:10]))
    ):
        result.update(
            status="insufficient_observations",
            unavailable_reason="The comparison cohort lacks complete history or follow-up.",
        )
    elif warehouse.currency == "GBP" and as_of < datetime.fromisoformat(
        warehouse.manifest["ingested_at"]
    ):
        result.update(
            status="unavailable",
            unavailable_reason="The source was not yet available at the cutoff.",
        )
    elif warehouse.currency == "GBP" and metric_id in {
        "customer_retention_rate",
        "customer_churn_rate",
    }:
        statement = UCI_RETENTION
        retained, prior = warehouse.connection.execute(
            statement, {k: params[k] for k in ("previous", "start", "end")}
        ).fetchall()[0]
        result.update(
            numerator=prior - retained if metric_id == "customer_churn_rate" else retained,
            denominator=prior,
            observation_count=prior,
        )
        result["warnings"].append(
            "UCI customer IDs are missing for some invoice lines; only identified customers enter the cohort."
        )
    elif warehouse.currency == "GBP" and metric_id not in {*UCI, "average_order_value"}:
        result.update(
            status="unavailable", unavailable_reason="Required source fields are absent from UCI."
        )
    elif warehouse.currency == "GBP":
        statement = UCI["gross_sales" if metric_id == "average_order_value" else metric_id]
        result["warnings"].append(
            "UCI invoice semantics differ from synthetic orders; source timestamps have unspecified timezone."
        )
        result["warnings"].append(
            "Negative-price adjustments and rows missing fields required by the metric are excluded."
        )
        row = warehouse.connection.execute(
            statement, {k: params[k] for k in ("start", "end")}
        ).fetchall()[0]
        result["numerator"], result["observation_count"] = row
        if metric_id == "average_order_value":
            result["denominator"] = row[1]
    elif metric_id in {"net_revenue", "gross_profit", "gross_margin", "average_order_value"}:
        statement = FINANCIAL
        sales, cost, orders, refunded, recovered = warehouse.connection.execute(
            statement, {k: params[k] for k in ("start", "end", "asof")}
        ).fetchall()[0]
        if sales is not None or refunded is not None or orders == 0:
            sales = sales or 0
            net = sales - (refunded or 0)
            profit = net - (cost or 0) + (recovered or 0)
            result["numerator"] = {
                "net_revenue": net,
                "gross_profit": profit,
                "gross_margin": profit,
                "average_order_value": sales,
            }[metric_id]
            result["denominator"] = {"gross_margin": net, "average_order_value": orders}.get(
                metric_id
            )
        result["observation_count"] = orders
    elif metric_id in {"customer_retention_rate", "customer_churn_rate"}:
        statement = RETENTION
        retained, prior = warehouse.connection.execute(statement, params).fetchall()[0]
        result.update(
            numerator=prior - retained if metric_id == "customer_churn_rate" else retained,
            denominator=prior,
            observation_count=prior,
        )
    elif metric_id == "order_volume":
        statement = SQL[metric_id]
        eligible, placed, completed, cancelled = warehouse.connection.execute(
            statement, {k: params[k] for k in ("start", "end", "asof")}
        ).fetchall()[0]
        result.update(
            numerator=eligible,
            observation_count=placed,
            population={
                "placed_orders": placed,
                "completed_orders": completed,
                "cancelled_orders": cancelled,
            },
        )
    elif metric_id == "payment_success_rate":
        statement = SQL[metric_id]
        numerator, denominator, paid_orders, attempted_orders = warehouse.connection.execute(
            statement, {k: params[k] for k in ("start", "end", "asof")}
        ).fetchall()[0]
        result.update(
            numerator=numerator,
            denominator=denominator,
            observation_count=denominator,
            population={"paid_orders": paid_orders, "orders_with_attempts": attempted_orders},
        )
    elif metric_id == "on_time_delivery_rate":
        statement = SQL[metric_id]
        numerator, denominator, pending = warehouse.connection.execute(
            statement, {k: params[k] for k in ("start", "end", "asof")}
        ).fetchall()[0]
        result.update(numerator=numerator, denominator=denominator, observation_count=denominator)
        result["warnings"].append(
            f"{pending} observed orders shipped in the window have pending or missing delivery timestamps."
        )
        result["warnings"].append(
            "Pending shipments not yet available in the source cannot be observed as of the cutoff."
        )
    else:
        statement = SQL[metric_id]
        numerator, denominator = warehouse.connection.execute(
            statement, {k: params[k] for k in ("start", "end", "asof")}
        ).fetchall()[0]
        result.update(numerator=numerator, observation_count=denominator)
        if metric_id in RATIOS:
            result["denominator"] = denominator
    missing_inventory_observations = False
    if (
        metric_id == "stockout_rate"
        and result["status"] == "complete"
        and hasattr(warehouse, "columns")
    ):
        lo = max(start, date.fromisoformat(coverage_start[:10])) if coverage_start else start
        hi = (
            min(end, as_of_date, date.fromisoformat(coverage_end[:10]))
            if coverage_end
            else min(end, as_of_date)
        )
        if hi > lo:
            expected = warehouse.connection.execute(
                """SELECT coalesce(sum(greatest(0,date_diff('day',greatest(?::DATE,created_at::DATE),?::DATE))),0)*4
                FROM dim_product WHERE available_at <= ?""",
                [lo.isoformat(), hi.isoformat(), as_of],
            ).fetchall()[0][0]
            if result["observation_count"] < expected:
                result["warnings"].append(
                    "Some expected product-region-day inventory observations are missing."
                )
                missing_inventory_observations = True
    if result["status"] == "complete":
        numerator, denominator = result["numerator"], result["denominator"]
        if numerator is None and metric_id == "gross_sales":
            result["numerator"] = 0
            result["value"] = 0.0
        elif numerator is None:
            result.update(
                status="insufficient_observations", unavailable_reason="No eligible observations."
            )
        elif metric_id in RATIOS and not denominator:
            result.update(
                status="insufficient_observations",
                unavailable_reason="Denominator is zero or missing.",
            )
        else:
            result["value"] = float(numerator / denominator if metric_id in RATIOS else numerator)
            if not math.isfinite(result["value"]):
                raise ValueError("non-finite metric result")
    if result["status"] == "complete" and (partial_coverage or as_of_date < end):
        result["status"] = "partial"
    if result["status"] in {"complete", "partial"} and (
        missing_inventory_observations
        or (isinstance(validation, dict) and validation.get("status") != "passed")
    ):
        result["status"] = "data_quality_limited"
    for key in ("numerator", "denominator"):
        if result[key] is not None:
            result[key] = float(result[key])
    result["provenance"] = {
        "query_id": str(uuid.uuid4()),
        "template_sha256": hashlib.sha256((statement or "unavailable").encode()).hexdigest(),
        "executed_at": datetime.now(UTC).isoformat(),
        "duration_ms": round((time.perf_counter() - started) * 1000, 2),
        "result_row_count": 1,
        "source_relations": ["transactions"]
        if warehouse.currency == "GBP"
        else list(definition.tables),
        "snapshot_checksums": {
            k: v["sha256"]
            for k, v in warehouse.manifest["tables"].items()
            if k in definition.tables or (warehouse.currency == "GBP" and k == "transactions")
        },
    }
    return result
