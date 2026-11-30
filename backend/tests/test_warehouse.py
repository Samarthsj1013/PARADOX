from datetime import UTC, date, datetime
from types import SimpleNamespace

import duckdb
import pandas as pd
import pytest

from app.warehouse.metrics import METRICS
from app.warehouse.query import evaluate


@pytest.fixture
def golden_warehouse():
    """Manually computed sales 43, refunds 26, cost 20, returned-unit cost 11."""
    connection = duckdb.connect()
    connection.execute("SET TimeZone='Asia/Kolkata'")
    at = datetime(2024, 1, 3, tzinfo=UTC)
    prior = datetime(2023, 12, 3, tzinfo=UTC)
    tables = {
        "fact_orders": pd.DataFrame(
            [
                ("a", "u1", at, "completed", at),
                ("b", "u2", at, "completed", at),
                ("c", "u3", at, "cancelled", at),
                ("p", "u1", prior, "completed", prior),
            ],
            columns=["order_id", "customer_id", "ordered_at", "status", "available_at"],
        ),
        "fact_order_items": pd.DataFrame(
            [
                ("a", 1, 2, 10.0, 2.0, 4.0, at),
                ("a", 2, 1, 20.0, 3.0, 7.0, at),
                ("b", 1, 1, 8.0, 0.0, 5.0, at),
                ("c", 1, 1, 99.0, 0.0, 1.0, at),
            ],
            columns=[
                "order_id",
                "line_no",
                "quantity",
                "unit_price",
                "discount",
                "unit_cost",
                "available_at",
            ],
        ),
        "fact_returns": pd.DataFrame(
            [("a", 1, 1, 9.0, at, at), ("a", 2, 1, 17.0, at, at)],
            columns=[
                "order_id",
                "line_no",
                "quantity",
                "refund_amount",
                "returned_at",
                "available_at",
            ],
        ),
        "fact_payments": pd.DataFrame(
            [
                ("a", "failed", at, at),
                ("a", "success", at, at),
                ("b", "success", at, at),
                ("c", "failed", at, at),
            ],
            columns=["order_id", "status", "attempted_at", "available_at"],
        ),
        "fact_website_activity": pd.DataFrame(
            [("a", at, at), ("b", at, at), ("c", at, at), (None, at, at)],
            columns=["converted_order_id", "started_at", "available_at"],
        ),
        "fact_marketing": pd.DataFrame(
            [(date(2024, 1, 3), 100.0, at)], columns=["day", "spend", "available_at"]
        ),
        "fact_inventory": pd.DataFrame(
            [(date(2024, 1, 3), 0, at), (date(2024, 1, 3), 2, at)],
            columns=["day", "available_units", "available_at"],
        ),
        "fact_logistics": pd.DataFrame(
            [
                ("a", at, at, at, at),
                ("b", datetime(2024, 1, 4, tzinfo=UTC), at, at, at),
                ("c", None, at, at, at),
            ],
            columns=["order_id", "delivered_at", "promised_at", "available_at", "shipped_at"],
        ),
    }
    for name, frame in tables.items():
        connection.register(name, frame)
    wh = SimpleNamespace(
        connection=connection,
        currency="INR",
        snapshot="golden",
        manifest={"dataset_version": "fixture", "validation": {"status": "passed"}, "tables": {}},
    )
    yield wh
    connection.close()


