from datetime import UTC, datetime
from types import SimpleNamespace

import duckdb
import pytest

from app.anomaly.quality_history import historical_quality_scope
from app.quality.reliability import metric_gate
from app.quality.rules import assess
from app.warehouse.core import SYNTHETIC_TABLES, Warehouse


@pytest.fixture
def source():
    connection = duckdb.connect()
    for name in sorted(SYNTHETIC_TABLES):
        connection.execute(f"CREATE TABLE raw_{name} (id INTEGER, available_at TIMESTAMPTZ)")
        connection.execute(f"CREATE VIEW stg_{name} AS SELECT * FROM raw_{name}")
        connection.execute(f"INSERT INTO raw_{name} VALUES (1, '2024-01-01 00:00:00+00')")
    warehouse = SimpleNamespace(
        connection=connection,
        dataset_type="synthetic",
        columns={name: {"id", "available_at"} for name in SYNTHETIC_TABLES},
        manifest={"date_end_exclusive": "2024-12-01"},
    )
    yield warehouse
    connection.close()


def test_future_records_cannot_change_cutoff_quality_input(source):
    cutoff = datetime(2024, 2, 1, tzinfo=UTC)
    with historical_quality_scope(source, cutoff):
        before = source.connection.execute("SELECT * FROM stg_orders").fetchall()
        assert source.manifest["date_end_exclusive"] == "2024-02-01"
    source.connection.execute("INSERT INTO raw_orders VALUES (2, '2024-03-01 00:00:00+00')")
    with historical_quality_scope(source, cutoff):
        assert source.connection.execute("SELECT * FROM stg_orders").fetchall() == before
    assert source.connection.execute("SELECT count(*) FROM stg_orders").fetchone()[0] == 2
    assert source.manifest["date_end_exclusive"] == "2024-12-01"


def test_scope_restores_views_and_manifest_on_error(source):
    with (
        pytest.raises(RuntimeError),
        historical_quality_scope(source, datetime(2024, 2, 1, tzinfo=UTC)),
    ):
        raise RuntimeError("simulated failure")
    assert source.connection.execute("SELECT count(*) FROM stg_orders").fetchone()[0] == 1
    assert source.manifest["date_end_exclusive"] == "2024-12-01"


def test_scope_refuses_sources_without_availability(source):
    source.columns["orders"].remove("available_at")
    with (
        pytest.raises(ValueError, match="availability"),
        historical_quality_scope(source, datetime(2024, 2, 1, tzinfo=UTC)),
    ):
        pass


def test_scope_refuses_unknown_arrival_times(source):
    source.connection.execute("INSERT INTO raw_orders VALUES (2, NULL)")
    with (
        pytest.raises(ValueError, match="unknown availability"),
        historical_quality_scope(source, datetime(2024, 2, 1, tzinfo=UTC)),
    ):
        pass


def test_scope_does_not_drop_existing_cutoff_table_on_setup_failure(source):
    source.connection.execute("CREATE TEMP TABLE _anomaly_cutoff(value INTEGER)")
    source.connection.execute("INSERT INTO _anomaly_cutoff VALUES (123)")
    with (
        pytest.raises(duckdb.CatalogException),
        historical_quality_scope(source, datetime(2024, 2, 1, tzinfo=UTC)),
    ):
        pass
    assert source.connection.execute("SELECT value FROM _anomaly_cutoff").fetchone() == (123,)


