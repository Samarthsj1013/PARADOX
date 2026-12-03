"""Versioned, observation-based checks using the snapshot validation contracts."""

from dataclasses import asdict, dataclass
from datetime import UTC, date, datetime
from hashlib import sha256
from time import perf_counter

from app.datasets.validation import FKS, KEYS, REQUIRED
from app.quality.business import CHECKS
from app.quality.coverage import compare_proportions, daily_coverage
from app.quality.schema import SCHEMAS
from app.quality.statistics import STATISTICS, compare_orders
from app.warehouse.metrics import FIELDS

RULESET_VERSION = "0.1.0"


@dataclass(frozen=True)
class Rule:
    id: str
    dimension: str
    description: str
    version: str = "1.0"
    datasets: tuple[str, ...] = ("synthetic",)
    required_fields: tuple[tuple[str, tuple[str, ...]], ...] = ()
    severity_policy: str = "confirmed violations are critical"
    classification: str = "confirmed_defect"
    threshold: str = "any violation"
    limitations: str = "Snapshot-wide; event and segment scope are not isolated."


RULES = (
    Rule("schema.required", "completeness", "Required fields and values are present"),
    Rule(
        "key.unique", "uniqueness", "Primary keys are non-null and unique at their declared grain"
    ),
    Rule("foreign_key.parent", "referential_integrity", "Required foreign keys have a parent"),
    Rule(
        "record.exact_duplicate",
        "uniqueness",
        "Exact duplicate records at the declared relation grain",
    ),
    Rule("key.conflict", "uniqueness", "Different observations sharing a declared primary key"),
    Rule(
        "inventory.balance", "consistency", "Opening plus replenishment less sales equals closing"
    ),
    Rule("inventory.demand", "consistency", "Requested demand equals fulfilled plus unfulfilled"),
    Rule("order.acquisition", "temporal_integrity", "Orders do not precede customer acquisition"),
    Rule(
        "uci.customer_id",
        "source_limitation",
        "Customer identifiers may be missing in UCI",
        datasets=("real_uci_online_retail_ii",),
        classification="expected_source_limitation",
        severity_policy="warning for identity-dependent metrics",
        required_fields=(("transactions", ("customer_id", "quantity")),),
    ),
)

RULES += (
    Rule(
        "schema.drift",
        "validity",
        "Observed fields match the approved source schema version",
        datasets=("synthetic", "real_uci_online_retail_ii"),
    ),
)

RULES += (
    Rule(
        "uci.required",
        "completeness",
        "Required UCI transaction fields and values are present",
        datasets=("real_uci_online_retail_ii",),
        required_fields=(
            (
                "transactions",
                ("invoice", "stock_code", "invoice_date", "quantity", "unit_price", "country"),
            ),
        ),
    ),
    Rule(
        "uci.types",
        "validity",
        "UCI quantity, price and timestamp types are compatible",
        datasets=("real_uci_online_retail_ii",),
        required_fields=(("transactions", ("quantity", "unit_price", "invoice_date")),),
    ),
    Rule(
        "uci.finite",
        "validity",
        "UCI quantities and prices are finite",
        datasets=("real_uci_online_retail_ii",),
        required_fields=(("transactions", ("quantity", "unit_price")),),
    ),
    Rule(
        "uci.negative_price",
        "source_limitation",
        "Negative-price adjustments need source-specific handling",
        datasets=("real_uci_online_retail_ii",),
        required_fields=(("transactions", ("unit_price",)),),
        classification="expected_source_limitation",
        severity_policy="warning",
    ),
)

RULES += (
    Rule("schema.types", "validity", "Known numeric and timestamp fields have compatible types"),
    Rule("numeric.finite", "validity", "Known numeric observations are finite"),
    Rule("region.domain", "validity", "Synthetic region belongs to the documented domain"),
)

RULES += (
    Rule(
        "coverage.reporting_days",
        "timeliness",
        "Expected inventory reporting days with observations",
        classification="suspicious_change",
        severity_policy="warning",
        threshold="any missing day",
    ),
)

RULES += (
    Rule(
        "statistics.payment_failure",
        "statistical",
        "Change in payment-failure frequency across equal reporting periods",
        classification="suspicious_change",
        severity_policy="warning",
        threshold="20 percentage points; at least 30 attempts in each period",
    ),
)

RULES += (
    Rule(
        "freshness.events",
        "timeliness",
        "Latest event coverage relative to an explicit or dataset reference date",
        datasets=("synthetic", "real_uci_online_retail_ii"),
        classification="suspicious_change",
        severity_policy="warning",
        threshold="more than seven days without an event",
        required_fields=(("orders", ("ordered_at",)), ("transactions", ("invoice_date",))),
    ),
)

STAT_FIELDS = {
    "statistics.missingness": ("ordered_at", "customer_id"),
    "statistics.row_count": ("ordered_at",),
    "statistics.duplicate_frequency": ("ordered_at", "order_id"),
    "statistics.category_composition": ("ordered_at", "channel"),
    "statistics.numeric_distribution": ("ordered_at", "order_discount"),
    "statistics.observation_coverage": ("ordered_at",),
}
RULES += tuple(
    Rule(
        name,
        "statistical",
        description,
        classification="suspicious_change",
        severity_policy="warning",
        threshold="20 percentage points or 50 percent rate change; at least 30 orders per period",
        required_fields=(("orders", STAT_FIELDS[name]),),
    )
    for name, description in STATISTICS.items()
)

