from types import SimpleNamespace

import duckdb

from app.quality import rules


def test_uci_missing_identifiers_are_source_limitations():
    connection = duckdb.connect()
    connection.execute("CREATE TABLE stg_transactions(customer_id VARCHAR, quantity INTEGER)")
    connection.execute("INSERT INTO stg_transactions VALUES ('a', 1), (NULL, -2), ('a', 3)")
    warehouse = SimpleNamespace(
        connection=connection,
        dataset_type="real_uci_online_retail_ii",
        columns={"transactions": {"customer_id", "quantity"}},
        snapshot="fixture",
        manifest={"dataset_version": "1"},
    )
    finding = rules.assess(warehouse)["checks"][0]
    assert finding["classification"] == "expected_source_limitation"
    assert finding["affected_count"] == 1
    assert finding["observation_count"] == 3
    assert finding["detail"]["negative_quantity_rows"] == 1
    connection.close()


def test_duplicate_keys_and_inventory_defects_are_measured(monkeypatch):
    connection = duckdb.connect()
    connection.execute(
        "CREATE TABLE stg_customers(customer_id INTEGER, created_at TIMESTAMP, available_at TIMESTAMP)"
    )
    connection.execute("INSERT INTO stg_customers VALUES (1, '2024-01-02', '2024-01-02')")
    connection.execute(
        "CREATE TABLE stg_orders(order_id INTEGER, customer_id INTEGER, ordered_at TIMESTAMP, available_at TIMESTAMP)"
    )
    connection.execute(
        "INSERT INTO stg_orders VALUES (1, 1, '2024-01-01', '2024-01-01'), (1, 1, '2024-01-01', '2024-01-01'), (2, 99, '2024-01-03', '2024-01-03')"
    )
    connection.execute(
        "CREATE TABLE stg_inventory(opening_units INTEGER, replenished_units INTEGER, sold_units INTEGER, closing_units INTEGER, requested_units INTEGER, fulfilled_demand_units INTEGER, unfulfilled_demand_units INTEGER)"
    )
    connection.execute("INSERT INTO stg_inventory VALUES (5, 1, 2, 5, 3, 1, 1)")
    monkeypatch.setattr(rules, "KEYS", {"customers": ["customer_id"], "orders": ["order_id"]})
    monkeypatch.setattr(
        rules, "REQUIRED", {"customers": ["created_at"], "orders": ["customer_id", "ordered_at"]}
    )
    monkeypatch.setattr(rules, "FKS", [("orders", "customer_id", "customers", "customer_id")])
    columns = {
        name: {row[1] for row in connection.execute(f"PRAGMA table_info('stg_{name}')").fetchall()}
        for name in ("customers", "orders", "inventory")
    }
    warehouse = SimpleNamespace(
        connection=connection,
        dataset_type="synthetic",
        snapshot="fixture",
        manifest={"dataset_version": "1"},
        columns=columns,
    )
    checks = rules.assess(warehouse)["checks"]
    by_rule = {(item["rule_id"], item["relation"]): item for item in checks}
    assert by_rule[("key.unique", "orders")]["affected_count"] == 1
    assert by_rule[("record.exact_duplicate", "orders")]["affected_count"] == 1
    assert by_rule[("key.conflict", "orders")]["affected_count"] == 0
    connection.execute("INSERT INTO stg_orders VALUES (1, 1, '2024-01-03', '2024-01-03')")
    conflict_checks = rules.assess(warehouse)["checks"]
    conflict = next(
        x for x in conflict_checks if x["rule_id"] == "key.conflict" and x["relation"] == "orders"
    )
    assert conflict["affected_count"] == 1
    assert by_rule[("foreign_key.parent", "orders")]["affected_count"] == 1
    assert by_rule[("inventory.balance", "inventory")]["affected_count"] == 1
    assert by_rule[("inventory.demand", "inventory")]["affected_count"] == 1
    assert by_rule[("order.acquisition", "orders")]["affected_count"] == 2
    connection.close()


def test_missing_fields_are_findings_not_exceptions(monkeypatch):
    connection = duckdb.connect()
    connection.execute("CREATE TABLE stg_customers(customer_id INTEGER, available_at TIMESTAMP)")
    connection.execute("INSERT INTO stg_customers VALUES (1, '2024-01-01')")
    connection.execute("CREATE TABLE stg_orders(order_id INTEGER, available_at TIMESTAMP)")
    connection.execute("INSERT INTO stg_orders VALUES (1, '2024-01-01')")
    connection.execute("CREATE TABLE stg_inventory(opening_units INTEGER)")
    connection.execute("INSERT INTO stg_inventory VALUES (1)")
    monkeypatch.setattr(rules, "KEYS", {"customers": ["customer_id"], "orders": ["order_id"]})
    monkeypatch.setattr(
        rules, "REQUIRED", {"customers": ["created_at"], "orders": ["customer_id", "ordered_at"]}
    )
    monkeypatch.setattr(rules, "FKS", [("orders", "customer_id", "customers", "customer_id")])
    columns = {
        name: {row[1] for row in connection.execute(f"PRAGMA table_info('stg_{name}')").fetchall()}
        for name in ("customers", "orders", "inventory")
    }
    warehouse = SimpleNamespace(
        connection=connection,
        dataset_type="synthetic",
        snapshot="fixture",
        manifest={"dataset_version": "1"},
        columns=columns,
    )
    checks = rules.assess(warehouse)["checks"]
    missing = next(
        x for x in checks if x["rule_id"] == "schema.required" and x["relation"] == "orders"
    )
    assert missing["classification"] == "confirmed_defect"
    assert missing["detail"]["missing_fields"] == ["customer_id", "ordered_at"]
    assert missing["affected_count"] is None
    assert next(x for x in checks if x["rule_id"] == "inventory.balance")["status"] == "unavailable"
    assert next(x for x in checks if x["rule_id"] == "order.acquisition")["status"] == "unavailable"
    connection.close()


