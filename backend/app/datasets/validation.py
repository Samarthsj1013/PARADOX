"""Explicit integrity checks; this is not the future quality intelligence engine."""

import re
from numbers import Number

import duckdb
import numpy as np
import pandas as pd

KEYS = {
    "customers": ["customer_id"],
    "products": ["product_id"],
    "orders": ["order_id"],
    "order_items": ["order_id", "line_no"],
    "payments": ["payment_id"],
    "inventory": ["product_id", "region", "day"],
    "marketing": ["channel", "region", "day"],
    "website_activity": ["session_id"],
    "logistics": ["shipment_id"],
    "returns": ["return_id"],
}
FKS = [
    ("orders", "customer_id", "customers", "customer_id"),
    ("order_items", "order_id", "orders", "order_id"),
    ("order_items", "product_id", "products", "product_id"),
    ("payments", "order_id", "orders", "order_id"),
    ("inventory", "product_id", "products", "product_id"),
    ("logistics", "order_id", "orders", "order_id"),
    ("returns", "order_id", "orders", "order_id"),
]
REQUIRED = {
    "customers": ["created_at", "acquisition_channel", "region", "segment"],
    "products": ["category", "list_price", "unit_cost", "created_at"],
    "orders": ["customer_id", "ordered_at", "status", "region", "channel"],
    "order_items": ["product_id", "quantity", "unit_price", "unit_cost", "discount"],
    "payments": ["order_id", "attempted_at", "gateway", "status", "amount"],
    "inventory": [
        "available_units",
        "opening_units",
        "replenished_units",
        "sold_units",
        "closing_units",
        "substituted_demand_units",
    ],
    "marketing": ["spend", "impressions"],
    "website_activity": ["started_at", "region", "channel"],
    "logistics": ["order_id", "shipped_at", "promised_at"],
    "returns": ["order_id", "line_no", "returned_at", "quantity", "refund_amount"],
}


def _result(issues: list[str]) -> dict:
    """Expose stable rule identifiers without inventing unmeasured row counts."""
    prefixes = {
        "missing tables": "schema.missing_table",
        "missing columns": "schema.missing_column",
        "unexpected nulls": "schema.null_required",
        "null key": "key.null",
        "duplicate keys": "key.duplicate",
        "invalid foreign keys": "foreign_key.missing_parent",
        "invalid financial values": "finance.invalid_line",
        "invalid payments": "payment.invalid",
        "invalid order status": "order.invalid_status",
        "inventory mismatch": "inventory.availability",
        "inventory conservation": "inventory.conservation",
    }
    findings = []
    for issue in issues:
        code = next((value for key, value in prefixes.items() if key in issue), None)
        if code is None:
            code = "integrity." + re.sub(r"[^a-z0-9]+", "_", issue.lower()).strip("_")
        candidate = issue.split(":", 1)[0].split(".", 1)[0] if ":" in issue else None
        table = candidate if candidate in KEYS else None
        count_match = re.search(r": (\d+) (?:duplicate keys|invalid foreign keys)$", issue)
        findings.append(
            {
                "rule_id": code,
                "table": table,
                "severity": "error",
                "affected_rows": int(count_match.group(1)) if count_match else None,
                "evidence": issue,
            }
        )
    return (
        {"status": "failed", "issues": issues, "findings": findings}
        if issues
        else {"status": "passed", "issues": []}
    )