def test_golden_multifact_reconciliation(golden_warehouse):
    def calc(name):
        return evaluate(
            golden_warehouse,
            name,
            date(2024, 1, 1),
            date(2024, 2, 1),
            datetime(2024, 3, 1, tzinfo=UTC),
        )

    assert calc("gross_sales")["value"] == 43
    assert calc("net_revenue")["value"] == 17
    assert calc("gross_profit")["value"] == 8
    assert calc("gross_margin")["value"] == pytest.approx(8 / 17)
    assert calc("order_volume")["value"] == 2
    assert calc("order_volume")["population"] == {
        "placed_orders": 3,
        "completed_orders": 2,
        "cancelled_orders": 1,
    }
    assert calc("average_order_value")["value"] == 21.5
    assert calc("payment_success_rate")["value"] == 0.5
    assert calc("payment_success_rate")["population"] == {
        "paid_orders": 2,
        "orders_with_attempts": 3,
    }
    assert calc("conversion_rate")["value"] == 0.75
    assert calc("return_rate")["value"] == 0.5
    assert calc("customer_retention_rate")["value"] == 1
    assert calc("customer_churn_rate")["value"] == 0
    assert calc("customer_acquisition_cost")["value"] == 100
    assert calc("stockout_rate")["value"] == 0.5
    assert calc("on_time_delivery_rate")["value"] == 0.5
    assert any("1 observed orders" in text for text in calc("on_time_delivery_rate")["warnings"])
    assert calc("marketing_roi")["status"] == "unavailable"
    assert len(METRICS) == 15


def test_zero_denominator_and_invalid_request(golden_warehouse):
    w = golden_warehouse
    value = evaluate(w, "payment_success_rate", date(2023, 1, 1), date(2023, 2, 1))
    assert value["value"] is None and value["status"] == "insufficient_observations"
    assert evaluate(w, "gross_sales", date(2023, 1, 1), date(2023, 2, 1))["value"] == 0
    with pytest.raises(ValueError):
        evaluate(w, "gross_sales; DROP TABLE x", date(2024, 1, 1), date(2024, 2, 1))
    with pytest.raises(ValueError):
        evaluate(w, "gross_sales", date(2024, 2, 1), date(2024, 1, 1))
    delivery = evaluate(
        w,
        "on_time_delivery_rate",
        date(2024, 1, 1),
        date(2024, 2, 1),
        datetime(2024, 1, 3, 23, tzinfo=UTC),
    )
    assert delivery["denominator"] == 1 and delivery["value"] == 1
    assert any("2 observed orders" in warning for warning in delivery["warnings"])