def test_business_rules_detect_independent_defects():
    from app.quality.business import CHECKS

    connection = duckdb.connect()
    connection.execute(
        "CREATE TABLE stg_order_items(order_id VARCHAR, line_no INTEGER, quantity INTEGER, unit_price DOUBLE, unit_cost DOUBLE, discount DOUBLE)"
    )
    connection.execute("INSERT INTO stg_order_items VALUES ('a',1,2,10,4,0), ('b',1,-1,10,4,0)")
    connection.execute("CREATE TABLE stg_payments(order_id VARCHAR, amount DOUBLE, status VARCHAR)")
    connection.execute(
        "INSERT INTO stg_payments VALUES ('a',19,'success'), ('a',20,'failed'), ('b',-1,'invalid')"
    )
    connection.execute(
        "CREATE TABLE stg_orders(order_id VARCHAR, status VARCHAR, ordered_at TIMESTAMP)"
    )
    connection.execute(
        "INSERT INTO stg_orders VALUES ('a','completed','2024-01-02'), ('b','wrong','2024-01-02')"
    )
    connection.execute(
        "CREATE TABLE stg_returns(order_id VARCHAR, line_no INTEGER, quantity INTEGER, refund_amount DOUBLE)"
    )
    connection.execute("INSERT INTO stg_returns VALUES ('a',1,1,15), ('missing',1,1,1)")
    connection.execute(
        "CREATE TABLE stg_website_activity(converted_order_id VARCHAR, started_at TIMESTAMP)"
    )
    connection.execute(
        "INSERT INTO stg_website_activity VALUES ('a','2024-01-03'), ('missing','2024-01-01')"
    )
    connection.execute("CREATE TABLE stg_logistics(shipped_at TIMESTAMP, delivered_at TIMESTAMP)")
    connection.execute("INSERT INTO stg_logistics VALUES ('2024-01-02','2024-01-01')")
    original = {
        "items.validity",
        "payments.validity",
        "orders.status",
        "payments.reconciliation",
        "payments.outcome",
        "returns.reconciliation",
        "session.order",
        "shipment.chronology",
    }
    results = {
        name: connection.execute(sql).fetchone() for name, _, _, sql in CHECKS if name in original
    }
    assert results["items.validity"] == (2, 1)
    assert results["payments.validity"] == (3, 1)
    assert results["orders.status"] == (2, 1)
    assert results["payments.reconciliation"] == (3, 2)
    assert results["payments.outcome"] == (2, 0)
    assert results["returns.reconciliation"] == (2, 2)
    assert results["session.order"] == (2, 2)
    assert results["shipment.chronology"] == (1, 1)
    connection.close()


def test_metric_gates_are_scoped_and_conservative():
    from app.quality.reliability import metric_gate

    report = {
        "dataset_id": "fixture",
        "rule_set_version": "0.1",
        "evaluated_at": "now",
        "limitations": ["incomplete coverage"],
        "checks": [
            {
                "rule_id": "shipment.chronology",
                "relation": "logistics",
                "status": "finding",
                "classification": "confirmed_defect",
            },
            {
                "rule_id": "uci.customer_id",
                "relation": "transactions",
                "status": "finding",
                "classification": "expected_source_limitation",
            },
        ],
    }
    assert metric_gate(report, "on_time_delivery_rate", "synthetic")["status"] == "BLOCKED"
    assert metric_gate(report, "gross_sales", "synthetic")["status"] == "WARNING"
    assert metric_gate(report, "gross_sales", "real_uci_online_retail_ii")["findings"] == []
    assert (
        metric_gate(report, "customer_retention_rate", "real_uci_online_retail_ii")["status"]
        == "WARNING"
    )
    assert (
        metric_gate(report, "stockout_rate", "real_uci_online_retail_ii")["status"] == "UNAVAILABLE"
    )


def test_quality_api_rejects_invalid_inputs(monkeypatch):
    from fastapi.testclient import TestClient

    from app.main import app
    from app.quality import api

    class FakeWarehouse:
        dataset_type = "synthetic"

        def __init__(self, snapshot):
            self.columns = {"orders": {"order_id"}}
            if snapshot.endswith("1"):
                raise ValueError("not approved")

        def __enter__(self):
            return self

        def __exit__(self, *_):
            pass

    monkeypatch.setattr(api, "Warehouse", FakeWarehouse)
    client = TestClient(app)
    assert client.get("/api/v1/quality/rules").status_code == 200
    assert (
        client.get("/api/v1/datasets/00000000-0000-0000-0000-000000000001/quality").status_code
        == 404
    )
    assert (
        client.get(
            "/api/v1/datasets/00000000-0000-0000-0000-000000000002/quality?relation=other"
        ).status_code
        == 400
    )
    assert (
        client.get(
            "/api/v1/datasets/00000000-0000-0000-0000-000000000002/quality?limit=201"
        ).status_code
        == 422
    )


