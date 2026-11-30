"""Versioned metric definitions and grain-safe aggregate SQL templates."""

from dataclasses import asdict, dataclass

FIELDS = {
    "gross_sales": {
        "orders": ["order_id", "ordered_at", "status", "available_at"],
        "order_items": ["order_id", "quantity", "unit_price", "discount", "available_at"],
    },
    "net_revenue": {
        "orders": ["order_id", "ordered_at", "status", "available_at"],
        "order_items": [
            "order_id",
            "line_no",
            "quantity",
            "unit_price",
            "discount",
            "available_at",
        ],
        "returns": ["order_id", "line_no", "returned_at", "refund_amount", "available_at"],
    },
    "gross_profit": {
        "orders": ["order_id", "ordered_at", "status", "available_at"],
        "order_items": [
            "order_id",
            "line_no",
            "quantity",
            "unit_price",
            "discount",
            "unit_cost",
            "available_at",
        ],
        "returns": [
            "order_id",
            "line_no",
            "quantity",
            "returned_at",
            "refund_amount",
            "available_at",
        ],
    },
    "gross_margin": {
        "orders": ["order_id", "ordered_at", "status", "available_at"],
        "order_items": [
            "order_id",
            "line_no",
            "quantity",
            "unit_price",
            "discount",
            "unit_cost",
            "available_at",
        ],
        "returns": [
            "order_id",
            "line_no",
            "quantity",
            "returned_at",
            "refund_amount",
            "available_at",
        ],
    },
    "order_volume": {"orders": ["order_id", "ordered_at", "status", "available_at"]},
    "average_order_value": {
        "orders": ["order_id", "ordered_at", "status", "available_at"],
        "order_items": ["order_id", "quantity", "unit_price", "discount", "available_at"],
    },
    "conversion_rate": {
        "website_activity": ["session_id", "started_at", "converted_order_id", "available_at"],
        "orders": ["order_id", "available_at"],
    },
    "payment_success_rate": {"payments": ["status", "attempted_at", "available_at"]},
    "return_rate": {
        "orders": ["order_id", "ordered_at", "status", "available_at"],
        "order_items": ["order_id", "line_no", "quantity", "available_at"],
        "returns": ["order_id", "line_no", "quantity", "returned_at", "available_at"],
    },
    "customer_retention_rate": {"orders": ["customer_id", "ordered_at", "status", "available_at"]},
    "customer_churn_rate": {"orders": ["customer_id", "ordered_at", "status", "available_at"]},
    "customer_acquisition_cost": {
        "orders": ["customer_id", "ordered_at", "status", "available_at"],
        "marketing": ["day", "spend", "available_at"],
    },
    "marketing_roi": {"marketing": ["day", "spend"], "incremental_profit_evidence": ["value"]},
    "stockout_rate": {
        "inventory": ["day", "available_units", "available_at"],
        "products": ["created_at", "available_at"],
    },
    "on_time_delivery_rate": {
        "logistics": ["order_id", "shipped_at", "promised_at", "delivered_at", "available_at"]
    },
}


@dataclass(frozen=True)
class Metric:
    id: str
    name: str
    description: str
    unit: str
    tables: tuple[str, ...]
    method: str
    event_date: str
    numerator: str
    denominator: str | None = None
    limitation: str = ""
    version: str = "1.0"

    def describe(self):
        value = asdict(self)
        value.update(
            time_grains=["day", "week", "month", "quarter", "year"],
            null_handling="A zero or missing denominator yields an unavailable value.",
            currency="dataset currency for monetary results",
            supported_dimensions={
                "gross_sales": ["region", "channel", "segment", "category", "product"],
                "order_volume": ["region", "channel", "segment", "category", "product"],
                "conversion_rate": ["region", "channel", "segment"],
                "payment_success_rate": ["region", "channel", "segment", "payment_method"],
                "stockout_rate": ["region", "category", "product"],
            }.get(self.id, []),
            eligibility="See method, event date and limitations; availability is constrained by the as-of cutoff.",
            capability_requirements=list(self.tables),
            required_fields=FIELDS[self.id],
            uci_required_fields={
                "gross_sales": ["invoice", "quantity", "unit_price", "invoice_date"],
                "net_revenue": ["quantity", "unit_price", "invoice_date"],
                "order_volume": ["invoice", "quantity", "unit_price", "invoice_date"],
                "average_order_value": ["invoice", "quantity", "unit_price", "invoice_date"],
                "customer_retention_rate": ["invoice", "customer_id", "quantity", "invoice_date"],
                "customer_churn_rate": ["invoice", "customer_id", "quantity", "invoice_date"],
            }.get(self.id),
            supported_datasets=(
                ["synthetic", "real_uci_online_retail_ii"]
                if self.id
                in {
                    "gross_sales",
                    "net_revenue",
                    "order_volume",
                    "average_order_value",
                    "customer_retention_rate",
                    "customer_churn_rate",
                }
                else (["synthetic"] if self.id != "marketing_roi" else [])
            ),
        )
        return value