def test_real_snapshot_intraday_inventory_maturity_and_closed_day_defect():
    from zoneinfo import ZoneInfo

    try:
        warehouse = Warehouse("042a2254-a931-4beb-94ed-c0522269af56")
    except ValueError:
        pytest.skip("Approved integration snapshot is not present")
    with warehouse:
        local = ZoneInfo("Asia/Kolkata")
        for cutoff, expected in (
            (datetime(2024, 2, 10, tzinfo=local), "PASS"),
            (datetime(2024, 2, 10, 5, 30, tzinfo=local), "UNAVAILABLE"),
        ):
            with historical_quality_scope(warehouse, cutoff):
                report = assess(warehouse, inventory_closed_before=cutoff.date())
                gate = metric_gate(report, "gross_sales", warehouse.dataset_type)
                assert gate["status"] == expected
                for metric in (
                    "gross_sales",
                    "order_volume",
                    "payment_success_rate",
                    "stockout_rate",
                ):
                    scoped_report = assess(
                        warehouse, inventory_closed_before=cutoff.date(), metric_scope=metric
                    )
                    scoped_gate = metric_gate(scoped_report, metric, warehouse.dataset_type)
                    full_gate = metric_gate(report, metric, warehouse.dataset_type)
                    assert scoped_gate["status"] == full_gate["status"]
                    assert {
                        (item["rule_id"], item["relation"], item["status"])
                        for item in scoped_gate["findings"]
                    } == {
                        (item["rule_id"], item["relation"], item["status"])
                        for item in full_gate["findings"]
                    }
        cutoff = datetime(2024, 2, 10, tzinfo=local)
        with historical_quality_scope(warehouse, cutoff):
            warehouse.connection.execute(
                """CREATE OR REPLACE TEMP VIEW stg_inventory AS
                SELECT * REPLACE (0 AS available_units) FROM _anomaly_source_inventory
                WHERE available_at <= (SELECT value FROM _anomaly_cutoff)"""
            )
            report = assess(warehouse, inventory_closed_before=cutoff.date())
            gate = metric_gate(report, "gross_sales", warehouse.dataset_type)
            assert gate["status"] == "BLOCKED"
            assert any(
                x["rule_id"] == "inventory.order_stock" and x.get("affected_count", 0) > 0
                for x in gate["findings"]
            )
            scoped = assess(
                warehouse, inventory_closed_before=cutoff.date(), metric_scope="gross_sales"
            )
            scoped_gate = metric_gate(scoped, "gross_sales", warehouse.dataset_type)
            assert scoped_gate["status"] == gate["status"]
            assert {
                (item["rule_id"], item["relation"], item["status"])
                for item in scoped_gate["findings"]
            } == {(item["rule_id"], item["relation"], item["status"]) for item in gate["findings"]}
        with historical_quality_scope(warehouse, cutoff):
            warehouse.connection.execute(
                """CREATE OR REPLACE TEMP VIEW stg_inventory AS
                SELECT * FROM _anomaly_source_inventory WHERE FALSE"""
            )
            checks = assess(warehouse, inventory_closed_before=cutoff.date())["checks"]
            stock_checks = [x for x in checks if x["rule_id"] == "inventory.order_stock"]
            assert any(x["status"] == "unavailable" for x in stock_checks)
            assert not any(x["status"] == "finding" for x in stock_checks)
            demand_checks = [x for x in checks if x["rule_id"] == "inventory.demand_reconciliation"]
            assert any(x["status"] == "unavailable" for x in demand_checks)
            assert not any(x["status"] == "finding" for x in demand_checks)
        with historical_quality_scope(warehouse, cutoff):
            warehouse.connection.execute(
                """CREATE OR REPLACE TEMP VIEW stg_products AS
                SELECT * FROM _anomaly_source_products WHERE FALSE"""
            )
            checks = assess(warehouse, inventory_closed_before=cutoff.date())["checks"]
            demand_checks = [x for x in checks if x["rule_id"] == "inventory.demand_reconciliation"]
            assert any(x["status"] == "unavailable" for x in demand_checks)
            assert not any(x["status"] == "finding" for x in demand_checks)


def test_future_duplicate_does_not_change_earlier_real_snapshot_gate():
    from zoneinfo import ZoneInfo

    try:
        warehouse = Warehouse("042a2254-a931-4beb-94ed-c0522269af56")
    except ValueError:
        pytest.skip("Approved integration snapshot is not present")
    with warehouse:
        cutoff = datetime(2024, 2, 10, tzinfo=ZoneInfo("Asia/Kolkata"))

        def gate_at(at):
            with historical_quality_scope(warehouse, at):
                report = assess(
                    warehouse, inventory_closed_before=at.date(), metric_scope="order_volume"
                )
                return metric_gate(report, "order_volume", warehouse.dataset_type)

        before = gate_at(cutoff)
        warehouse.connection.execute("ALTER VIEW stg_orders RENAME TO _mutation_orders")
        warehouse.connection.execute(
            """CREATE TEMP VIEW stg_orders AS
            SELECT * FROM _mutation_orders
            UNION ALL
            (SELECT * REPLACE (TIMESTAMPTZ '2025-02-01 00:00:00+00' AS available_at)
             FROM _mutation_orders LIMIT 1)"""
        )
        after = gate_at(cutoff)
        assert before["status"] == after["status"]
        assert [(x["rule_id"], x["relation"], x["status"]) for x in before["findings"]] == [
            (x["rule_id"], x["relation"], x["status"]) for x in after["findings"]
        ]
        later = gate_at(datetime(2025, 3, 1, tzinfo=ZoneInfo("Asia/Kolkata")))
        assert later["status"] == "BLOCKED"
        assert any(
            x["rule_id"] == "key.unique" and x["relation"] == "orders" for x in later["findings"]
        )