def test_historical_coverage_and_statistical_warnings_are_not_defects():
    from datetime import date

    from app.quality.coverage import compare_proportions, daily_coverage

    coverage = daily_coverage(
        [date(2023, 1, 1), date(2023, 1, 3)], date(2023, 1, 1), date(2023, 1, 4)
    )
    assert coverage["missing_days"] == ["2023-01-02"]
    assert coverage["classification"] == "suspicious_change"
    assert compare_proportions(10, 100, 40, 100)["status"] == "suspicious_change"
    assert compare_proportions(0, 1, 1, 1)["status"] == "unavailable"


def test_quality_finding_metadata_and_summary():
    connection = duckdb.connect()
    connection.execute("CREATE TABLE stg_transactions(customer_id VARCHAR, quantity INTEGER)")
    connection.execute("INSERT INTO stg_transactions VALUES (NULL, -1), ('a', 2)")
    warehouse = SimpleNamespace(
        connection=connection,
        dataset_type="real_uci_online_retail_ii",
        snapshot="fixture",
        manifest={"dataset_version": "1"},
        columns={"transactions": {"customer_id", "quantity"}},
    )
    report = rules.assess(warehouse)
    finding = report["checks"][0]
    assert finding["finding_id"] and finding["dataset_id"] == "fixture"
    assert finding["provenance"]["template_id"] == "uci.customer_id:1.0"
    assert finding["provenance"]["dataset_id"] == "fixture"
    assert finding["examples"] == []
    assert finding["severity"] == "warning"
    assert finding["classification"] == "expected_source_limitation"
    assert (
        report["summary"]["critical_findings"] == 1
    )  # The deliberately incomplete fixture lacks required source fields.
    assert any(
        c["rule_id"] == "uci.required" and c["status"] == "finding" for c in report["checks"]
    )
    assert report["summary"]["dimensions"]["source_limitation"]["findings"] == 1
    assert sum(sum(group.values()) for group in report["summary"]["dimensions"].values()) == len(
        report["checks"]
    )
    assert "not a probability" in report["summary"]["method"]
    assert report["summary"]["critical_findings"] == sum(
        c["status"] == "finding" and c["classification"] == "confirmed_defect"
        for c in report["checks"]
    )
    connection.close()


def test_additional_temporal_discount_and_identity_defects():
    from app.quality.business import CHECKS

    connection = duckdb.connect()
    connection.execute(
        "CREATE TABLE stg_orders(order_id VARCHAR, customer_id VARCHAR, ordered_at TIMESTAMP, order_discount DOUBLE)"
    )
    connection.execute("INSERT INTO stg_orders VALUES ('a','u1','2024-01-02',5)")
    connection.execute(
        "CREATE TABLE stg_order_items(order_id VARCHAR, discount DOUBLE, item_discount DOUBLE, allocated_order_discount DOUBLE)"
    )
    connection.execute("INSERT INTO stg_order_items VALUES ('a',3,1,2)")
    connection.execute("CREATE TABLE stg_returns(order_id VARCHAR, returned_at TIMESTAMP)")
    connection.execute("INSERT INTO stg_returns VALUES ('a','2024-01-03')")
    connection.execute("CREATE TABLE stg_logistics(order_id VARCHAR, delivered_at TIMESTAMP)")
    connection.execute("INSERT INTO stg_logistics VALUES ('a','2024-01-04')")
    connection.execute("CREATE TABLE stg_payments(order_id VARCHAR, attempted_at TIMESTAMP)")
    connection.execute("INSERT INTO stg_payments VALUES ('a','2024-01-01')")
    connection.execute(
        "CREATE TABLE stg_website_activity(customer_id VARCHAR, converted_order_id VARCHAR)"
    )
    connection.execute("INSERT INTO stg_website_activity VALUES ('u2','a')")
    targets = {"discount.allocation", "return.chronology", "payment.chronology", "session.customer"}
    results = {
        name: connection.execute(sql).fetchone() for name, _, _, sql in CHECKS if name in targets
    }
    assert results == {name: (1, 1) for name in targets}
    connection.close()


def test_gate_all_four_decisions():
    from app.quality.reliability import metric_gate

    report = {
        "dataset_id": "fixture",
        "rule_set_version": "1",
        "evaluated_at": "now",
        "limitations": [],
        "checks": [],
        "coverage_complete": True,
    }
    assert metric_gate(report, "gross_sales", "synthetic")["status"] == "PASS"
    report["checks"] = [
        {
            "relation": "orders",
            "status": "finding",
            "classification": "suspicious_change",
            "rule_id": "example",
        }
    ]
    assert metric_gate(report, "gross_sales", "synthetic")["status"] == "WARNING"
    report["checks"][0]["classification"] = "confirmed_defect"
    assert metric_gate(report, "gross_sales", "synthetic")["status"] == "BLOCKED"
    report["checks"][0].update(status="unavailable", classification="unavailable")
    assert metric_gate(report, "gross_sales", "synthetic")["status"] == "UNAVAILABLE"