def test_approved_warehouse_and_safe_api(tmp_path, monkeypatch):
    from threading import Timer

    from fastapi.testclient import TestClient

    from app.datasets import storage
    from app.datasets.config import GenerationConfig
    from app.datasets.registry import LocalSnapshotRegistry
    from app.main import create_app
    from app.warehouse import api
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
    with Warehouse(path.name, root) as w:
        assert w.connection.execute("SELECT count(*) FROM fact_orders").fetchone()[0] == 30
        assert w.connection.execute("SELECT count(*) FROM dim_product").fetchone()[0] == 5
        inventory = w.connection.execute("SELECT * FROM fact_inventory").df()
        w.connection.execute("DROP VIEW fact_inventory")
        w.connection.register("fact_inventory", inventory.iloc[1:])
        result = evaluate(w, "stockout_rate", date(2024, 1, 1), date(2024, 2, 1))
        assert result["status"] == "data_quality_limited"
        assert any("observations are missing" in warning for warning in result["warnings"])
        assert (
            w.connection.execute("SELECT current_setting('enable_external_access')").fetchone()[0]
            is False
        )
        assert w.connection.execute("SELECT current_setting('threads')").fetchone()[0] == 2
        with pytest.raises(duckdb.Error):
            w.connection.execute("SELECT * FROM read_csv_auto('/etc/passwd')")
        timer = Timer(0.05, w.connection.interrupt)
        timer.start()
        try:
            with pytest.raises(duckdb.InterruptException):
                w.connection.execute(
                    "SELECT sum(a.i*b.i) FROM range(1000000) a(i), range(1000000) b(i)"
                ).fetchone()
        finally:
            timer.cancel()
    monkeypatch.setattr(api, "Warehouse", lambda snapshot: Warehouse(snapshot, root))
    monkeypatch.setattr(api, "LocalSnapshotRegistry", lambda _: LocalSnapshotRegistry(root))
    monkeypatch.setattr(api, "list_approved", lambda **_: [{"dataset_id": path.name}])
    from app.engines.contracts import EngineInput, ExecutionContext, ResourceBudget
    from app.warehouse import engines

    monkeypatch.setattr(
        engines, "Warehouse", lambda snapshot, **kwargs: Warehouse(snapshot, root, **kwargs)
    )
    context = ExecutionContext(
        tenant_id="local",
        snapshot_id=path.name,
        as_of=datetime.now(UTC),
        metric_version="1.0",
        policy_version="local",
        budget=ResourceBudget(),
    )
    request = EngineInput(
        context=context,
        parameters={"metric_id": "gross_sales", "start": "2024-01-01", "end": "2024-02-01"},
    )
    output = engines.MetricEngine().execute(request)
    assert output.status == "complete" and output.result["value"] > 0 and output.evidence
    blocked = request.model_copy(
        update={"context": context.model_copy(update={"tenant_id": "other"})}
    )
    assert engines.MetricEngine().execute(blocked).status == "failed"
    with TestClient(create_app()) as client:
        params = {"snapshot": path.name, "start": "2024-01-01", "end": "2024-02-01"}
        assert client.get("/api/v1/datasets").json()[0]["dataset_id"] == path.name
        assert len(client.get("/api/v1/metrics").json()) == 15
        assert client.get("/api/v1/metrics/gross_sales").json()["required_fields"]
        assert client.get("/api/v1/metrics/unknown").status_code == 404
        capabilities = client.get(f"/api/v1/datasets/{path.name}/capabilities").json()
        assert capabilities["currency"] == "INR" and capabilities["metrics"]["gross_sales"]
        assert not capabilities["metrics"]["marketing_roi"]
        assert (
            client.get(
                "/api/v1/datasets/00000000-0000-4000-8000-000000000001/capabilities"
            ).status_code
            == 404
        )
        response = client.get("/api/v1/metrics/gross_sales/evaluate", params=params)
        assert response.status_code == 200 and response.json()["value"] > 0
        assert client.get("/api/v1/metrics/unknown/evaluate", params=params).status_code == 404
        assert (
            client.get(
                "/api/v1/metrics/gross_sales/groups",
                params={**params, "dimension": "region;drop table x"},
            ).status_code
            == 400
        )
        assert (
            client.get(
                "/api/v1/metrics/gross_sales/series", params={**params, "grain": "day"}
            ).status_code
            == 200
        )
        assert (
            client.get(
                "/api/v1/metrics/gross_sales/groups",
                params={**params, "dimension": "region", "limit": 101},
            ).status_code
            == 422
        )
        grouped_response = client.get(
            "/api/v1/metrics/gross_sales/groups", params={**params, "dimension": "region"}
        )
        assert grouped_response.status_code == 200
        ascending = client.get(
            "/api/v1/metrics/gross_sales/groups",
            params={**params, "dimension": "region", "sort": "value_asc"},
        ).json()["rows"]
        assert [row["value"] for row in ascending] == sorted(row["value"] for row in ascending)
        assert (
            client.get(
                "/api/v1/metrics/gross_sales/groups",
                params={**params, "dimension": "region", "sort": "value_desc; DROP TABLE x"},
            ).status_code
            == 400
        )
        assert sum(row["value"] for row in grouped_response.json()["rows"]) == pytest.approx(
            response.json()["value"]
        )
        for metric in ("payment_success_rate", "conversion_rate", "stockout_rate"):
            overall = client.get(f"/api/v1/metrics/{metric}/evaluate", params=params).json()
            grouped_rates = client.get(
                f"/api/v1/metrics/{metric}/groups", params={**params, "dimension": "region"}
            )
            assert grouped_rates.status_code == 200
            rows = grouped_rates.json()["rows"]
            assert sum(row["numerator"] for row in rows) == overall["numerator"]
            assert sum(row["denominator"] for row in rows) == overall["denominator"]
        injection = client.get(
            "/api/v1/metrics/gross_sales/groups",
            params={
                **params,
                "dimension": "region",
                "filter_dimension": "region",
                "filter_value": "North' OR 1=1 --",
            },
        )
        assert injection.status_code == 200 and injection.json()["rows"] == []
        comparison = client.get("/api/v1/metrics/gross_sales/comparison", params=params)
        assert comparison.status_code == 200 and comparison.json()["previous"]["value"] is None
        assert (
            client.get(
                "/api/v1/metrics/gross_sales/comparison", params={**params, "mode": "bad"}
            ).status_code
            == 400
        )
        LocalSnapshotRegistry(root).revoke(path.name)
        assert client.get("/api/v1/metrics/gross_sales/evaluate", params=params).status_code == 404