RULES += tuple(
    Rule(
        rule_id,
        "consistency",
        rule_id.replace(".", " ").replace("_", " "),
        required_fields=tuple(
            (name, tuple(sorted(fields))) for name, fields in sorted(requirements.items())
        ),
    )
    for rule_id, _, requirements, _ in CHECKS
)


def describe_rule(rule):
    """Describe applicability without exposing SQL or evaluator information."""
    result = asdict(rule)
    dynamic = {
        "schema.drift": {
            name: sorted(fields) for tables in SCHEMAS.values() for name, fields in tables.items()
        },
        "schema.required": {
            name: sorted(set(keys + REQUIRED.get(name, []) + ["available_at"]))
            for name, keys in KEYS.items()
        },
        "key.unique": {name: list(keys) for name, keys in KEYS.items()},
        "record.exact_duplicate": {name: list(keys) for name, keys in KEYS.items()},
        "key.conflict": {name: list(keys) for name, keys in KEYS.items()},
        "foreign_key.parent": {
            child: sorted({col for c, col, _, _ in FKS if c == child}) for child, _, _, _ in FKS
        },
        "inventory.balance": {
            "inventory": ["opening_units", "replenished_units", "sold_units", "closing_units"]
        },
        "inventory.demand": {
            "inventory": ["requested_units", "fulfilled_demand_units", "unfulfilled_demand_units"]
        },
        "order.acquisition": {
            "orders": ["customer_id", "ordered_at"],
            "customers": ["customer_id", "created_at"],
        },
        "coverage.reporting_days": {"inventory": ["day"]},
        "statistics.payment_failure": {"payments": ["attempted_at", "status"]},
        "region.domain": {
            name: ["region"]
            for name in ("customers", "orders", "inventory", "marketing", "website_activity")
        },
        "numeric.finite": {
            "products": ["list_price", "unit_cost"],
            "order_items": ["quantity", "unit_price", "unit_cost", "discount"],
            "payments": ["amount"],
            "inventory": ["opening_units", "closing_units", "sold_units", "replenished_units"],
            "marketing": ["spend", "impressions"],
            "returns": ["quantity", "refund_amount"],
        },
        "schema.types": {
            "products": ["list_price", "unit_cost"],
            "order_items": ["quantity", "unit_price", "unit_cost", "discount"],
            "payments": ["amount", "attempted_at"],
            "inventory": ["opening_units", "closing_units", "sold_units", "replenished_units"],
            "marketing": ["spend"],
            "returns": ["quantity", "refund_amount", "returned_at"],
            "orders": ["ordered_at"],
            "customers": ["created_at"],
            "website_activity": ["started_at"],
            "logistics": ["shipped_at"],
        },
    }
    if rule.id == "foreign_key.parent":
        dependencies = {}
        for child, field, parent, key in FKS:
            dependencies.setdefault(child, set()).add(field)
            dependencies.setdefault(parent, set()).add(key)
        dynamic[rule.id] = {name: sorted(fields) for name, fields in dependencies.items()}
    requirements = dict(rule.required_fields) or dynamic.get(rule.id, {})
    result["required_fields"] = requirements
    result["relations"] = list(requirements)
    result["detection_method"] = (
        "descriptive period comparison"
        if rule.classification == "suspicious_change"
        else "deterministic source observation"
    )
    uci_dependencies = {
        "uci.customer_id": ["customer_retention_rate", "customer_churn_rate"],
        "uci.required": [
            "gross_sales",
            "net_revenue",
            "order_volume",
            "average_order_value",
            "customer_retention_rate",
            "customer_churn_rate",
        ],
        "uci.finite": [
            "gross_sales",
            "net_revenue",
            "order_volume",
            "average_order_value",
            "customer_retention_rate",
            "customer_churn_rate",
        ],
        "uci.types": [
            "gross_sales",
            "net_revenue",
            "order_volume",
            "average_order_value",
            "customer_retention_rate",
            "customer_churn_rate",
        ],
        "uci.negative_price": ["gross_sales", "net_revenue", "order_volume", "average_order_value"],
    }
    result["affected_metrics"] = uci_dependencies.get(
        rule.id, [metric for metric, fields in FIELDS.items() if set(fields) & set(requirements)]
    )
    return result