def test_invalid_timestamp_type_is_reported_without_executing_dependent_checks(monkeypatch):
    connection = duckdb.connect()
    connection.execute(
        "CREATE TABLE stg_orders(order_id INTEGER, customer_id INTEGER, ordered_at VARCHAR, available_at TIMESTAMP)"
    )
    connection.execute("INSERT INTO stg_orders VALUES (1,1,'bad','2024-01-01')")
    connection.execute(
        "CREATE TABLE stg_customers(customer_id INTEGER, created_at TIMESTAMP, available_at TIMESTAMP)"
    )
    connection.execute("INSERT INTO stg_customers VALUES (1,'2024-01-01','2024-01-01')")
    connection.execute(
        "CREATE TABLE stg_inventory(opening_units DOUBLE, closing_units INTEGER, sold_units INTEGER, replenished_units INTEGER)"
    )
    connection.execute("INSERT INTO stg_inventory VALUES (CAST('Infinity' AS DOUBLE),1,0,0)")
    monkeypatch.setattr(rules, "KEYS", {"orders": ["order_id"], "customers": ["customer_id"]})
    monkeypatch.setattr(rules, "REQUIRED", {"orders": ["ordered_at"], "customers": ["created_at"]})
    monkeypatch.setattr(rules, "FKS", [])
    columns = {
        name: {row[1] for row in connection.execute(f"PRAGMA table_info('stg_{name}')").fetchall()}
        for name in ("orders", "customers", "inventory")
    }
    warehouse = SimpleNamespace(
        connection=connection,
        dataset_type="synthetic",
        snapshot="fixture",
        manifest={"dataset_version": "1"},
        columns=columns,
    )
    checks = rules.assess(warehouse)["checks"]
    assert (
        next(c for c in checks if c["rule_id"] == "schema.types" and c["relation"] == "orders")[
            "status"
        ]
        == "finding"
    )
    assert next(c for c in checks if c["rule_id"] == "order.acquisition")["status"] == "unavailable"
    assert (
        next(
            c for c in checks if c["rule_id"] == "numeric.finite" and c["relation"] == "inventory"
        )["affected_count"]
        == 1
    )
    connection.close()


def test_rule_registry_describes_requirements_and_dependencies():
    from app.quality.rules import RULES, describe_rule

    descriptions = [describe_rule(rule) for rule in RULES]
    assert len({item["id"] for item in descriptions}) == len(descriptions)
    assert all(
        item["version"] and item["required_fields"] and item["detection_method"]
        for item in descriptions
    )
    inventory = next(item for item in descriptions if item["id"] == "inventory.balance")
    assert "closing_units" in inventory["required_fields"]["inventory"]
    assert "stockout_rate" in inventory["affected_metrics"]
    identity = next(item for item in descriptions if item["id"] == "uci.customer_id")
    assert "customer_retention_rate" in identity["affected_metrics"]
    assert "gross_sales" not in identity["affected_metrics"]


def test_missing_order_items_are_detected_without_counting_legitimate_basket_lines_twice():
    from app.quality.business import CHECKS

    connection = duckdb.connect()
    connection.execute("CREATE TABLE stg_orders(order_id VARCHAR)")
    connection.execute("INSERT INTO stg_orders VALUES ('a'),('b')")
    connection.execute("CREATE TABLE stg_order_items(order_id VARCHAR)")
    connection.execute("INSERT INTO stg_order_items VALUES ('a'),('a')")
    sql = next(sql for rule, _, _, sql in CHECKS if rule == "orders.items_present")
    assert connection.execute(sql).fetchone() == (2, 1)
    connection.close()


def test_source_domain_rules_identify_invalid_values():
    from app.quality.business import CHECKS

    connection = duckdb.connect()
    connection.execute("CREATE TABLE stg_customers(segment VARCHAR, acquisition_channel VARCHAR)")
    connection.execute("INSERT INTO stg_customers VALUES ('new','organic'),('unknown','organic')")
    connection.execute(
        "CREATE TABLE stg_products(category VARCHAR, list_price DOUBLE, unit_cost DOUBLE)"
    )
    connection.execute("INSERT INTO stg_products VALUES ('home',10,2),('home',-1,2)")
    connection.execute(
        "CREATE TABLE stg_marketing(channel VARCHAR, spend DOUBLE, impressions INTEGER)"
    )
    connection.execute("INSERT INTO stg_marketing VALUES ('organic',0,10),('unknown',1,10)")
    connection.execute("CREATE TABLE stg_payments(gateway VARCHAR)")
    connection.execute("INSERT INTO stg_payments VALUES ('upi'),('unknown')")
    connection.execute("CREATE TABLE stg_website_activity(channel VARCHAR)")
    connection.execute("INSERT INTO stg_website_activity VALUES ('organic'),('unknown')")
    target = {
        "customers.domain",
        "products.domain",
        "marketing.validity",
        "payment.gateway",
        "session.channel",
    }
    results = {
        name: connection.execute(sql).fetchone() for name, _, _, sql in CHECKS if name in target
    }
    assert results == {name: (2, 1) for name in target}
    connection.close()


