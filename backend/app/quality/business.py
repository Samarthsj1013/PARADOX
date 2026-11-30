"""Deterministic business-integrity checks, separate from business outcomes."""

# These queries mirror the documented snapshot validation rules and aggregate at
# the source grain before comparing facts; failed payments are not corruption.
CHECKS = (
    (
        "items.validity",
        "order_items",
        {"order_items": {"quantity", "unit_price", "unit_cost", "discount"}},
        "SELECT count(*), count(*) FILTER (WHERE quantity <= 0 OR unit_price < 0 OR unit_cost < 0 OR discount < 0 OR discount > quantity * unit_price) FROM stg_order_items",
    ),
    (
        "payments.validity",
        "payments",
        {"payments": {"amount", "status"}},
        "SELECT count(*), count(*) FILTER (WHERE amount < 0 OR status NOT IN ('success', 'failed')) FROM stg_payments",
    ),
    (
        "orders.status",
        "orders",
        {"orders": {"status"}},
        "SELECT count(*), count(*) FILTER (WHERE status NOT IN ('completed', 'cancelled', 'placed')) FROM stg_orders",
    ),
    (
        "payments.reconciliation",
        "payments",
        {
            "payments": {"order_id", "amount"},
            "order_items": {"order_id", "quantity", "unit_price", "discount"},
        },
        "SELECT count(*), count(*) FILTER (WHERE l.order_id IS NULL OR abs(p.amount - l.value) > 0.01) FROM stg_payments p LEFT JOIN (SELECT order_id, sum(quantity * unit_price - discount) value FROM stg_order_items GROUP BY order_id) l ON p.order_id = l.order_id",
    ),
    (
        "payments.outcome",
        "orders",
        {"orders": {"order_id", "status"}, "payments": {"order_id", "status"}},
        "SELECT count(*), count(*) FILTER (WHERE (o.status = 'completed' AND p.order_id IS NULL) OR (o.status = 'cancelled' AND p.order_id IS NOT NULL)) FROM stg_orders o LEFT JOIN (SELECT DISTINCT order_id FROM stg_payments WHERE status = 'success') p ON o.order_id = p.order_id",
    ),
    (
        "returns.reconciliation",
        "returns",
        {
            "returns": {"order_id", "line_no", "quantity", "refund_amount"},
            "order_items": {"order_id", "line_no", "quantity", "unit_price", "discount"},
        },
        "SELECT count(*), count(*) FILTER (WHERE i.order_id IS NULL OR r.qty > i.quantity OR r.qty <= 0 OR r.refund < 0 OR r.refund > floor((i.quantity * i.unit_price * 100 - i.discount * 100) * r.qty / i.quantity) / 100 + 0.001) FROM (SELECT order_id, line_no, sum(quantity) qty, sum(refund_amount) refund FROM stg_returns GROUP BY order_id, line_no) r LEFT JOIN stg_order_items i ON r.order_id = i.order_id AND r.line_no = i.line_no",
    ),
    (
        "session.order",
        "website_activity",
        {
            "website_activity": {"converted_order_id", "started_at"},
            "orders": {"order_id", "ordered_at"},
        },
        "SELECT count(*), count(*) FILTER (WHERE o.order_id IS NULL OR s.started_at > o.ordered_at) FROM stg_website_activity s LEFT JOIN stg_orders o ON s.converted_order_id = o.order_id WHERE s.converted_order_id IS NOT NULL",
    ),
    (
        "shipment.chronology",
        "logistics",
        {"logistics": {"shipped_at", "delivered_at"}},
        "SELECT count(*), count(*) FILTER (WHERE delivered_at < shipped_at) FROM stg_logistics",
    ),
    (
        "discount.allocation",
        "orders",
        {
            "orders": {"order_id", "order_discount"},
            "order_items": {"order_id", "discount", "item_discount", "allocated_order_discount"},
        },
        "SELECT count(*), count(*) FILTER (WHERE l.order_id IS NULL OR abs(o.order_discount - l.allocated) > 0.001 OR l.bad > 0) FROM stg_orders o LEFT JOIN (SELECT order_id, sum(allocated_order_discount) allocated, count(*) FILTER (WHERE abs(discount - item_discount - allocated_order_discount) > 0.001) bad FROM stg_order_items GROUP BY order_id) l ON o.order_id = l.order_id",
    ),
    (
        "return.chronology",
        "returns",
        {"returns": {"order_id", "returned_at"}, "logistics": {"order_id", "delivered_at"}},
        "SELECT count(*), count(*) FILTER (WHERE l.order_id IS NULL OR l.delivered_at IS NULL OR r.returned_at < l.delivered_at) FROM stg_returns r LEFT JOIN (SELECT order_id, max(delivered_at) delivered_at FROM stg_logistics GROUP BY order_id) l ON r.order_id = l.order_id",
    ),
    (
        "payment.chronology",
        "payments",
        {"payments": {"order_id", "attempted_at"}, "orders": {"order_id", "ordered_at"}},
        "SELECT count(*), count(*) FILTER (WHERE p.attempted_at < o.ordered_at) FROM stg_payments p JOIN stg_orders o ON p.order_id = o.order_id",
    ),
    (
        "session.customer",
        "website_activity",
        {
            "website_activity": {"customer_id", "converted_order_id"},
            "orders": {"order_id", "customer_id"},
        },
        "SELECT count(*), count(*) FILTER (WHERE s.customer_id IS DISTINCT FROM o.customer_id) FROM stg_website_activity s JOIN stg_orders o ON s.converted_order_id = o.order_id",
    ),
    (
        "orders.items_present",
        "orders",
        {"orders": {"order_id"}, "order_items": {"order_id"}},
        "SELECT count(*), count(*) FILTER (WHERE l.order_id IS NULL) FROM stg_orders o LEFT JOIN (SELECT DISTINCT order_id FROM stg_order_items) l ON o.order_id = l.order_id",
    ),
    (
        "customers.domain",
        "customers",
        {"customers": {"segment", "acquisition_channel"}},
        "SELECT count(*), count(*) FILTER (WHERE segment NOT IN ('new','regular','loyal') OR acquisition_channel NOT IN ('organic','search','social')) FROM stg_customers",
    ),
    (
        "products.domain",
        "products",
        {"products": {"category", "list_price", "unit_cost"}},
        "SELECT count(*), count(*) FILTER (WHERE category NOT IN ('home','fashion','electronics','beauty') OR list_price < 0 OR unit_cost < 0) FROM stg_products",
    ),
    (
        "marketing.validity",
        "marketing",
        {"marketing": {"channel", "spend", "impressions"}},
        "SELECT count(*), count(*) FILTER (WHERE channel NOT IN ('organic','search','social') OR spend < 0 OR impressions < 0) FROM stg_marketing",
    ),
    (
        "payment.gateway",
        "payments",
        {"payments": {"gateway"}},
        "SELECT count(*), count(*) FILTER (WHERE gateway NOT IN ('upi','card','netbanking')) FROM stg_payments",
    ),
    (
        "session.channel",
        "website_activity",
        {"website_activity": {"channel"}},
        "SELECT count(*), count(*) FILTER (WHERE channel NOT IN ('organic','search','social')) FROM stg_website_activity",
    ),
    (
        "session.customer_parent",
        "website_activity",
        {"website_activity": {"customer_id"}, "customers": {"customer_id"}},
        "SELECT count(*), count(*) FILTER (WHERE s.customer_id IS NOT NULL AND c.customer_id IS NULL) FROM stg_website_activity s LEFT JOIN (SELECT DISTINCT customer_id FROM stg_customers) c ON s.customer_id = c.customer_id",
    ),
    (
        "session.order_unique",
        "website_activity",
        {"website_activity": {"converted_order_id"}},
        "SELECT coalesce(sum(n),0), coalesce(sum(n - 1),0) FROM (SELECT count(*) n FROM stg_website_activity WHERE converted_order_id IS NOT NULL GROUP BY converted_order_id)",
    ),
)