def test_uci_cancellations_currency_and_capabilities():
    conn = duckdb.connect()
    rows = pd.DataFrame(
        [
            ("100", 2, 10.0, datetime(2024, 1, 4), "UK", "sku1", "u1"),
            ("C100", -1, 5.0, datetime(2024, 1, 5), "UK", "sku1", "u1"),
            ("99", 1, 2.0, datetime(2023, 12, 3), "UK", "sku1", "u1"),
        ],
        columns=[
            "invoice",
            "quantity",
            "unit_price",
            "invoice_date",
            "country",
            "stock_code",
            "customer_id",
        ],
    )
    conn.register("fact_transactions", rows)
    w = SimpleNamespace(
        connection=conn,
        currency="GBP",
        snapshot="uci_fixture",
        manifest={
            "dataset_version": "1",
            "tables": {"transactions": {"sha256": "0" * 64}},
            "ingested_at": "2024-02-01T00:00:00+00:00",
        },
    )

    def calc(metric):
        return evaluate(
            w, metric, date(2024, 1, 1), date(2024, 2, 1), datetime(2024, 3, 1, tzinfo=UTC)
        )

    assert calc("gross_sales")["value"] == 20
    assert calc("net_revenue")["value"] == 15
    assert calc("order_volume")["value"] == 1
    assert calc("average_order_value")["value"] == 20
    assert calc("gross_sales")["currency"] == "GBP"
    assert calc("gross_profit")["status"] == "unavailable"
    assert calc("customer_retention_rate")["value"] == 1
    assert calc("customer_churn_rate")["value"] == 0
    from app.warehouse.operations import grouped

    result = grouped(w, "net_revenue", date(2024, 1, 1), date(2024, 2, 1), "country")
    assert result["rows"][0]["value"] == 15
    assert result["currency"] == "GBP"
    assert (
        evaluate(
            w, "gross_sales", date(2024, 1, 1), date(2024, 2, 1), datetime(2024, 1, 15, tzinfo=UTC)
        )["status"]
        == "unavailable"
    )
    conn.close()