def test_uci_source_validity_preserves_negative_quantities():
    connection = duckdb.connect()
    connection.execute(
        "CREATE TABLE stg_transactions(invoice VARCHAR, stock_code VARCHAR, invoice_date TIMESTAMP, quantity INTEGER, unit_price DOUBLE, customer_id VARCHAR, country VARCHAR)"
    )
    connection.execute(
        "INSERT INTO stg_transactions VALUES ('C1','p','2011-01-01',-2,3,NULL,'UK'),('a','p','2011-01-02',1,-1,'c','UK'),('b','p','2011-01-03',1,CAST('Infinity' AS DOUBLE),'c','UK')"
    )
    columns = {r[1] for r in connection.execute("PRAGMA table_info('stg_transactions')").fetchall()}
    warehouse = SimpleNamespace(
        connection=connection,
        dataset_type="real_uci_online_retail_ii",
        snapshot="fixture",
        manifest={"dataset_version": "1"},
        columns={"transactions": columns},
    )
    checks = {c["rule_id"]: c for c in rules.assess(warehouse)["checks"]}
    assert checks["uci.required"]["status"] == "pass"
    assert checks["uci.types"]["status"] == "pass"
    assert checks["uci.customer_id"]["classification"] == "expected_source_limitation"
    assert checks["uci.customer_id"]["detail"]["negative_quantity_rows"] == 1
    assert checks["uci.negative_price"]["classification"] == "expected_source_limitation"
    assert checks["uci.negative_price"]["affected_count"] == 1
    assert checks["uci.finite"]["affected_count"] == 1
    connection.close()


def test_nullable_session_customer_and_unique_order_links():
    from app.quality.business import CHECKS

    connection = duckdb.connect()
    connection.execute("CREATE TABLE stg_customers(customer_id VARCHAR)")
    connection.execute("INSERT INTO stg_customers VALUES ('known')")
    connection.execute(
        "CREATE TABLE stg_website_activity(customer_id VARCHAR, converted_order_id VARCHAR)"
    )
    connection.execute(
        "INSERT INTO stg_website_activity VALUES (NULL,NULL),('known','o1'),('unknown','o1')"
    )
    queries = {name: sql for name, _, _, sql in CHECKS}
    assert connection.execute(queries["session.customer_parent"]).fetchone() == (3, 1)
    assert connection.execute(queries["session.order_unique"]).fetchone() == (2, 1)
    connection.close()


def test_event_availability_and_shipment_chronology():
    from app.quality.business import CHECKS

    connection = duckdb.connect()
    connection.execute(
        "CREATE TABLE stg_orders(order_id VARCHAR, ordered_at TIMESTAMPTZ, available_at TIMESTAMPTZ)"
    )
    connection.execute(
        "INSERT INTO stg_orders VALUES ('o','2024-01-02 00:00:00+00','2024-01-01 00:00:00+00')"
    )
    connection.execute(
        "CREATE TABLE stg_logistics(order_id VARCHAR, shipped_at TIMESTAMPTZ, promised_at TIMESTAMPTZ)"
    )
    connection.execute(
        "INSERT INTO stg_logistics VALUES ('o','2024-01-01 00:00:00+00','2024-01-03 00:00:00+00')"
    )
    queries = {name: sql for name, _, _, sql in CHECKS}
    assert connection.execute(queries["availability.orders"]).fetchone() == (1, 1)
    assert connection.execute(queries["shipment.order_times"]).fetchone() == (1, 1)
    connection.close()


def test_individual_return_validity_and_shipment_order_status():
    from app.quality.business import CHECKS

    connection = duckdb.connect()
    connection.execute("CREATE TABLE stg_returns(quantity INTEGER, refund_amount DOUBLE)")
    connection.execute("INSERT INTO stg_returns VALUES (1,10),(-1,10),(1,-2)")
    connection.execute("CREATE TABLE stg_orders(order_id VARCHAR, status VARCHAR)")
    connection.execute("INSERT INTO stg_orders VALUES ('a','completed'),('b','cancelled')")
    connection.execute("CREATE TABLE stg_logistics(order_id VARCHAR)")
    connection.execute("INSERT INTO stg_logistics VALUES ('a'),('b')")
    queries = {name: sql for name, _, _, sql in CHECKS}
    assert connection.execute(queries["returns.validity"]).fetchone() == (3, 2)
    assert connection.execute(queries["shipment.order_status"]).fetchone() == (2, 1)
    connection.close()


def test_inventory_continuity_and_actual_sales_use_physical_outflows_only():
    from app.quality.business import CHECKS

    c = duckdb.connect()
    c.execute(
        "CREATE TABLE stg_inventory(product_id VARCHAR, region VARCHAR, day DATE, opening_units INTEGER, replenished_units INTEGER, sold_units INTEGER, closing_units INTEGER, available_units INTEGER)"
    )
    c.execute(
        "INSERT INTO stg_inventory VALUES ('p','North','2024-01-01',5,0,2,3,5),('p','North','2024-01-02',4,0,0,4,4)"
    )
    c.execute(
        "CREATE TABLE stg_orders(order_id VARCHAR, region VARCHAR, ordered_at TIMESTAMPTZ, status VARCHAR)"
    )
    c.execute(
        "INSERT INTO stg_orders VALUES ('a','North','2024-01-01 06:00:00+00','completed'),('b','North','2024-01-01 06:00:00+00','cancelled')"
    )
    c.execute(
        "CREATE TABLE stg_order_items(order_id VARCHAR, product_id VARCHAR, quantity INTEGER)"
    )
    c.execute("INSERT INTO stg_order_items VALUES ('a','p',2),('b','p',5)")
    q = {name: sql for name, _, _, sql in CHECKS}
    assert c.execute(q["inventory.continuity"]).fetchone() == (2, 1)
    assert c.execute(q["inventory.sales"]).fetchone() == (2, 0)
    assert c.execute(q["inventory.availability"]).fetchone() == (2, 0)
    c.close()