def assess(warehouse, *, reference_date=None, inventory_closed_before=None, metric_scope=None):
    """Inspect actual rows without mutating them or consulting evaluator metadata.

    Checks are snapshot-wide and do not prove the absence of every possible defect.
    """
    started = perf_counter()
    if metric_scope is not None and metric_scope not in FIELDS:
        raise ValueError("unknown metric scope")
    relevant_business_relations = set(FIELDS[metric_scope]) if metric_scope is not None else None
    checks = []
    c = warehouse.connection

    def record(rule, relation, affected, total, classification="confirmed_defect", detail=None):
        comparison_only = rule in {"statistics.payment_failure", "freshness.events"}
        observation_count = (
            (detail.get("reference_n", 0) + detail.get("comparison_n", 0))
            if rule == "statistics.payment_failure" and isinstance(detail, dict)
            else None
            if comparison_only
            else int(total)
        )
        checks.append(
            {
                "rule_id": rule,
                "rule_version": "1.0",
                "relation": relation,
                "status": "finding" if affected else "pass",
                "classification": classification,
                "affected_count": None if comparison_only else int(affected),
                "observation_count": observation_count,
                "affected_proportion": None
                if comparison_only
                else affected / total
                if total
                else None,
                "detail": detail,
            }
        )

    if warehouse.dataset_type == "synthetic":
        for relation, keys in KEYS.items():
            columns = warehouse.columns[relation]
            required = set(keys + REQUIRED.get(relation, []) + ["available_at"])
            missing = sorted(required - columns)
            total = c.execute(f"SELECT count(*) FROM stg_{relation}").fetchone()[0]
            if missing:
                checks.append(
                    {
                        "rule_id": "schema.required",
                        "rule_version": "1.0",
                        "relation": relation,
                        "status": "finding",
                        "classification": "confirmed_defect",
                        "affected_count": None,
                        "observation_count": total,
                        "affected_proportion": None,
                        "detail": {"missing_fields": missing},
                    }
                )
                if set(keys) - columns:
                    checks.append(
                        {
                            "rule_id": "key.unique",
                            "rule_version": "1.0",
                            "relation": relation,
                            "status": "unavailable",
                            "classification": "unavailable",
                            "detail": "key field missing",
                        }
                    )
                    continue
            else:
                nulls = " OR ".join(f'"{column}" IS NULL' for column in sorted(required))
                count = c.execute(f"SELECT count(*) FROM stg_{relation} WHERE {nulls}").fetchone()[
                    0
                ]
                record("schema.required", relation, count, total)
            key_sql = ", ".join(f'"{key}"' for key in keys)
            duplicates = c.execute(
                f"SELECT coalesce(sum(n-1),0) FROM (SELECT count(*) n FROM stg_{relation} "
                f"GROUP BY {key_sql} HAVING count(*) > 1)"
            ).fetchone()[0]
            record("key.unique", relation, duplicates, total)
            exact = conflict = 0
            if duplicates:
                join = " AND ".join(f't."{key}" IS NOT DISTINCT FROM k."{key}"' for key in keys)
                exact, conflict = c.execute(
                    f"WITH k AS (SELECT {key_sql} FROM stg_{relation} GROUP BY {key_sql} HAVING count(*) > 1), "
                    f"r AS (SELECT t.* FROM stg_{relation} t JOIN k ON {join}), "
                    f"d AS (SELECT DISTINCT * FROM r) "
                    f"SELECT (SELECT count(*) FROM r) - (SELECT count(*) FROM d), "
                    f"coalesce((SELECT sum(n - 1) FROM (SELECT count(*) n FROM d GROUP BY {key_sql} HAVING count(*) > 1)), 0)"
                ).fetchone()
            record("record.exact_duplicate", relation, exact, total)
            record("key.conflict", relation, conflict, total)
        numeric_fields = {
            "products": ("list_price", "unit_cost"),
            "order_items": ("quantity", "unit_price", "unit_cost", "discount"),
            "payments": ("amount",),
            "inventory": ("opening_units", "closing_units", "sold_units", "replenished_units"),
            "marketing": ("spend", "impressions"),
            "returns": ("quantity", "refund_amount"),
        }
        timestamp_fields = {
            "orders": ("ordered_at",),
            "customers": ("created_at",),
            "payments": ("attempted_at",),
            "website_activity": ("started_at",),
            "logistics": ("shipped_at",),
            "returns": ("returned_at",),
        }
        invalid_by_relation = {}
        for relation in sorted(set(numeric_fields) | set(timestamp_fields)):
            if relation not in warehouse.columns:
                continue
            types = {
                row[0]: row[1].upper() for row in c.execute(f"DESCRIBE stg_{relation}").fetchall()
            }
            invalid = []
            for field in numeric_fields.get(relation, ()):
                if field in types and not any(
                    t in types[field]
                    for t in ("INT", "DECIMAL", "DOUBLE", "FLOAT", "REAL", "HUGEINT")
                ):
                    invalid.append(field)
            for field in (*timestamp_fields.get(relation, ()), "available_at"):
                if field in types and "TIMESTAMP" not in types[field]:
                    invalid.append(field)
            invalid_by_relation[relation] = set(invalid)
            record(
                "schema.types",
                relation,
                int(bool(invalid)),
                1,
                detail={"invalid_fields": invalid, "grain": "relation schema"},
            )
        for relation, fields in numeric_fields.items():
            if relation not in warehouse.columns:
                continue
            available = [field for field in fields if field in warehouse.columns[relation]]
            if not available or invalid_by_relation.get(relation, set()).intersection(available):
                checks.append(
                    {
                        "rule_id": "numeric.finite",
                        "rule_version": "1.0",
                        "relation": relation,
                        "status": "unavailable",
                        "classification": "unavailable",
                        "detail": "numeric fields missing or invalid",
                    }
                )
                continue
            predicate = " OR ".join(
                f'("{field}" IS NOT NULL AND NOT isfinite(try_cast("{field}" AS DOUBLE)))'
                for field in available
            )
            total, bad = c.execute(
                f"SELECT count(*), count(*) FILTER (WHERE {predicate}) FROM stg_{relation}"
            ).fetchone()
            record("numeric.finite", relation, bad, total, detail={"fields": available})
        for relation in ("customers", "orders", "inventory", "marketing", "website_activity"):
            if "region" not in warehouse.columns.get(relation, set()):
                checks.append(
                    {
                        "rule_id": "region.domain",
                        "rule_version": "1.0",
                        "relation": relation,
                        "status": "unavailable",
                        "classification": "unavailable",
                        "detail": "region field unavailable",
                    }
                )
                continue
            total, bad = c.execute(
                f"SELECT count(*), count(*) FILTER (WHERE region NOT IN ('North','South','East','West')) FROM stg_{relation}"
            ).fetchone()
            record("region.domain", relation, bad, total)
        for child, column, parent, key in FKS:
            if column not in warehouse.columns[child] or key not in warehouse.columns[parent]:
                checks.append(
                    {
                        "rule_id": "foreign_key.parent",
                        "rule_version": "1.0",
                        "relation": child,
                        "status": "unavailable",
                        "classification": "unavailable",
                        "detail": "required field missing",
                    }
                )
                continue
            total, bad = c.execute(
                f'SELECT count(*), count(*) FILTER (WHERE p."{key}" IS NULL) '
                f'FROM stg_{child} c LEFT JOIN (SELECT DISTINCT "{key}" FROM stg_{parent}) p '
                f'ON c."{column}" = p."{key}"'
            ).fetchone()
            record(
                "foreign_key.parent", child, bad, total, detail={"field": column, "parent": parent}
            )
        if {
            "closing_units",
            "opening_units",
            "replenished_units",
            "sold_units",
        } <= warehouse.columns["inventory"] and not (
            invalid_by_relation.get("inventory", set())
            & {"closing_units", "opening_units", "replenished_units", "sold_units"}
        ):
            total, bad = c.execute("""SELECT count(*), count(*) FILTER (WHERE
                closing_units <> opening_units + replenished_units - sold_units OR closing_units < 0)
                FROM stg_inventory""").fetchone()
            record("inventory.balance", "inventory", bad, total)
        else:
            checks.append(
                {
                    "rule_id": "inventory.balance",
                    "rule_version": "1.0",
                    "relation": "inventory",
                    "status": "unavailable",
                    "classification": "unavailable",
                    "detail": "balance fields missing",
                }
            )
        demand = {"requested_units", "fulfilled_demand_units", "unfulfilled_demand_units"}
        if demand <= warehouse.columns["inventory"]:
            total, bad = c.execute("""SELECT count(*), count(*) FILTER (WHERE
                requested_units <> fulfilled_demand_units + unfulfilled_demand_units)
                FROM stg_inventory""").fetchone()
            record("inventory.demand", "inventory", bad, total)
        else:
            checks.append(
                {
                    "rule_id": "inventory.demand",
                    "rule_version": "1.0",
                    "relation": "inventory",
                    "status": "unavailable",
                    "classification": "unavailable",
                    "detail": "demand fields unavailable",
                }
            )
        if (
            not invalid_by_relation.get("orders", set()).intersection({"ordered_at"})
            and not invalid_by_relation.get("customers", set()).intersection({"created_at"})
            and {"ordered_at", "customer_id"} <= warehouse.columns["orders"]
            and {
                "created_at",
                "customer_id",
            }
            <= warehouse.columns["customers"]
        ):
            total, bad = (
                c.execute("""SELECT count(*), count(*) FILTER (WHERE o.ordered_at < c.created_at)
                FROM stg_orders o JOIN stg_customers c USING (customer_id)""").fetchone()
            )
            record("order.acquisition", "orders", bad, total)
        else:
            checks.append(
                {
                    "rule_id": "order.acquisition",
                    "rule_version": "1.0",
                    "relation": "orders",
                    "status": "unavailable",
                    "classification": "unavailable",
                    "detail": "chronology fields missing",
                }
            )
        start, end = (
            warehouse.manifest.get("date_start"),
            warehouse.manifest.get("date_end_exclusive"),
        )
        if start and end and "day" in warehouse.columns.get("inventory", set()):
            observed = [
                row[0]
                for row in c.execute(
                    "SELECT DISTINCT day FROM stg_inventory WHERE day IS NOT NULL"
                ).fetchall()
            ]
            coverage = daily_coverage(observed, date.fromisoformat(start), date.fromisoformat(end))
            record(
                "coverage.reporting_days",
                "inventory",
                len(coverage["missing_days"]),
                coverage["expected_days"],
                "suspicious_change",
                coverage,
            )
        else:
            checks.append(
                {
                    "rule_id": "coverage.reporting_days",
                    "rule_version": "1.0",
                    "relation": "inventory",
                    "status": "unavailable",
                    "classification": "unavailable",
                    "detail": "Expected reporting window or inventory day unavailable",
                }
            )
        if (
            start
            and end
            and "attempted_at" not in invalid_by_relation.get("payments", set())
            and {"attempted_at", "status"} <= warehouse.columns.get("payments", set())
        ):
            start_date, end_date = date.fromisoformat(start), date.fromisoformat(end)
            midpoint = start_date + (end_date - start_date) // 2
            counts = c.execute(
                """SELECT count(*) FILTER (WHERE attempted_at >= ? AND attempted_at < ?),
                count(*) FILTER (WHERE attempted_at >= ? AND attempted_at < ? AND status = 'failed'),
                count(*) FILTER (WHERE attempted_at >= ? AND attempted_at < ?),
                count(*) FILTER (WHERE attempted_at >= ? AND attempted_at < ? AND status = 'failed') FROM stg_payments""",
                [
                    start_date,
                    midpoint,
                    start_date,
                    midpoint,
                    midpoint,
                    end_date,
                    midpoint,
                    end_date,
                ],
            ).fetchone()
            ref_n, ref_bad, cmp_n, cmp_bad = counts
            comparison = compare_proportions(ref_bad, ref_n, cmp_bad, cmp_n)
            comparison.update(
                reference_start=start, comparison_start=midpoint.isoformat(), end_exclusive=end
            )
            if comparison["status"] == "unavailable":
                checks.append(
                    {
                        "rule_id": "statistics.payment_failure",
                        "rule_version": "1.0",
                        "relation": "payments",
                        "status": "unavailable",
                        "classification": "unavailable",
                        "detail": comparison,
                    }
                )
            else:
                record(
                    "statistics.payment_failure",
                    "payments",
                    int(comparison["status"] == "suspicious_change"),
                    1,
                    "suspicious_change",
                    comparison,
                )
        else:
            checks.append(
                {
                    "rule_id": "statistics.payment_failure",
                    "rule_version": "1.0",
                    "relation": "payments",
                    "status": "unavailable",
                    "classification": "unavailable",
                    "detail": "Reporting window or payment fields unavailable",
                }
            )
        if start and end:
            statistical_checks = compare_orders(
                c, warehouse.columns.get("orders", set()), start, end
            )
        else:
            statistical_checks = [
                {
                    "rule_id": name,
                    "status": "unavailable",
                    "detail": "Dataset reporting window unavailable",
                }
                for name in STATISTICS
            ]
        for statistical in statistical_checks:
            status = statistical["status"]
            detail = statistical["detail"]
            checks.append(
                {
                    "rule_id": statistical["rule_id"],
                    "rule_version": "1.0",
                    "relation": "orders",
                    "status": "finding" if status == "suspicious_change" else status,
                    "classification": "unavailable"
                    if status == "unavailable"
                    else "suspicious_change",
                    "affected_count": None,
                    "observation_count": (
                        detail.get("reference_n", 0) + detail.get("comparison_n", 0)
                    )
                    if isinstance(detail, dict)
                    else None,
                    "affected_proportion": None,
                    "detail": detail,
                }
            )
        for rule, relation, requirements, sql in CHECKS:
            if (
                relevant_business_relations is not None
                and relation not in relevant_business_relations
            ):
                continue
            absent = {
                name: sorted(fields - warehouse.columns.get(name, set()))
                for name, fields in requirements.items()
                if fields - warehouse.columns.get(name, set())
            }
            invalid_dependencies = {
                name: sorted(fields & invalid_by_relation.get(name, set()))
                for name, fields in requirements.items()
                if fields & invalid_by_relation.get(name, set())
            }
            if absent or invalid_dependencies:
                checks.append(
                    {
                        "rule_id": rule,
                        "rule_version": "1.0",
                        "relation": relation,
                        "status": "unavailable",
                        "classification": "unavailable",
                        "detail": {
                            "missing_fields": absent,
                            "invalid_fields": invalid_dependencies,
                        },
                    }
                )
                continue
            parameters = []
            deferred = 0
            if inventory_closed_before is not None and rule == "inventory.order_stock":
                # Daily inventory is reported after the day closes. Check prior days
                # and report current-day order lines as not yet evaluable.
                day = inventory_closed_before.isoformat()
                # Missing supporting inventory may be late, not a proven zero-stock sale.
                sql = sql.replace(
                    "s.available_units IS NULL OR s.available_units = 0",
                    "s.available_units = 0",
                )
                sql += " WHERE CAST(timezone('Asia/Kolkata',o.ordered_at) AS DATE) < ?"
                parameters = [day]
                deferred = c.execute(
                    """SELECT count(*) FROM stg_orders o JOIN stg_order_items l USING(order_id)
                    WHERE CAST(timezone('Asia/Kolkata',o.ordered_at) AS DATE) >= ?""",
                    [day],
                ).fetchone()[0]
                deferred += c.execute(
                    """SELECT count(*) FROM stg_orders o JOIN stg_order_items l USING(order_id)
                    LEFT JOIN stg_inventory s ON s.product_id=l.product_id AND s.region=o.region
                    AND s.day=CAST(timezone('Asia/Kolkata',o.ordered_at) AS DATE)
                    WHERE CAST(timezone('Asia/Kolkata',o.ordered_at) AS DATE) < ?
                    AND s.available_units IS NULL""",
                    [day],
                ).fetchone()[0]
            elif inventory_closed_before is not None and rule == "inventory.demand_reconciliation":
                if (
                    not {"day", "product_id", "region"} <= warehouse.columns.get("inventory", set())
                    or "started_at" not in warehouse.columns.get("website_activity", set())
                    or not {"product_id", "available_at"}
                    <= warehouse.columns.get("products", set())
                ):
                    checks.append(
                        {
                            "rule_id": rule,
                            "rule_version": "1.0",
                            "relation": relation,
                            "status": "unavailable",
                            "classification": "unavailable",
                            "detail": "Inventory or session time is unavailable for maturity checks.",
                        }
                    )
                    continue
                day = inventory_closed_before.isoformat()
                coverage = c.execute(
                    """WITH days AS (
                        SELECT DISTINCT CAST(timezone('Asia/Kolkata',started_at) AS DATE) AS day
                        FROM stg_website_activity
                        WHERE CAST(timezone('Asia/Kolkata',started_at) AS DATE) < ?
                    ), expected AS (
                        SELECT d.day, count(DISTINCT p.product_id) * 4 AS n FROM days d
                        LEFT JOIN stg_products p
                        ON CAST(timezone('Asia/Kolkata',p.available_at) AS DATE) <= d.day
                        GROUP BY d.day
                    ), actual AS (
                        SELECT i.day, count(DISTINCT (i.product_id,i.region)) AS n
                        FROM stg_inventory i JOIN stg_products p USING(product_id)
                        WHERE i.region IN ('North','South','East','West')
                        AND CAST(timezone('Asia/Kolkata',p.available_at) AS DATE) <= i.day
                        GROUP BY i.day
                    ) SELECT e.day, e.n, coalesce(a.n,0) FROM expected e
                    LEFT JOIN actual a USING(day) ORDER BY e.day""",
                    [day],
                ).fetchall()
                complete_days = [
                    observed_day
                    for observed_day, expected, actual in coverage
                    if expected > 0 and actual >= expected
                ]
                missing_days = sum(
                    1 for _, expected, actual in coverage if expected == 0 or actual < expected
                )
                sql = sql.replace(
                    "FROM stg_inventory) i",
                    "FROM stg_inventory WHERE day IN (SELECT unnest(?::DATE[]))) i",
                )
                sql = sql.replace(
                    "FROM stg_website_activity) s",
                    "FROM stg_website_activity WHERE CAST(timezone('Asia/Kolkata',started_at) AS DATE) IN (SELECT unnest(?::DATE[]))) s",
                )
                parameters = [complete_days, complete_days]
                deferred = (
                    c.execute(
                        """SELECT count(*) FROM stg_website_activity
                    WHERE CAST(timezone('Asia/Kolkata',started_at) AS DATE) >= ?""",
                        [day],
                    ).fetchone()[0]
                    + missing_days
                )
            total, bad = c.execute(sql, parameters).fetchone()
            record(rule, relation, bad, total)
            if deferred:
                checks.append(
                    {
                        "rule_id": rule,
                        "rule_version": "1.0",
                        "relation": relation,
                        "status": "unavailable",
                        "classification": "unavailable",
                        "detail": f"{deferred} observations await required inventory reporting.",
                    }
                )
    else:
        required = {"customer_id", "quantity"}
        missing_fields = sorted(required - warehouse.columns.get("transactions", set()))
        if missing_fields:
            checks.append(
                {
                    "rule_id": "uci.customer_id",
                    "rule_version": "1.0",
                    "relation": "transactions",
                    "status": "unavailable",
                    "classification": "unavailable",
                    "detail": {"missing_fields": missing_fields},
                }
            )
        else:
            total, missing, negative = c.execute("""SELECT count(*),
                count(*) FILTER (WHERE customer_id IS NULL),
                count(*) FILTER (WHERE quantity < 0) FROM stg_transactions""").fetchone()
            record(
                "uci.customer_id",
                "transactions",
                missing,
                total,
                "expected_source_limitation",
                {"negative_quantity_rows": negative, "timezone": "unspecified"},
            )
        required_uci = {
            "invoice",
            "stock_code",
            "invoice_date",
            "quantity",
            "unit_price",
            "country",
        }
        missing_uci = sorted(required_uci - warehouse.columns.get("transactions", set()))
        if missing_uci:
            checks.append(
                {
                    "rule_id": "uci.required",
                    "rule_version": "1.0",
                    "relation": "transactions",
                    "status": "finding",
                    "classification": "confirmed_defect",
                    "affected_count": None,
                    "observation_count": None,
                    "affected_proportion": None,
                    "detail": {"missing_fields": missing_uci},
                }
            )
        else:
            predicate = " OR ".join(f'"{field}" IS NULL' for field in sorted(required_uci))
            total, bad = c.execute(
                f"SELECT count(*), count(*) FILTER (WHERE {predicate}) FROM stg_transactions"
            ).fetchone()
            record("uci.required", "transactions", bad, total)
        typed = {"quantity", "unit_price", "invoice_date"}
        if typed <= warehouse.columns.get("transactions", set()):
            types = {
                row[0]: row[1].upper() for row in c.execute("DESCRIBE stg_transactions").fetchall()
            }
            bad_fields = [
                field
                for field in ("quantity", "unit_price")
                if not any(t in types[field] for t in ("INT", "DECIMAL", "DOUBLE", "FLOAT", "REAL"))
            ]
            if "TIMESTAMP" not in types["invoice_date"]:
                bad_fields.append("invoice_date")
            for field in ("invoice", "stock_code", "country"):
                if field in types and "VARCHAR" not in types[field]:
                    bad_fields.append(field)
            record(
                "uci.types",
                "transactions",
                int(bool(bad_fields)),
                1,
                detail={"invalid_fields": bad_fields, "grain": "relation schema"},
            )
        else:
            checks.append(
                {
                    "rule_id": "uci.types",
                    "rule_version": "1.0",
                    "relation": "transactions",
                    "status": "unavailable",
                    "classification": "unavailable",
                    "detail": "required type fields unavailable",
                }
            )
        if {"quantity", "unit_price"} <= warehouse.columns.get("transactions", set()):
            total, bad = c.execute("""SELECT count(*), count(*) FILTER (WHERE
                (quantity IS NOT NULL AND NOT isfinite(try_cast(quantity AS DOUBLE))) OR
                (unit_price IS NOT NULL AND NOT isfinite(try_cast(unit_price AS DOUBLE))))
                FROM stg_transactions""").fetchone()
            record("uci.finite", "transactions", bad, total)
        else:
            checks.append(
                {
                    "rule_id": "uci.finite",
                    "rule_version": "1.0",
                    "relation": "transactions",
                    "status": "unavailable",
                    "classification": "unavailable",
                    "detail": "numeric fields unavailable",
                }
            )
        if "unit_price" in warehouse.columns.get("transactions", set()):
            total, negative_prices = c.execute(
                "SELECT count(*), count(*) FILTER (WHERE try_cast(unit_price AS DOUBLE) < 0) FROM stg_transactions"
            ).fetchone()
            record(
                "uci.negative_price",
                "transactions",
                negative_prices,
                total,
                "expected_source_limitation",
                {"semantics": "Adjustment rows are not ordinary positive-price sales."},
            )
        else:
            checks.append(
                {
                    "rule_id": "uci.negative_price",
                    "rule_version": "1.0",
                    "relation": "transactions",
                    "status": "unavailable",
                    "classification": "unavailable",
                    "detail": "unit price unavailable",
                }
            )
    event_relation = "orders" if warehouse.dataset_type == "synthetic" else "transactions"
    event_field = "ordered_at" if warehouse.dataset_type == "synthetic" else "invoice_date"
    window_end = warehouse.manifest.get("date_end_exclusive")
    reference = reference_date or (date.fromisoformat(window_end) if window_end else None)
    if event_field in warehouse.columns.get(event_relation, set()):
        query = f"SELECT max(try_cast({event_field} AS TIMESTAMP)) FROM stg_{event_relation}"
        parameters = []
        if reference is not None:
            comparator = "<=" if reference_date else "<"
            query += f" WHERE try_cast({event_field} AS DATE) {comparator} ?"
            parameters.append(reference)
        last_event = c.execute(query, parameters).fetchone()[0]
        last_day = last_event.date() if last_event else None
        detail = {
            "last_observed_event": last_event.isoformat() if last_event else None,
            "reference_date": reference.isoformat() if reference else None,
            "reference_kind": "explicit"
            if reference_date
            else "dataset_end_exclusive"
            if reference
            else "unavailable",
            "ingestion_delay": "unavailable: snapshot ingestion time is not a per-observation arrival time",
            "limitation": "Sparse activity may be legitimate; source timestamps may lack a timezone.",
        }
        if warehouse.dataset_type == "synthetic" and "available_at" in warehouse.columns.get(
            event_relation, set()
        ):
            lag_query = f"SELECT max(date_diff('second', try_cast({event_field} AS TIMESTAMP), try_cast(available_at AS TIMESTAMP))) FROM stg_{event_relation}"
            detail["maximum_observation_availability_lag_seconds"] = c.execute(
                lag_query
            ).fetchone()[0]
            detail["ingestion_delay"] = (
                "unavailable: available_at denotes observation availability, not ingestion"
            )
        if reference is None or last_day is None:
            checks.append(
                {
                    "rule_id": "freshness.events",
                    "rule_version": "1.0",
                    "relation": event_relation,
                    "status": "unavailable",
                    "classification": "unavailable",
                    "detail": detail,
                }
            )
        else:
            gap = (reference - last_day).days
            detail["gap_days"] = gap
            record("freshness.events", event_relation, int(gap > 7), 1, "suspicious_change", detail)
    else:
        checks.append(
            {
                "rule_id": "freshness.events",
                "rule_version": "1.0",
                "relation": event_relation,
                "status": "unavailable",
                "classification": "unavailable",
                "detail": "event timestamp unavailable",
            }
        )
    expected_schema = SCHEMAS.get(
        (warehouse.dataset_type, str(warehouse.manifest.get("schema_version", "")))
    )
    for relation, observed_fields in warehouse.columns.items():
        expected_fields = expected_schema.get(relation) if expected_schema else None
        if expected_fields is None:
            checks.append(
                {
                    "rule_id": "schema.drift",
                    "rule_version": "1.0",
                    "relation": relation,
                    "status": "unavailable",
                    "classification": "unavailable",
                    "detail": "No approved comparison schema for this version",
                }
            )
            continue
        absent = sorted(expected_fields - observed_fields)
        extra = sorted(observed_fields - expected_fields)
        checks.append(
            {
                "rule_id": "schema.drift",
                "rule_version": "1.0",
                "relation": relation,
                "status": "finding" if absent or extra else "pass",
                "classification": "confirmed_defect" if absent else "suspicious_change",
                "affected_count": None,
                "observation_count": None,
                "affected_proportion": None,
                "detail": {
                    "missing_fields": absent,
                    "unexpected_fields": extra,
                    "schema_version": warehouse.manifest.get("schema_version"),
                },
            }
        )
    definitions = {rule.id: rule for rule in RULES}
    descriptions = {rule.id: describe_rule(rule) for rule in RULES}
    evaluated_at = datetime.now(UTC).isoformat()
    dimensions = {}
    for index, check in enumerate(checks):
        rule = definitions[check["rule_id"]]
        identity = f"{warehouse.snapshot}:{check['rule_id']}:{check['relation']}:{index}"
        check.update(
            finding_id=sha256(identity.encode()).hexdigest()[:24],
            dataset_id=warehouse.snapshot,
            dataset_version=warehouse.manifest["dataset_version"],
            dimension=rule.dimension,
            severity=(
                "critical"
                if check["status"] == "finding" and check["classification"] == "confirmed_defect"
                else "warning"
                if check["status"] == "finding"
                else "info"
            ),
            affected_fields=descriptions[rule.id]["required_fields"].get(check["relation"], ()),
            observation_window={
                "start": warehouse.manifest.get("date_start"),
                "end_exclusive": warehouse.manifest.get("date_end_exclusive"),
            },
            segment=None,
            evidence_summary=(
                f"{check.get('affected_count')} of {check.get('observation_count')} evaluated observations affected"
                if check.get("affected_count") is not None
                else "Affected observation count is not available"
            ),
            observed_condition=check.get("detail"),
            examples=[],
            provenance={
                "dataset_id": warehouse.snapshot,
                "dataset_version": warehouse.manifest["dataset_version"],
                "relation_checksum": warehouse.manifest.get("tables", {})
                .get(check["relation"], {})
                .get("sha256"),
                "rule_set_version": RULESET_VERSION,
                "template_id": rule.id + ":" + rule.version,
                "evaluated_at": evaluated_at,
                "source_checksums": {
                    name: warehouse.manifest.get("tables", {}).get(name, {}).get("sha256")
                    for name in descriptions[rule.id]["relations"]
                },
                "threshold": rule.threshold,
                "reference_date": reference_date.isoformat() if reference_date else None,
            },
            potentially_affected_metrics=(
                describe_rule(definitions["uci.required"])["affected_metrics"]
                if warehouse.dataset_type == "real_uci_online_retail_ii"
                and rule.id == "schema.drift"
                else describe_rule(rule)["affected_metrics"]
                if rule.id.startswith("uci.")
                else [metric for metric, fields in FIELDS.items() if check["relation"] in fields]
            ),
            expected_condition=rule.description,
            recommendation=(
                "Review the source observations before relying on affected metrics."
                if check["status"] == "finding"
                else "No corrective action suggested by this check."
            ),
            limitations=rule.limitations,
        )
        dimension = dimensions.setdefault(
            rule.dimension, {"passed": 0, "findings": 0, "unavailable": 0}
        )
        dimension[
            {"pass": "passed", "finding": "findings", "unavailable": "unavailable"}[check["status"]]
        ] += 1
    summary = {
        "dimensions": dimensions,
        "critical_findings": sum(
            check["status"] == "finding" and check["classification"] == "confirmed_defect"
            for check in checks
        ),
        "method": "Counts of evaluated checks, not a probability or a deduplicated count of affected rows.",
    }
    return {
        "dataset_id": warehouse.snapshot,
        "dataset_version": warehouse.manifest["dataset_version"],
        "parameters": {"reference_date": reference_date.isoformat() if reference_date else None},
        "observation_window": {
            "start": warehouse.manifest.get("date_start"),
            "end_exclusive": warehouse.manifest.get("date_end_exclusive"),
        },
        "rule_set_version": RULESET_VERSION,
        "evaluated_at": evaluated_at,
        "duration_ms": round((perf_counter() - started) * 1000, 2),
        "checks": checks,
        "evaluated_relations": sorted({check["relation"] for check in checks}),
        "applied_thresholds": {
            rule.id: rule.threshold
            for rule in RULES
            if any(check["rule_id"] == rule.id for check in checks)
        },
        "summary": summary,
        "limitations": [
            "Checks are snapshot-wide and not exhaustive; segment and event-window attribution are not established."
        ],
    }