def test_controlled_ingestion_adapters(tmp_path, monkeypatch):
    import json

    import pyarrow as pa

    from app.datasets import ingestion, storage
    from app.datasets.registry import LocalSnapshotRegistry

    schema = pa.schema([("id", pa.int64()), ("label", pa.string())])
    frame = pd.DataFrame({"id": [1, 2], "label": ["a", "b"]})
    frame.to_csv(tmp_path / "source.csv", index=False)
    frame.to_json(tmp_path / "source.json", orient="records")
    frame.to_excel(tmp_path / "source.xlsx", index=False)
    frame.to_parquet(tmp_path / "source.parquet", index=False)
    for name in ("source.csv", "source.json", "source.xlsx", "source.parquet"):
        table, checksum = ingestion.local_file(tmp_path, name, schema)
        assert table.num_rows == 2 and len(checksum) == 64
    with pytest.raises(ValueError, match="types do not match"):
        ingestion.local_file(
            tmp_path, "source.csv", pa.schema([("id", pa.int64()), ("label", pa.int64())])
        )
    with pytest.raises((ValueError, FileNotFoundError)):
        ingestion.local_file(tmp_path, "../outside.csv", schema)
    conn = duckdb.connect(config={"enable_external_access": "false"})
    conn.register("approved_relation", frame)
    table, _ = ingestion.configured_sql(conn, "approved_relation", schema)
    assert table.to_pydict() == {"id": [1, 2], "label": ["a", "b"]}
    with pytest.raises(ValueError):
        ingestion.configured_sql(conn, "approved_relation; DROP TABLE x", schema)
    table, _ = ingestion.configured_api(
        lambda: json.dumps(frame.to_dict(orient="records")).encode(), schema
    )
    assert table.num_rows == 2
    monkeypatch.setattr(storage, "ROOT", tmp_path)
    monkeypatch.setattr(storage, "OUTPUT", tmp_path / "processed")
    source = ingestion.Source(
        "fixture",
        "local fixture",
        schema,
        lambda: ingestion.local_file(tmp_path, "source.csv", schema),
    )
    path, manifest = ingestion.ingest(source)
    assert manifest["tables"]["records"]["rows"] == 2
    replay, replay_manifest = ingestion.ingest(source)
    assert replay == path and replay_manifest["dataset_version"] == "1"
    frame.loc[0, "label"] = "changed"
    frame.to_csv(tmp_path / "source.csv", index=False)
    next_path, next_manifest = ingestion.ingest(source)
    assert next_path != path and next_manifest["dataset_version"] == "2"
    assert (
        LocalSnapshotRegistry(tmp_path / "processed").open(path.name)[1]["source_id"] == "fixture"
    )
    broken = ingestion.Source("broken", "fixture", schema, source.reader)
    with monkeypatch.context() as scoped:

        def fail_write(*args, **kwargs):
            raise OSError("simulated interrupted write")

        scoped.setattr(ingestion.pq, "write_table", fail_write)
        with pytest.raises(OSError, match="interrupted write"):
            ingestion.ingest(broken)
    assert not list((tmp_path / "processed").glob(".staging-*"))
    assert not list((tmp_path / "processed").glob(".ingestion-*.lock"))
    from app.engines.contracts import EngineInput, ExecutionContext, ResourceBudget
    from app.warehouse.engines import IngestionEngine

    context = ExecutionContext(
        tenant_id="local",
        snapshot_id=path.name,
        as_of=datetime.now(UTC),
        metric_version="1.0",
        policy_version="local",
        budget=ResourceBudget(),
    )
    output = IngestionEngine({"fixture": source}).execute(
        EngineInput(context=context, parameters={"source_id": "fixture"})
    )
    assert output.status == "complete" and output.result["dataset_id"] == next_path.name
    conn.close()