def test_inventory_demand_reconciliation_identifies_missing_demand():
    from app.quality.business import CHECKS

    c = duckdb.connect()
    c.execute(
        "CREATE TABLE stg_inventory(requested_units INTEGER, fulfilled_demand_units INTEGER, unfulfilled_demand_units INTEGER, substituted_demand_units INTEGER)"
    )
    c.execute("INSERT INTO stg_inventory VALUES (4,3,1,0)")
    c.execute(
        "CREATE TABLE stg_website_activity(requested_units INTEGER, fulfilled_units INTEGER, unfulfilled_units INTEGER, substituted_units INTEGER)"
    )
    c.execute("INSERT INTO stg_website_activity VALUES (5,3,2,0)")
    sql = next(sql for name, _, _, sql in CHECKS if name == "inventory.demand_reconciliation")
    assert c.execute(sql).fetchone() == (1, 1)
    c.close()


def test_freshness_reference_excludes_later_events():
    from datetime import date

    c = duckdb.connect()
    c.execute(
        "CREATE TABLE stg_transactions(invoice VARCHAR, stock_code VARCHAR, invoice_date TIMESTAMP, quantity INTEGER, unit_price DOUBLE, customer_id VARCHAR, country VARCHAR)"
    )
    c.execute(
        "INSERT INTO stg_transactions VALUES ('a','p','2011-01-01',1,2,'c','UK'),('b','p','2011-02-01',1,2,'c','UK')"
    )
    cols = {r[1] for r in c.execute("PRAGMA table_info('stg_transactions')").fetchall()}
    w = SimpleNamespace(
        connection=c,
        dataset_type="real_uci_online_retail_ii",
        snapshot="fixture",
        manifest={"dataset_version": "1"},
        columns={"transactions": cols},
    )
    report = rules.assess(w, reference_date=date(2011, 1, 20))
    f = next(x for x in report["checks"] if x["rule_id"] == "freshness.events")
    assert f["status"] == "finding" and f["classification"] == "suspicious_change"
    assert f["detail"]["last_observed_event"].startswith("2011-01-01")
    assert f["detail"]["gap_days"] == 19
    assert f["affected_count"] is None and f["affected_proportion"] is None
    assert (
        next(x for x in rules.assess(w)["checks"] if x["rule_id"] == "freshness.events")["status"]
        == "unavailable"
    )
    c.close()


def test_statistical_changes_are_warnings_with_sample_and_period_evidence():
    from app.quality.statistics import compare_orders

    c = duckdb.connect()
    c.execute(
        "CREATE TABLE stg_orders(order_id VARCHAR, customer_id VARCHAR, ordered_at DATE, channel VARCHAR, order_discount DOUBLE)"
    )
    c.execute(
        "INSERT INTO stg_orders SELECT cast(i AS VARCHAR), 'c', DATE '2024-01-01', 'organic', 0 FROM range(60) t(i)"
    )
    c.execute(
        "INSERT INTO stg_orders SELECT 'd' || cast(i%10 AS VARCHAR), NULL, DATE '2024-01-11' + cast(i%10 AS INTEGER), 'search', 10 FROM range(120) t(i)"
    )
    checks = compare_orders(
        c,
        {"order_id", "customer_id", "ordered_at", "channel", "order_discount"},
        "2024-01-01",
        "2024-01-21",
    )
    assert len(checks) == 6
    assert all(x["status"] == "suspicious_change" for x in checks)
    assert all(
        x["detail"]["reference_n"] == 60 and x["detail"]["comparison_n"] == 120 for x in checks
    )
    assert all("legitimate business variation" in x["detail"]["limitation"] for x in checks)
    c.close()


def test_optional_statistical_unavailability_warns_without_blocking_metric():
    from app.quality.reliability import metric_gate

    report = {
        "dataset_id": "fixture",
        "rule_set_version": "1",
        "evaluated_at": "now",
        "limitations": [],
        "checks": [
            {
                "rule_id": "statistics.row_count",
                "relation": "orders",
                "status": "unavailable",
                "classification": "unavailable",
            }
        ],
    }
    assert metric_gate(report, "gross_sales", "synthetic")["status"] == "WARNING"
    report["checks"][0]["rule_id"] = "schema.required"
    assert metric_gate(report, "gross_sales", "synthetic")["status"] == "UNAVAILABLE"