# Availability is evaluated against each event's own timestamp; undelivered shipments
# legitimately have no delivery timestamp yet and are not treated as violations.
_EVENT_FIELDS = {
    "customers": "created_at",
    "products": "created_at",
    "orders": "ordered_at",
    "payments": "attempted_at",
    "website_activity": "started_at",
    "logistics": "shipped_at",
    "returns": "returned_at",
}
CHECKS += tuple(
    (
        f"availability.{relation}",
        relation,
        {relation: {event, "available_at"}},
        f"SELECT count(*), count(*) FILTER (WHERE try_cast(available_at AS TIMESTAMPTZ) < try_cast({event} AS TIMESTAMPTZ)) FROM stg_{relation}",
    )
    for relation, event in _EVENT_FIELDS.items()
)
CHECKS += (
    (
        "availability.delivery",
        "logistics",
        {"logistics": {"delivered_at", "available_at"}},
        "SELECT count(*), count(*) FILTER (WHERE delivered_at IS NOT NULL AND try_cast(available_at AS TIMESTAMPTZ) < try_cast(delivered_at AS TIMESTAMPTZ)) FROM stg_logistics",
    ),
    (
        "session.acquisition",
        "website_activity",
        {
            "website_activity": {"customer_id", "started_at"},
            "customers": {"customer_id", "created_at"},
        },
        "SELECT count(*), count(*) FILTER (WHERE s.started_at < c.created_at) FROM stg_website_activity s JOIN stg_customers c ON s.customer_id = c.customer_id",
    ),
    (
        "shipment.order_times",
        "logistics",
        {
            "logistics": {"order_id", "shipped_at", "promised_at"},
            "orders": {"order_id", "ordered_at"},
        },
        "SELECT count(*), count(*) FILTER (WHERE l.shipped_at < o.ordered_at OR l.promised_at < o.ordered_at) FROM stg_logistics l JOIN stg_orders o ON l.order_id = o.order_id",
    ),
)

