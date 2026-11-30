"""Approved source schema field sets for drift checks, keyed by dataset and schema version."""

SCHEMAS = {
    ("synthetic", "2"): {
        "customers": "acquisition_channel available_at baseline_propensity created_at customer_id region segment snapshot_id",
        "inventory": "available_at available_units closing_units day fulfilled_demand_units opening_units product_id region replenished_units requested_units snapshot_id sold_units stockout_observations substituted_demand_units unfulfilled_demand_units",
        "logistics": "available_at delivered_at order_id promised_at provider shipment_id shipped_at snapshot_id warehouse",
        "marketing": "available_at channel day impressions region snapshot_id spend",
        "order_items": "allocated_order_discount available_at discount item_discount line_no order_id product_id quantity snapshot_id unit_cost unit_price",
        "orders": "available_at channel customer_id order_discount order_id ordered_at region snapshot_id status",
        "payments": "amount attempted_at available_at gateway order_id payment_id snapshot_id status",
        "products": "available_at category created_at list_price product_id snapshot_id unit_cost",
        "returns": "available_at line_no order_id quantity refund_amount return_id returned_at snapshot_id",
        "website_activity": "available_at channel converted_order_id customer_id days_since_last_purchase fulfilled_units inventory_abandoned prior_experience purchase_attempt region requested_units session_id snapshot_id started_at stockout_observed substituted_units unfulfilled_units",
    },
    ("real_uci_online_retail_ii", "1"): {
        "transactions": "country customer_id description invoice invoice_date quantity source_row source_sheet stock_code unit_price",
    },
}
SCHEMAS = {
    key: {name: frozenset(fields.split()) for name, fields in tables.items()}
    for key, tables in SCHEMAS.items()
}