def validate(tables: dict[str, pd.DataFrame], *, require_v2: bool = False) -> dict:
    issues = []
    missing = sorted(set(KEYS) - set(tables))
    if missing:
        return _result([f"missing tables: {missing}"])
    for name, required in REQUIRED.items():
        absent = sorted(set(required) - set(tables[name].columns))
        if absent:
            issues.append(f"{name}: missing columns {absent}")
        elif tables[name][required].isna().any().any():
            issues.append(f"{name}: unexpected nulls")
    if issues:
        return _result(issues)
    for name, columns in {
        "website_activity": ("customer_id", "converted_order_id"),
        "logistics": ("delivered_at",),
    }.items():
        absent = set(columns) - set(tables[name].columns)
        if absent:
            issues.append(f"{name}: missing columns {sorted(absent)}")
    numeric = {
        "products": ("list_price", "unit_cost"),
        "order_items": ("line_no", "quantity", "unit_price", "unit_cost", "discount"),
        "payments": ("amount",),
        "inventory": (
            "opening_units",
            "replenished_units",
            "sold_units",
            "closing_units",
            "available_units",
            "substituted_demand_units",
        ),
        "marketing": ("spend", "impressions"),
        "returns": ("line_no", "quantity", "refund_amount"),
    }
    for name, columns in numeric.items():
        for column in columns:
            if column not in tables[name]:
                issues.append(f"{name}: missing numeric column {column}")
                continue
            values = tables[name][column]
            if pd.api.types.is_bool_dtype(values) or (
                not pd.api.types.is_numeric_dtype(values)
                and not values.dropna()
                .map(lambda value: isinstance(value, Number) and not isinstance(value, bool))
                .all()
            ):
                issues.append(f"{name}: invalid numeric type for {column}")
            elif not np.isfinite(values.dropna().astype(float)).all():
                issues.append(f"{name}: nonfinite numeric value in {column}")
    if issues:
        return _result(issues)
    integral = {
        "order_items": ("line_no", "quantity"),
        "inventory": (
            "opening_units",
            "replenished_units",
            "sold_units",
            "closing_units",
            "available_units",
            "substituted_demand_units",
        ),
        "marketing": ("impressions",),
        "returns": ("line_no", "quantity"),
    }
    for name, columns in integral.items():
        for column in columns:
            values = tables[name][column].astype(float)
            if ((values % 1) != 0).any():
                issues.append(f"{name}: nonintegral values in {column}")
    if issues:
        return _result(issues)
    # Schema v2 adds demand observations at existing inventory/session grains.
    demand_fields = {
        "requested_units",
        "fulfilled_demand_units",
        "unfulfilled_demand_units",
        "stockout_observations",
    }
    session_fields = {
        "purchase_attempt",
        "requested_units",
        "fulfilled_units",
        "substituted_units",
        "unfulfilled_units",
        "stockout_observed",
        "inventory_abandoned",
    }
    inv = tables["inventory"]
    sessions = tables["website_activity"]
    if require_v2 or demand_fields & set(inv.columns) or session_fields & set(sessions.columns):
        if not demand_fields.issubset(inv.columns) or not session_fields.issubset(sessions.columns):
            issues.append("inventory demand: incomplete v2 fields")
        else:
            session_units = {
                "requested_units",
                "fulfilled_units",
                "substituted_units",
                "unfulfilled_units",
            }
            flags = {"purchase_attempt", "stockout_observed", "inventory_abandoned"}
            if (
                any(not pd.api.types.is_integer_dtype(inv[col]) for col in demand_fields)
                or any(not pd.api.types.is_integer_dtype(sessions[col]) for col in session_units)
                or any(not pd.api.types.is_bool_dtype(sessions[col]) for col in flags)
            ):
                return _result(["inventory demand: invalid v2 field types"])
            if (sessions[list(session_units)] < 0).any().any():
                issues.append("website_activity: negative demand units")
            if (
                inv[list(demand_fields)].isna().any().any()
                or (inv[list(demand_fields)] < 0).any().any()
                or (
                    inv.requested_units != inv.fulfilled_demand_units + inv.unfulfilled_demand_units
                ).any()
                or (inv.substituted_demand_units > inv.fulfilled_demand_units).any()
            ):
                issues.append("inventory demand: invalid accounting")
            if (
                sessions[list(session_fields)].isna().any().any()
                or (
                    sessions.requested_units
                    != sessions.fulfilled_units + sessions.unfulfilled_units
                ).any()
                or (sessions.substituted_units > sessions.fulfilled_units).any()
                or (
                    sessions.inventory_abandoned
                    & (sessions.converted_order_id.notna() | ~sessions.purchase_attempt)
                ).any()
                or ((~sessions.purchase_attempt) & (sessions.requested_units != 0)).any()
            ):
                issues.append("website_activity: invalid inventory demand accounting")
            if (
                inv.requested_units.sum() != sessions.requested_units.sum()
                or inv.fulfilled_demand_units.sum() != sessions.fulfilled_units.sum()
                or inv.unfulfilled_demand_units.sum() != sessions.unfulfilled_units.sum()
                or inv.substituted_demand_units.sum() != sessions.substituted_units.sum()
            ):
                issues.append("inventory demand: session totals do not reconcile")
    if issues:
        return _result(issues)
    for name, field in {
        "customers": "created_at",
        "products": "created_at",
        "orders": "ordered_at",
        "payments": "attempted_at",
        "website_activity": "started_at",
        "logistics": "shipped_at",
        "returns": "returned_at",
    }.items():
        if not pd.api.types.is_datetime64_any_dtype(tables[name][field]):
            issues.append(f"{name}: invalid timestamp type for {field}")
    if issues:
        return _result(issues)
    for name, columns in KEYS.items():
        frame = tables[name]
        if not set(columns + ["available_at"]).issubset(frame.columns):
            issues.append(f"{name}: missing key or availability column")
            continue
        if frame[columns].isna().any().any():
            issues.append(f"{name}: null key")
        count = int(frame.duplicated(columns).sum())
        if count:
            issues.append(f"{name}: {count} duplicate keys")
    for child, column, parent, key in FKS:
        if column in tables[child] and key in tables[parent]:
            bad = ~tables[child][column].isin(tables[parent][key])
            if bad.any():
                issues.append(f"{child}.{column}: {int(bad.sum())} invalid foreign keys")
    items, orders, payments = tables["order_items"], tables["orders"], tables["payments"]
    if (
        (items.quantity <= 0).any()
        or (items.unit_price < 0).any()
        or (items.unit_cost < 0).any()
        or (items.discount < 0).any()
        or (items.discount > items.quantity * items.unit_price).any()
    ):
        issues.append("order_items: invalid financial values")
    if (tables["inventory"].available_units < 0).any() or (tables["marketing"].spend < 0).any():
        issues.append("negative inventory or marketing spend")
    if (payments.amount < 0).any() or not set(payments.status).issubset({"success", "failed"}):
        issues.append("invalid payments")
    if not set(orders.status).issubset({"completed", "cancelled", "placed"}):
        issues.append("invalid order status")
    for name, column, allowed in [
        ("customers", "segment", {"new", "regular", "loyal"}),
        ("customers", "acquisition_channel", {"organic", "search", "social"}),
        ("products", "category", {"home", "fashion", "electronics", "beauty"}),
        ("orders", "channel", {"organic", "search", "social"}),
        ("marketing", "channel", {"organic", "search", "social"}),
        ("website_activity", "channel", {"organic", "search", "social"}),
        ("payments", "gateway", {"upi", "card", "netbanking"}),
    ]:
        if not set(tables[name][column]).issubset(allowed):
            issues.append(f"{name}: invalid {column} domain")
    shipped = tables["logistics"]
    if (shipped.delivered_at < shipped.shipped_at).any():
        issues.append("delivery before shipment")
    successful = set(payments.loc[payments.status == "success", "order_id"])
    if not set(orders.loc[orders.status == "completed", "order_id"]).issubset(successful):
        issues.append("completed orders without successful payment")
    if set(orders.loc[orders.status == "cancelled", "order_id"]) & successful:
        issues.append("cancelled orders with successful payment")
    returned = tables["returns"]
    if not set(zip(returned.order_id, returned.line_no)).issubset(
        set(zip(items.order_id, items.line_no))
    ):
        issues.append("returns without matching item")
    if (returned.quantity <= 0).any() or (returned.refund_amount < 0).any():
        issues.append("negative return values")
    return_totals = returned.groupby(["order_id", "line_no"], as_index=False)[
        ["quantity", "refund_amount"]
    ].sum()
    if len(return_totals):
        compared = return_totals.merge(
            items, on=["order_id", "line_no"], suffixes=("_returned", "_sold"), how="left"
        )
        # A partial return cannot refund more than its prorated paid line value.
        net_paise = compared.quantity_sold * (
            compared.unit_price.astype(float) * 100
        ).round().astype("int64") - (compared.discount.astype(float) * 100).round().astype("int64")
        maximum_refund = (net_paise * compared.quantity_returned // compared.quantity_sold) / 100
        if (compared.quantity_returned > compared.quantity_sold).any() or (
            compared.refund_amount.astype(float) > maximum_refund + 0.001
        ).any():
            issues.append("returned quantities or refunds exceed purchase")
    event_fields = {
        "customers": "created_at",
        "products": "created_at",
        "orders": "ordered_at",
        "payments": "attempted_at",
        "website_activity": "started_at",
        "logistics": "delivered_at",
        "returns": "returned_at",
    }
    for name, event in event_fields.items():
        if (tables[name].available_at < tables[name][event]).any():
            issues.append(f"{name}: available before event")
    customer_created = orders.merge(
        tables["customers"][["customer_id", "created_at"]], on="customer_id"
    )
    if (customer_created.ordered_at < customer_created.created_at).any():
        issues.append("order before customer creation")
    session_created = (
        tables["website_activity"]
        .dropna(subset=["customer_id"])
        .merge(tables["customers"][["customer_id", "created_at"]], on="customer_id")
    )
    if (session_created.started_at < session_created.created_at).any():
        issues.append("session before customer creation")
    ship_times = shipped.merge(orders[["order_id", "ordered_at"]], on="order_id")
    if (ship_times.shipped_at < ship_times.ordered_at).any():
        issues.append("shipment before order")
    if (ship_times.promised_at < ship_times.ordered_at).any():
        issues.append("promised delivery before order")
    payment_times = payments.merge(orders[["order_id", "ordered_at"]], on="order_id")
    if (payment_times.attempted_at < payment_times.ordered_at).any():
        issues.append("payment before order")
    if not set(tables["website_activity"].converted_order_id.dropna()).issubset(
        set(orders.order_id)
    ):
        issues.append("session references unknown converted order")
    if tables["website_activity"].converted_order_id.dropna().duplicated().any():
        issues.append("order linked to multiple sessions")
    if not set(tables["website_activity"].customer_id.dropna()).issubset(
        set(tables["customers"].customer_id)
    ):
        issues.append("session references unknown customer")
    return_times = returned.merge(shipped[["order_id", "delivered_at"]], on="order_id", how="left")
    if (
        return_times.delivered_at.isna().any()
        or (return_times.returned_at < return_times.delivered_at).any()
    ):
        issues.append("return precedes delivery or has no shipment")
    completed_ids = set(orders.loc[orders.status == "completed", "order_id"])
    if not set(shipped.order_id).issubset(completed_ids):
        issues.append("shipment for non-completed order")
    line_amounts = (
        items.assign(
            value=items.quantity * items.unit_price.astype(float) - items.discount.astype(float)
        )
        .groupby("order_id")
        .value.sum()
    )
    expected_amounts = payments.order_id.map(line_amounts)
    if (
        expected_amounts.isna().any()
        or ((payments.amount.astype(float) - expected_amounts).abs() > 0.01).any()
    ):
        issues.append("payment amount does not match order items")
    if {"item_discount", "allocated_order_discount"}.issubset(
        items.columns
    ) and "order_discount" in orders:
        combined = items.item_discount.astype(float) + items.allocated_order_discount.astype(float)
        if ((combined - items.discount.astype(float)).abs() > 0.001).any():
            issues.append("order_items: discount components do not reconcile")
        allocated = items.groupby("order_id").allocated_order_discount.sum().astype(float)
        order_discount = orders.order_id.map(allocated)
        if (
            order_discount.isna().any()
            or ((order_discount - orders.order_discount.astype(float)).abs() > 0.001).any()
        ):
            issues.append("orders: allocated discount does not reconcile")
    linked_sessions = (
        tables["website_activity"]
        .dropna(subset=["converted_order_id"])
        .merge(
            orders[["order_id", "ordered_at", "customer_id"]],
            left_on="converted_order_id",
            right_on="order_id",
            how="inner",
        )
    )
    if (linked_sessions.started_at > linked_sessions.ordered_at).any():
        issues.append("website_activity: conversion session occurs after order")
    if (linked_sessions.customer_id_x != linked_sessions.customer_id_y).any():
        issues.append("website_activity: conversion customer differs from order")
    if require_v2 and not set(orders.order_id).issubset(
        set(tables["website_activity"].converted_order_id.dropna())
    ):
        issues.append("website_activity: orders missing conversion sessions")
    for name in ("customers", "orders", "inventory", "marketing", "website_activity"):
        if not set(tables[name].region).issubset({"North", "South", "East", "West"}):
            issues.append(f"{name}: invalid region")
    with duckdb.connect() as conn:
        conn.register("order_data", orders)
        conn.register("line_data", items)
        conn.register("stock_data", tables["inventory"])
        missing_stock, unavailable = conn.execute(
            """SELECT count(*) FILTER (WHERE s.available_units IS NULL),
                      count(*) FILTER (WHERE s.available_units=0)
               FROM order_data o JOIN line_data l USING(order_id)
               LEFT JOIN stock_data s ON s.product_id=l.product_id AND s.region=o.region
                 AND CAST(s.day AS DATE)=CAST(timezone('Asia/Kolkata',o.ordered_at) AS DATE)"""
        ).fetchone()
        bad_balance, bad_continuity = conn.execute(
            """SELECT count(*) FILTER (WHERE opening_units + replenished_units - sold_units != closing_units
                                             OR available_units != opening_units + replenished_units
                                             OR closing_units < 0 OR replenished_units < 0 OR sold_units < 0),
                      count(*) FILTER (WHERE prior_close IS NOT NULL AND opening_units != prior_close)
               FROM (SELECT *, lag(closing_units) OVER (PARTITION BY product_id,region ORDER BY day) prior_close
                     FROM stock_data)"""
        ).fetchone()
        sales_mismatch = conn.execute(
            """WITH actual AS (
                   SELECT l.product_id,o.region,CAST(timezone('Asia/Kolkata',o.ordered_at) AS DATE) AS business_day,
                          sum(l.quantity) quantity
                   FROM (SELECT DISTINCT order_id,region,ordered_at,status FROM order_data) o JOIN line_data l USING(order_id)
                   WHERE o.status='completed' GROUP BY 1,2,3)
               SELECT count(*) FROM stock_data s LEFT JOIN actual a
                 ON s.product_id=a.product_id AND s.region=a.region AND CAST(s.day AS DATE)=a.business_day
               WHERE s.sold_units != coalesce(a.quantity,0)"""
        ).fetchone()[0]
    if missing_stock or unavailable:
        issues.append(f"inventory mismatch: {missing_stock} missing and {unavailable} stockouts")
    if bad_balance or bad_continuity or sales_mismatch:
        issues.append(
            f"inventory conservation: {bad_balance} balance, {bad_continuity} continuity, {sales_mismatch} sales mismatches"
        )
    return _result(issues)