CHECKS += (
    (
        "returns.validity",
        "returns",
        {"returns": {"quantity", "refund_amount"}},
        "SELECT count(*), count(*) FILTER (WHERE quantity <= 0 OR refund_amount < 0) FROM stg_returns",
    ),
    (
        "shipment.order_status",
        "logistics",
        {"logistics": {"order_id"}, "orders": {"order_id", "status"}},
        "SELECT count(*), count(*) FILTER (WHERE o.status <> 'completed') FROM stg_logistics l JOIN stg_orders o ON l.order_id = o.order_id",
    ),
)
CHECKS += (
    (
        "inventory.availability",
        "inventory",
        {"inventory": {"opening_units", "replenished_units", "sold_units", "available_units"}},
        "SELECT count(*), count(*) FILTER (WHERE available_units <> opening_units + replenished_units OR replenished_units < 0 OR sold_units < 0 OR opening_units < 0) FROM stg_inventory",
    ),
    (
        "inventory.continuity",
        "inventory",
        {"inventory": {"product_id", "region", "day", "opening_units", "closing_units"}},
        "SELECT count(*), count(*) FILTER (WHERE prior_close IS NOT NULL AND opening_units <> prior_close) FROM (SELECT opening_units, lag(closing_units) OVER (PARTITION BY product_id,region ORDER BY day) prior_close FROM stg_inventory)",
    ),
    (
        "inventory.sales",
        "inventory",
        {
            "inventory": {"product_id", "region", "day", "sold_units"},
            "orders": {"order_id", "region", "ordered_at", "status"},
            "order_items": {"order_id", "product_id", "quantity"},
        },
        "WITH actual AS (SELECT l.product_id,o.region,CAST(timezone('Asia/Kolkata',o.ordered_at) AS DATE) business_day,sum(l.quantity) quantity FROM (SELECT DISTINCT order_id,region,ordered_at,status FROM stg_orders) o JOIN stg_order_items l USING(order_id) WHERE o.status='completed' GROUP BY 1,2,3) SELECT count(*),count(*) FILTER (WHERE s.sold_units <> coalesce(a.quantity,0)) FROM stg_inventory s LEFT JOIN actual a ON s.product_id=a.product_id AND s.region=a.region AND s.day=a.business_day",
    ),
    (
        "inventory.order_stock",
        "order_items",
        {
            "inventory": {"product_id", "region", "day", "available_units"},
            "orders": {"order_id", "region", "ordered_at"},
            "order_items": {"order_id", "product_id"},
        },
        "SELECT count(*), count(*) FILTER (WHERE s.available_units IS NULL OR s.available_units = 0) FROM stg_orders o JOIN stg_order_items l USING(order_id) LEFT JOIN stg_inventory s ON s.product_id=l.product_id AND s.region=o.region AND s.day=CAST(timezone('Asia/Kolkata',o.ordered_at) AS DATE)",
    ),
    (
        "session.demand",
        "website_activity",
        {
            "website_activity": {
                "requested_units",
                "fulfilled_units",
                "unfulfilled_units",
                "substituted_units",
                "inventory_abandoned",
                "converted_order_id",
                "purchase_attempt",
            }
        },
        "SELECT count(*),count(*) FILTER (WHERE requested_units < 0 OR fulfilled_units < 0 OR unfulfilled_units < 0 OR substituted_units < 0 OR requested_units <> fulfilled_units + unfulfilled_units OR substituted_units > fulfilled_units OR (inventory_abandoned AND (converted_order_id IS NOT NULL OR NOT purchase_attempt)) OR (NOT purchase_attempt AND requested_units <> 0)) FROM stg_website_activity",
    ),
    (
        "inventory.demand_units",
        "inventory",
        {
            "inventory": {
                "requested_units",
                "fulfilled_demand_units",
                "unfulfilled_demand_units",
                "substituted_demand_units",
                "stockout_observations",
            }
        },
        "SELECT count(*),count(*) FILTER (WHERE requested_units < 0 OR fulfilled_demand_units < 0 OR unfulfilled_demand_units < 0 OR substituted_demand_units < 0 OR stockout_observations < 0 OR substituted_demand_units > fulfilled_demand_units) FROM stg_inventory",
    ),
)
CHECKS += (
    (
        "inventory.demand_reconciliation",
        "inventory",
        {
            "inventory": {
                "requested_units",
                "fulfilled_demand_units",
                "unfulfilled_demand_units",
                "substituted_demand_units",
            },
            "website_activity": {
                "requested_units",
                "fulfilled_units",
                "unfulfilled_units",
                "substituted_units",
            },
        },
        "SELECT 1, CAST(i.r <> s.r OR i.f <> s.f OR i.u <> s.u OR i.x <> s.x AS INTEGER) FROM (SELECT coalesce(sum(requested_units),0) r,coalesce(sum(fulfilled_demand_units),0) f,coalesce(sum(unfulfilled_demand_units),0) u,coalesce(sum(substituted_demand_units),0) x FROM stg_inventory) i CROSS JOIN (SELECT coalesce(sum(requested_units),0) r,coalesce(sum(fulfilled_units),0) f,coalesce(sum(unfulfilled_units),0) u,coalesce(sum(substituted_units),0) x FROM stg_website_activity) s",
    ),
)
CHECKS += (
    (
        "orders.channel",
        "orders",
        {"orders": {"channel"}},
        "SELECT count(*), count(*) FILTER (WHERE channel NOT IN ('organic','search','social')) FROM stg_orders",
    ),
)