METRICS = {
    m.id: m
    for m in (
        Metric(
            "gross_sales",
            "Gross sales",
            "Eligible line value before returns",
            "currency",
            ("orders", "order_items"),
            "sum(quantity * unit_price - discount)",
            "ordered_at",
            "line value",
            limitation="Discounts are included; cancelled orders excluded.",
        ),
        Metric(
            "net_revenue",
            "Net revenue",
            "Gross sales less refunds in the window",
            "currency",
            ("orders", "order_items", "returns"),
            "gross sales less refund flow",
            "ordered_at / returned_at",
            "sales less refunds",
            limitation="Period flow; returns may relate to earlier sales.",
        ),
        Metric(
            "gross_profit",
            "Gross profit",
            "Net revenue less cost of goods",
            "currency",
            ("orders", "order_items", "returns"),
            "net revenue less cost plus returned-unit cost",
            "ordered_at / returned_at",
            "profit",
            limitation="Assumes returned-unit cost recovery; not operating profit.",
        ),
        Metric(
            "gross_margin",
            "Gross margin",
            "Gross profit divided by net revenue",
            "ratio",
            ("orders", "order_items", "returns"),
            "gross profit / net revenue",
            "ordered_at / returned_at",
            "gross profit",
            "net revenue",
            limitation="Negative net revenue affects interpretation.",
        ),
        Metric(
            "order_volume",
            "Order volume",
            "Distinct non-cancelled orders",
            "orders",
            ("orders",),
            "count distinct orders",
            "ordered_at",
            "eligible orders",
        ),
        Metric(
            "average_order_value",
            "Average order value",
            "Gross sales per eligible order",
            "currency/order",
            ("orders", "order_items"),
            "gross sales / distinct orders",
            "ordered_at",
            "gross sales",
            "eligible orders",
        ),
        Metric(
            "conversion_rate",
            "Conversion rate",
            "Sessions resulting in order placement",
            "ratio",
            ("website_activity", "orders"),
            "converted sessions / sessions",
            "started_at",
            "converted sessions",
            "sessions",
            limitation="Conversion means placement, including subsequently cancelled orders, not payment.",
            version="2.0",
        ),
        Metric(
            "payment_success_rate",
            "Payment success rate",
            "Successful attempts as a share of attempts",
            "ratio",
            ("payments",),
            "successful attempts / attempts",
            "attempted_at",
            "successful attempts",
            "attempts",
            limitation="Attempt-level, including retries.",
        ),
        Metric(
            "return_rate",
            "Return rate",
            "Units returned within 30 days for mature order cohorts",
            "ratio",
            ("orders", "order_items", "returns"),
            "returned units / purchased units",
            "ordered_at",
            "returned units",
            "purchased units",
            limitation="Requires 30 days of follow-up as of the cutoff.",
        ),
        Metric(
            "customer_retention_rate",
            "Customer retention",
            "Prior-period buyers who bought again",
            "ratio",
            ("orders",),
            "repeat customers / prior customers",
            "ordered_at",
            "repeat customers",
            "prior customers",
        ),
        Metric(
            "customer_churn_rate",
            "Customer churn",
            "Prior-period buyers without a current purchase",
            "ratio",
            ("orders",),
            "1 - retention",
            "ordered_at",
            "inactive prior customers",
            "prior customers",
            limitation="Inactivity, not permanent loss.",
        ),
        Metric(
            "customer_acquisition_cost",
            "Customer acquisition cost",
            "Marketing spend per first eligible order customer",
            "currency/customer",
            ("marketing", "orders"),
            "marketing spend / first-order customers",
            "day / ordered_at",
            "marketing spend",
            "first-order customers",
            limitation="Blended, no attribution implied.",
        ),
        Metric(
            "marketing_roi",
            "Marketing ROI",
            "Incremental profit attributable to marketing per spend",
            "ratio",
            ("marketing",),
            "incremental profit / marketing spend",
            "day",
            "incremental profit",
            "marketing spend",
            limitation="Unavailable without causal incremental profit evidence.",
            version="2.0",
        ),
        Metric(
            "stockout_rate",
            "Stockout rate",
            "Product-region-days with no opening availability",
            "ratio",
            ("inventory", "products"),
            "zero-availability rows / observed rows",
            "day",
            "stockout observations",
            "observed inventory rows",
            limitation="Missing rows are not zero inventory.",
        ),
        Metric(
            "on_time_delivery_rate",
            "On-time delivery rate",
            "Completed deliveries on or before promise",
            "ratio",
            ("logistics",),
            "on-time delivered orders / fully delivered orders",
            "delivered_at",
            "on-time delivered orders",
            "fully delivered orders",
            limitation="Pending shipments excluded and must be reported separately.",
        ),
    )
}