def test_time_series_comparisons_and_maturity(golden_warehouse):
    from app.warehouse.operations import compare, series

    w = golden_warehouse
    cutoff = datetime(2024, 3, 1, tzinfo=UTC)
    values = series(w, "gross_sales", date(2024, 1, 3), date(2024, 1, 11), "week", cutoff)
    assert len(values) == 2
    assert all(x["status"] == "partial" for x in values)
    assert sum(x["value"] for x in values) == 43
    assert len(series(w, "gross_sales", date(2024, 1, 1), date(2024, 4, 1), "month", cutoff)) == 3
    assert len(series(w, "gross_sales", date(2024, 1, 1), date(2024, 7, 1), "quarter", cutoff)) == 2
    assert len(series(w, "gross_sales", date(2023, 1, 1), date(2025, 1, 1), "year", cutoff)) == 2
    comparison = compare(
        w, "gross_sales", date(2024, 1, 1), date(2024, 2, 1), cutoff, "month_over_month"
    )
    assert comparison["current"]["value"] == 43 and comparison["previous"]["value"] == 0
    assert comparison["percentage_change"] is None
    annual = compare(w, "gross_sales", date(2024, 1, 1), date(2024, 2, 1), cutoff, "year_over_year")
    assert annual["previous"]["time_window"]["start"] == "2023-01-01"
    with pytest.raises(ValueError):
        series(w, "gross_sales", date(2024, 1, 1), date(2024, 8, 1), "day")
    with pytest.raises(ValueError):
        series(w, "gross_sales", date(2024, 1, 1), date(2024, 2, 1), "invalid")
    with pytest.raises(ValueError):
        compare(w, "gross_sales", date(2024, 1, 1), date(2024, 2, 1), cutoff, "invalid")
    immature = evaluate(
        w, "return_rate", date(2024, 1, 1), date(2024, 2, 1), datetime(2024, 1, 20, tzinfo=UTC)
    )
    assert immature["value"] is None and immature["status"] == "insufficient_observations"
    w.manifest["date_start"] = "2024-01-01"
    w.manifest["date_end_exclusive"] = "2024-02-01"
    missing = evaluate(w, "gross_sales", date(2023, 1, 1), date(2023, 2, 1), cutoff)
    assert missing["status"] == "insufficient_observations" and missing["value"] is None
    retention = evaluate(w, "customer_retention_rate", date(2024, 1, 1), date(2024, 2, 1), cutoff)
    assert retention["status"] == "insufficient_observations"


def test_observed_corruption_is_flagged_not_silently_repaired(golden_warehouse):
    w = golden_warehouse
    original = w.connection.execute("SELECT * FROM fact_orders").df()
    duplicate = pd.concat([original, original.loc[original.order_id == "a"]], ignore_index=True)
    w.connection.unregister("fact_orders")
    w.connection.register("fact_orders", duplicate)
    w.manifest["validation"] = {"status": "failed", "issues": ["duplicate order keys"]}
    result = evaluate(
        w, "gross_sales", date(2024, 1, 1), date(2024, 2, 1), datetime(2024, 3, 1, tzinfo=UTC)
    )
    assert result["value"] == 78 and result["status"] == "data_quality_limited"
    assert result["warnings"]
    missing = original.loc[original.order_id != "b"]
    w.connection.unregister("fact_orders")
    w.connection.register("fact_orders", missing)
    w.manifest["validation"]["issues"] = ["missing order"]
    result = evaluate(
        w, "gross_sales", date(2024, 1, 1), date(2024, 2, 1), datetime(2024, 3, 1, tzinfo=UTC)
    )
    assert result["value"] == 35 and result["status"] == "data_quality_limited"


def test_kolkata_day_boundary_is_half_open(golden_warehouse):
    w = golden_warehouse
    records = pd.DataFrame(
        [
            (
                "before",
                "u1",
                datetime(2023, 12, 31, 18, 29, tzinfo=UTC),
                "completed",
                datetime(2023, 12, 31, 18, 29, tzinfo=UTC),
            ),
            (
                "inside",
                "u2",
                datetime(2023, 12, 31, 18, 30, tzinfo=UTC),
                "completed",
                datetime(2023, 12, 31, 18, 30, tzinfo=UTC),
            ),
            (
                "after",
                "u3",
                datetime(2024, 1, 1, 18, 30, tzinfo=UTC),
                "completed",
                datetime(2024, 1, 1, 18, 30, tzinfo=UTC),
            ),
        ],
        columns=["order_id", "customer_id", "ordered_at", "status", "available_at"],
    )
    w.connection.unregister("fact_orders")
    w.connection.register("fact_orders", records)
    result = evaluate(
        w, "order_volume", date(2024, 1, 1), date(2024, 1, 2), datetime(2024, 1, 3, tzinfo=UTC)
    )
    assert result["value"] == 1