def test_quality_api_prioritizes_critical_findings_before_pagination(monkeypatch):
    from fastapi.testclient import TestClient

    from app.main import app
    from app.quality import api

    class FakeWarehouse:
        def __init__(self, snapshot):
            self.columns = {"orders": {"order_id"}}

        def __enter__(self):
            return self

        def __exit__(self, *_):
            pass

    def assessment(_warehouse, *, reference_date=None):
        def item(rule, status, severity):
            return {
                "rule_id": rule,
                "rule_version": "1",
                "relation": "orders",
                "status": status,
                "classification": "confirmed_defect",
                "severity": severity,
            }

        return {
            "dataset_id": "fixture",
            "dataset_version": "1",
            "rule_set_version": "1",
            "parameters": {},
            "observation_window": {},
            "evaluated_at": "now",
            "duration_ms": 1,
            "checks": [item("pass", "pass", "info"), item("critical", "finding", "critical")],
            "summary": {"critical_findings": 1},
            "limitations": [],
        }

    monkeypatch.setattr(api, "Warehouse", FakeWarehouse)
    monkeypatch.setattr(api, "assess", assessment)
    response = TestClient(app).get(
        "/api/v1/datasets/00000000-0000-0000-0000-000000000002/quality?limit=1"
    )
    assert response.status_code == 200
    assert response.json()["checks"][0]["rule_id"] == "critical"
    assert response.json()["total_checks"] == 2
    client = TestClient(app)
    root = "/api/v1/datasets/00000000-0000-0000-0000-000000000002/quality"
    assert client.get(root + "/summary").json()["summary"]["critical_findings"] == 1
    assert client.get(root + "/findings?severity=critical").json()["total_checks"] == 1
    assert client.get(root + "/relations/orders").json()["total_checks"] == 2
    assert client.get(root + "?classification=invalid").status_code == 422


def test_metric_gate_ignores_unrelated_missing_fields_but_blocks_required_ones():
    from app.quality.reliability import metric_gate

    check = {
        "rule_id": "schema.required",
        "relation": "orders",
        "status": "finding",
        "classification": "confirmed_defect",
        "detail": {"missing_fields": ["region"]},
    }
    report = {
        "dataset_id": "fixture",
        "rule_set_version": "1",
        "evaluated_at": "now",
        "limitations": ["snapshot-wide"],
        "checks": [check],
    }
    result = metric_gate(report, "gross_sales", "synthetic")
    assert result["status"] == "WARNING" and result["findings"] == []
    check["detail"]["missing_fields"] = ["ordered_at"]
    result = metric_gate(report, "gross_sales", "synthetic")
    assert result["status"] == "BLOCKED" and len(result["findings"]) == 1


def test_gate_pass_requires_all_mandatory_metric_checks():
    from app.quality.reliability import metric_gate

    report = {
        "dataset_id": "fixture",
        "rule_set_version": "1",
        "evaluated_at": "now",
        "limitations": ["not exhaustive"],
        "checks": [],
    }
    for relation in ("orders", "order_items"):
        for rule in ("schema.required", "key.unique", "schema.types"):
            report["checks"].append(
                {
                    "rule_id": rule,
                    "relation": relation,
                    "status": "pass",
                    "classification": "confirmed_defect",
                }
            )
    assert metric_gate(report, "gross_sales", "synthetic")["status"] == "PASS"
    report["checks"].pop()
    assert metric_gate(report, "gross_sales", "synthetic")["status"] == "WARNING"


def test_orphan_child_evidence_blocks_missing_parent_metric():
    from app.quality.reliability import metric_gate

    report = {
        "dataset_id": "fixture",
        "rule_set_version": "1",
        "evaluated_at": "now",
        "limitations": [],
        "checks": [
            {
                "rule_id": "foreign_key.parent",
                "relation": "payments",
                "status": "finding",
                "classification": "confirmed_defect",
                "detail": {"field": "order_id", "parent": "orders"},
            }
        ],
    }
    assert metric_gate(report, "customer_retention_rate", "synthetic")["status"] == "BLOCKED"
    assert metric_gate(report, "stockout_rate", "synthetic")["status"] == "WARNING"


def test_versioned_source_schema_detects_unexpected_and_missing_fields():
    c = duckdb.connect()
    c.execute(
        "CREATE TABLE stg_transactions(country VARCHAR, customer_id VARCHAR, description VARCHAR, invoice VARCHAR, invoice_date TIMESTAMP, quantity INTEGER, source_row INTEGER, source_sheet VARCHAR, unit_price DOUBLE, surprise VARCHAR)"
    )
    columns = {r[1] for r in c.execute("PRAGMA table_info('stg_transactions')").fetchall()}
    w = SimpleNamespace(
        connection=c,
        dataset_type="real_uci_online_retail_ii",
        snapshot="fixture",
        manifest={"dataset_version": "1", "schema_version": "1"},
        columns={"transactions": columns},
    )
    check = next(x for x in rules.assess(w)["checks"] if x["rule_id"] == "schema.drift")
    assert check["classification"] == "confirmed_defect"
    assert check["detail"]["missing_fields"] == ["stock_code"]
    assert check["detail"]["unexpected_fields"] == ["surprise"]
    c.close()


def test_quality_api_enforces_snapshot_approval_revocation_and_tampering(tmp_path, monkeypatch):
    from datetime import date

    from fastapi.testclient import TestClient

    from app.datasets import storage
    from app.datasets.config import GenerationConfig
    from app.datasets.registry import LocalSnapshotRegistry
    from app.main import create_app
    from app.quality import api
    from app.warehouse.core import Warehouse

    monkeypatch.setattr(storage, "ROOT", tmp_path)
    monkeypatch.setattr(storage, "OUTPUT", tmp_path / "processed")
    path, _ = storage.publish(
        GenerationConfig(
            orders=30,
            customers=20,
            products=5,
            start=date(2024, 1, 1),
            end=date(2024, 2, 1),
            seed=42,
        )
    )
    root = tmp_path / "processed"
    registry = LocalSnapshotRegistry(root)
    monkeypatch.setattr(api, "Warehouse", lambda snapshot: Warehouse(snapshot, root))
    client = TestClient(create_app())
    url = f"/api/v1/datasets/{path.name}/quality"
    assert client.get(url).status_code == 200
    assert (
        client.get("/api/v1/datasets/00000000-0000-4000-8000-000000000001/quality").status_code
        == 404
    )
    entry = registry._entry(path.name)
    original_entry = entry.read_bytes()
    entry.unlink()
    assert client.get(url).status_code == 404
    entry.write_bytes(original_entry)
    parquet = path / "orders.parquet"
    original_parquet = parquet.read_bytes()
    with parquet.open("ab") as f:
        f.write(b"tamper")
    assert client.get(url).status_code == 404
    parquet.write_bytes(original_parquet)
    registry.revoke(path.name)
    assert client.get(url).status_code == 404


def test_quality_runtime_has_no_evaluator_imports_or_truth_paths():
    import ast
    from pathlib import Path

    quality_dir = Path(__file__).resolve().parents[1] / "app" / "quality"
    for path in quality_dir.glob("*.py"):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                assert all(not alias.name.startswith("experiments") for alias in node.names)
            if isinstance(node, ast.ImportFrom):
                assert not (node.module or "").startswith("experiments")
            if isinstance(node, ast.Constant) and isinstance(node.value, str):
                assert "ground_truth" not in node.value.lower()


def test_payment_gate_blocks_orphan_attempts():
    from app.quality.reliability import metric_gate

    report = {
        "dataset_id": "fixture",
        "rule_set_version": "1",
        "evaluated_at": "now",
        "limitations": [],
        "checks": [
            {
                "rule_id": "foreign_key.parent",
                "relation": "payments",
                "status": "finding",
                "classification": "confirmed_defect",
                "detail": {"field": "order_id", "parent": "orders"},
            }
        ],
    }
    result = metric_gate(report, "payment_success_rate", "synthetic")
    assert result["status"] == "BLOCKED"
    assert "order_id" in result["scope"]["required_fields"]["payments"]


def test_quality_engine_contract_enforces_tenant_budget_and_as_of(tmp_path, monkeypatch):
    import json
    from datetime import UTC, date, datetime, timedelta

    from app.datasets import storage
    from app.datasets.config import GenerationConfig
    from app.engines.contracts import EngineInput, ExecutionContext, ResourceBudget
    from app.quality import engine
    from app.warehouse.core import Warehouse

    monkeypatch.setattr(storage, "ROOT", tmp_path)
    monkeypatch.setattr(storage, "OUTPUT", tmp_path / "processed")
    path, _ = storage.publish(
        GenerationConfig(
            orders=30,
            customers=20,
            products=5,
            start=date(2024, 1, 1),
            end=date(2024, 2, 1),
            seed=42,
        )
    )
    monkeypatch.setattr(
        engine,
        "Warehouse",
        lambda snapshot, **kwargs: Warehouse(snapshot, tmp_path / "processed", **kwargs),
    )
    context = ExecutionContext(
        tenant_id="local",
        snapshot_id=path.name,
        as_of=datetime(2030, 1, 1, tzinfo=UTC),
        metric_version="1.0",
        policy_version="local",
        budget=ResourceBudget(max_queries=256),
    )
    request = EngineInput(context=context, parameters={"metric_id": "gross_sales"})
    approval = json.loads(
        (tmp_path / "processed" / ".registry" / f"{path.name}.json").read_text(encoding="utf-8")
    )
    before_approval = datetime.fromisoformat(approval["updated_at"]) - timedelta(microseconds=1)
    assert (
        engine.QualityEngine()
        .execute(
            request.model_copy(
                update={"context": context.model_copy(update={"as_of": before_approval})}
            )
        )
        .status
        == "failed"
    )
    output = engine.QualityEngine().execute(request)
    assert (
        output.status in {"complete", "partial"}
        and output.result["report"]["checks"]
        and output.evidence
    )
    assert output.evidence[0].calculation_id == output.result["calculation_id"]
    assert (
        engine.QualityEngine()
        .execute(
            request.model_copy(
                update={"context": context.model_copy(update={"tenant_id": "other"})}
            )
        )
        .status
        == "failed"
    )
    assert (
        engine.QualityEngine()
        .execute(
            request.model_copy(
                update={
                    "context": context.model_copy(
                        update={"as_of": datetime(2020, 1, 1, tzinfo=UTC)}
                    )
                }
            )
        )
        .status
        == "failed"
    )
    assert (
        engine.QualityEngine()
        .execute(
            request.model_copy(
                update={
                    "context": context.model_copy(update={"budget": ResourceBudget(max_queries=20)})
                }
            )
        )
        .status
        == "failed"
    )
