import importlib.util
import json
from dataclasses import replace
from datetime import date, datetime
from pathlib import Path

import duckdb
import openpyxl
import pandas as pd
import pyarrow.parquet as pq
import pytest

from app.datasets import audit, storage, uci
from app.datasets.access import count_rows
from app.datasets.config import GenerationConfig
from app.datasets.registry import LocalSnapshotRegistry
from app.datasets.synthetic import generate
from app.datasets.validation import KEYS, validate

_scenario_path = Path(__file__).resolve().parents[2] / "experiments" / "scenarios" / "corruption.py"
_spec = importlib.util.spec_from_file_location("offline_corruption", _scenario_path)
corruption = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(corruption)


@pytest.fixture
def config():
    return GenerationConfig(
        orders=60, customers=30, products=8, start=date(2024, 1, 1), end=date(2024, 3, 1), seed=42
    )


def test_generator_reproducibility_and_integrity(config):
    first, second = generate(config), generate(config)
    assert set(first) == set(KEYS)
    assert validate(first)["status"] == "passed"
    for name in first:
        pd.testing.assert_frame_equal(first[name], second[name])
    changed = generate(replace(config, seed=43))
    assert not first["orders"].equals(changed["orders"])
    assert validate(changed)["status"] == "passed"


def test_baseline_stock_configuration_reaches_inventory(config):
    data = generate(replace(config, baseline_stock=100))
    first_day = data["inventory"]["day"].min()
    assert (
        data["inventory"].loc[data["inventory"]["day"] == first_day, "opening_units"] == 100
    ).all()
    assert len(data["orders"]) == config.orders
    assert validate(data)["status"] == "passed"


def test_basket_discounts_and_payments_reconcile(config):
    data = generate(replace(config, orders=300, customers=100, products=30))
    items, orders, payments = data["order_items"], data["orders"], data["payments"]
    sizes = items.groupby("order_id").size()
    assert (sizes == 1).any() and (sizes > 1).any()
    assert (items.quantity > 1).any()
    allocated = items.groupby("order_id").allocated_order_discount.sum().reindex(orders.order_id)
    assert (allocated.to_numpy() * 100).round().astype(int).tolist() == (
        orders.order_discount.to_numpy() * 100
    ).round().astype(int).tolist()
    gross_paise = (items.quantity * (items.unit_price * 100).round().astype(int)).astype(int)
    discount_paise = (items.discount * 100).round().astype(int)
    totals = (gross_paise - discount_paise).groupby(items.order_id).sum()
    assert (
        (payments.amount * 100).round().astype(int).to_numpy()
        == payments.order_id.map(totals).to_numpy()
    ).all()
    assert validate(data)["status"] == "passed"


def test_integrity_rejects_injected_duplicate(config):
    data = generate(config)
    data["orders"] = pd.concat([data["orders"], data["orders"].iloc[[0]]], ignore_index=True)
    report = validate(data)
    assert report["status"] == "failed"
    assert any("duplicate keys" in issue for issue in report["issues"])


def test_integrity_rejects_purchase_at_stockout(config):
    data = generate(config)
    line = data["order_items"].iloc[0]
    order = data["orders"].iloc[0]
    day = order.ordered_at.tz_convert("Asia/Kolkata").date()
    mask = (
        (data["inventory"].product_id == line.product_id)
        & (data["inventory"].region == order.region)
        & (pd.to_datetime(data["inventory"].day).dt.date == day)
    )
    assert mask.sum() == 1
    data["inventory"].loc[mask, "available_units"] = 0
    assert any("stockouts" in issue for issue in validate(data)["issues"])


def test_inventory_conservation_detects_corruption(config):
    data = generate(config)
    inventory = data["inventory"]
    assert (
        inventory.opening_units + inventory.replenished_units - inventory.sold_units
        == inventory.closing_units
    ).all()
    assert (inventory.closing_units >= 0).all()
    assert inventory.replenished_units.sum() > 0
    data["inventory"].loc[0, "closing_units"] += 1
    assert any("inventory conservation" in issue for issue in validate(data)["issues"])


def test_domain_time_and_discount_validation(config):
    data = generate(config)
    data["customers"].loc[0, "segment"] = "invalid"
    assert any("invalid segment domain" in issue for issue in validate(data)["issues"])
    data = generate(config)
    data["order_items"].loc[0, "discount"] += 1
    assert any("discount components" in issue for issue in validate(data)["issues"])
    data = generate(config)
    data["orders"]["ordered_at"] = data["orders"]["ordered_at"].astype(str)
    assert any("invalid timestamp type" in issue for issue in validate(data)["issues"])


def test_publish_parquet_and_duckdb(config, tmp_path, monkeypatch):
    monkeypatch.setattr(storage, "ROOT", tmp_path)
    monkeypatch.setattr(storage, "OUTPUT", tmp_path / "processed")
    path, manifest = storage.publish(config)
    assert manifest["validation"]["status"] == "passed"
    assert manifest["schema_version"] == "2"
    assert manifest["tables"]["orders"]["rows"] == 60
    assert storage.digest(path / "orders.parquet") == manifest["tables"]["orders"]["sha256"]
    assert (
        str(pq.read_schema(path / "order_items.parquet").field("unit_price").type)
        == "decimal128(18, 2)"
    )
    with duckdb.connect() as con:
        assert (
            con.execute(
                "SELECT COUNT(*) FROM read_parquet(?)", [str(path / "orders.parquet")]
            ).fetchone()[0]
            == 60
        )
    monkeypatch.setattr(audit, "OUTPUT", tmp_path / "processed")
    report = audit.inspect(path.name, include_profile=True)
    assert report["checksums"] == "passed" and report["duckdb_order_count"] == 60
    assert report["tables"]["orders"]["duplicate_primary_keys"] == 0
    with (path / "orders.parquet").open("ab") as handle:
        handle.write(b"tamper")
    with pytest.raises(ValueError, match="checksum mismatch"):
        audit.inspect(path.name)


def test_reject_output_escape(config, tmp_path, monkeypatch):
    root = tmp_path / "root"
    root.mkdir()
    monkeypatch.setattr(storage, "ROOT", root)
    monkeypatch.setattr(storage, "OUTPUT", tmp_path / "outside")
    with pytest.raises(ValueError, match="escapes"):
        storage.publish(config)


def test_registry_rejects_unknown_revoked_and_manifest_tampering(config, tmp_path, monkeypatch):
    monkeypatch.setattr(storage, "ROOT", tmp_path)
    monkeypatch.setattr(storage, "OUTPUT", tmp_path / "processed")
    registry = LocalSnapshotRegistry(tmp_path / "processed")
    with pytest.raises(ValueError, match="unknown or unapproved"):
        registry.open("00000000-0000-4000-8000-000000000001")
    path, _ = storage.publish(config)
    assert registry.open(path.name)[1]["dataset_id"] == path.name
    assert count_rows(registry, path.name, "orders") == config.orders
    with pytest.raises(ValueError, match="not part"):
        count_rows(registry, path.name, "../../secret")
    with (path / "manifest.json").open("a", encoding="utf-8") as handle:
        handle.write(" ")
    with pytest.raises(ValueError, match="manifest checksum mismatch"):
        registry.open(path.name)
    registry.revoke(path.name)
    with pytest.raises(ValueError, match="not approved"):
        registry.open(path.name)
    with pytest.raises(ValueError, match="not approved"):
        count_rows(registry, path.name, "orders")


def test_registry_rejects_unapproved_and_invalid_snapshot(config, tmp_path, monkeypatch):
    monkeypatch.setattr(storage, "ROOT", tmp_path)
    monkeypatch.setattr(storage, "OUTPUT", tmp_path / "processed")
    path, _ = storage.publish(config)
    registry = LocalSnapshotRegistry(tmp_path / "processed")
    registry._entry(path.name).unlink()
    with pytest.raises(ValueError, match="unknown or unapproved"):
        registry.open(path.name)
    with (path / "orders.parquet").open("ab") as handle:
        handle.write(b"modified")
    with pytest.raises(ValueError, match="checksum mismatch"):
        registry.validate_and_approve(path.name)
    assert json.loads(registry._entry(path.name).read_text())["state"] == "rejected"


def test_registry_requires_revalidation_when_rules_change(config, tmp_path, monkeypatch):
    monkeypatch.setattr(storage, "ROOT", tmp_path)
    monkeypatch.setattr(storage, "OUTPUT", tmp_path / "processed")
    path, _ = storage.publish(config)
    registry = LocalSnapshotRegistry(tmp_path / "processed")
    entry = registry._entry(path.name)
    record = json.loads(entry.read_text())
    record["rules_version"] = "obsolete"
    entry.write_text(json.dumps(record))
    with pytest.raises(ValueError, match="current validation rules"):
        registry.open(path.name)
    assert registry.validate_and_approve(path.name, revalidate=True)["state"] == "approved"
    assert registry.open(path.name)[1]["dataset_id"] == path.name


@pytest.mark.parametrize(
    "kind,expected",
    [
        ("missing", "invalid foreign keys"),
        ("duplicate", "duplicate keys"),
        ("null", None),
        ("short_history", None),
    ],
)
def test_offline_corruption_keeps_truth_out_of_runtime_manifest(
    config, tmp_path, monkeypatch, kind, expected
):
    monkeypatch.setattr(storage, "ROOT", tmp_path)
    monkeypatch.setattr(storage, "OUTPUT", tmp_path / "processed")
    base, _ = storage.publish(config)
    monkeypatch.setattr(corruption, "ROOT", tmp_path)
    monkeypatch.setattr(corruption, "OUTPUT", tmp_path / "processed")
    monkeypatch.setattr(corruption, "TRUTH", tmp_path / "truth")
    sid, report = corruption.make_variant(base.name, kind)
    if expected is None:
        assert report == {"status": "passed", "issues": []}
    else:
        assert any(expected in issue for issue in report["issues"])
    manifest = json.loads((tmp_path / "processed" / sid / "manifest.json").read_text())
    assert "scenario" not in manifest and "base_dataset_id" not in manifest
    truth = json.loads((tmp_path / "truth" / f"{sid}.json").read_text())
    assert truth["scenario"] == kind and truth["base_dataset_id"] == base.name
    registry = LocalSnapshotRegistry(tmp_path / "processed")
    assert registry.open(sid)[1]["dataset_id"] == sid
    registry_record = json.loads(registry._entry(sid).read_text())
    assert registry_record["validation_mode"] == ("with_exceptions" if expected else "clean")
    assert "scenario" not in registry_record and "base_dataset_id" not in registry_record
    if kind == "short_history":
        assert manifest["tables"]["orders"]["rows"] <= 20
        assert (
            date.fromisoformat(manifest["date_end_exclusive"])
            - date.fromisoformat(manifest["date_start"])
        ).days == 7


def test_uci_fixture_preserves_cancellations_and_missing_values(tmp_path, monkeypatch):
    raw = tmp_path / "raw"
    raw.mkdir()
    output = tmp_path / "processed"
    monkeypatch.setattr(uci, "RAW", raw)
    monkeypatch.setattr(uci, "OUTPUT", output)
    monkeypatch.setattr(uci, "ROOT", tmp_path)
    workbook = openpyxl.Workbook()
    sheet = workbook.active
    sheet.title = "period"
    sheet.append(
        [
            "Invoice",
            "StockCode",
            "Description",
            "Quantity",
            "InvoiceDate",
            "Price",
            "Customer ID",
            "Country",
        ]
    )
    sheet.append(["C123", "A", "item", -2, datetime(2010, 1, 1), 3.5, None, "UK"])
    path = raw / "fixture.xlsx"
    workbook.save(path)
    destination, manifest = uci.ingest(path)
    actual = pq.read_table(destination / "transactions.parquet").to_pylist()
    assert actual[0]["quantity"] == -2 and actual[0]["customer_id"] is None
    assert manifest["negative_quantity_rows"] == 1
    assert manifest["cancellation_invoice_rows"] == 1
    assert manifest["missing"]["customer_id"] == 1
    assert manifest["currency"] == "GBP"


def test_sessions_drive_every_order_and_follow_acquisition(config):
    data = generate(config)
    sessions, orders, customers = data["website_activity"], data["orders"], data["customers"]
    converted = sessions.dropna(subset=["converted_order_id"])
    assert len(orders) == config.orders == len(converted)
    assert len(customers) == config.customers
    assert sessions.converted_order_id.isna().any()
    linked = converted.merge(orders, left_on="converted_order_id", right_on="order_id")
    assert len(linked) == len(orders)
    assert (linked.customer_id_x == linked.customer_id_y).all()
    assert (linked.started_at < linked.ordered_at).all()
    observed = sessions.dropna(subset=["customer_id"]).merge(customers, on="customer_id")
    assert (observed.started_at >= observed.created_at).all()
    first = observed.groupby("customer_id").started_at.min()
    assert (customers.set_index("customer_id").created_at == first).all()


def test_marketing_intervention_changes_integrated_session_and_customer_records(config):
    from app.datasets.synthetic import FunnelConfig

    low = generate(config, FunnelConfig(marketing_multiplier=1, calibrate_baseline=False))
    high = generate(config, FunnelConfig(marketing_multiplier=9, calibrate_baseline=False))
    assert high["marketing"].spend.sum() > low["marketing"].spend.sum()
    for table in (low, high):
        sessions = table["website_activity"]
        converted = sessions.dropna(subset=["converted_order_id"])
        assert len(converted) == len(table["orders"])
        assert validate(table)["status"] == "passed"
    assert (high["website_activity"].channel != "organic").sum() > (
        low["website_activity"].channel != "organic"
    ).sum()
    assert len(high["customers"]) > len(low["customers"])
    assert len(high["orders"]) > len(low["orders"])


def test_inventory_timed_allocation_partial_substitution_and_abandonment():
    import numpy as np

    from app.datasets.synthetic import FunnelConfig, inventory_ledger

    controls = FunnelConfig(
        opening_stock=2, replenishment_units=0, substitution_probability=0, partial_acceptance=1
    )
    args = (
        np.array([0, 0]),
        np.array([3, 1]),
        np.array([0, 1]),
        np.array([0, 0]),
        np.array([0, 0]),
        np.array([False, False]),
    )
    result = inventory_ledger(*args, np.random.default_rng(2), 2, 1, controls)
    (
        placed,
        lines,
        opening,
        replenished,
        sold,
        closing,
        requested,
        fulfilled,
        lost,
        sub,
        stocks,
        *_,
    ) = result
    assert placed.tolist() == [True, False]
    assert lines == [(0, 0, 2)]
    assert requested.sum() == 4 and fulfilled.sum() == 2 and lost.sum() == 2
    assert stocks.sum() == 2 and sub.sum() == 0
    assert (opening + replenished - sold == closing).all() and (closing >= 0).all()
    controls = replace(controls, substitution_probability=1)
    result = inventory_ledger(*args, np.random.default_rng(2), 2, 1, controls)
    assert result[0].tolist() == [True, True]
    assert result[9].sum() == 2 and result[8].sum() == 0
    assert (result[2] + result[3] - result[4] == result[5]).all()
    # Future replenishment cannot fulfill an earlier session.
    future = replace(
        controls,
        opening_stock=0,
        replenishment_units=1,
        replenishment_interval=1,
        substitution_probability=0,
    )
    result = inventory_ledger(
        np.array([0, 0]),
        np.array([1, 1]),
        np.array([0, 1]),
        np.array([0, 0]),
        np.array([0, 1]),
        np.array([False, False]),
        np.random.default_rng(2),
        2,
        2,
        future,
    )
    assert result[0].tolist() == [False, True]
    assert result[3][0].sum() == 0 and result[3][1].sum() > 0


def test_inventory_shortage_changes_generated_purchasing_and_reconciles(config):
    from app.datasets.synthetic import FunnelConfig

    normal = FunnelConfig(calibrate_baseline=False, experience_strength=0)
    constrained = replace(
        normal,
        opening_stock=1,
        replenishment_units=0,
        substitution_probability=0,
        partial_acceptance=0.5,
    )
    good = generate(config, normal)
    bad = generate(config, constrained)
    a, b = good["website_activity"], bad["website_activity"]
    assert a.session_id.tolist() == b.session_id.tolist()
    assert a.purchase_attempt.sum() == b.purchase_attempt.sum()
    assert a.requested_units.sum() == b.requested_units.sum()
    assert b.inventory_abandoned.sum() > a.inventory_abandoned.sum()
    assert b.unfulfilled_units.sum() > a.unfulfilled_units.sum()
    assert len(bad["orders"]) < len(good["orders"])
    for tables in (good, bad):
        assert validate(tables)["status"] == "passed"
        stock = tables["inventory"]
        assert (
            stock.opening_units + stock.replenished_units - stock.sold_units == stock.closing_units
        ).all()
        assert (stock.closing_units >= 0).all()
        assert (
            stock.requested_units == stock.fulfilled_demand_units + stock.unfulfilled_demand_units
        ).all()
        assert (stock.sold_units <= stock.available_units).all()
    again = generate(config, constrained)
    for name in bad:
        pd.testing.assert_frame_equal(bad[name], again[name])
    bad["inventory"].loc[0, "unfulfilled_demand_units"] += 1
    assert any("invalid accounting" in x for x in validate(bad)["issues"])


def test_payment_disruption_and_delivery_delay_change_observed_outcomes(config):
    from app.datasets.synthetic import FunnelConfig

    normal = FunnelConfig(calibrate_baseline=False)
    disrupted = replace(normal, payment_failure_probability=0.8, retry_failure_probability=0.8)
    a, b = generate(config, normal), generate(config, disrupted)
    assert (b["payments"].status == "failed").sum() > (a["payments"].status == "failed").sum()
    assert (b["orders"].status == "cancelled").sum() > (a["orders"].status == "cancelled").sum()
    assert (b["orders"].status == "completed").sum() < (a["orders"].status == "completed").sum()
    assert validate(a)["status"] == validate(b)["status"] == "passed"
    delayed = generate(config, replace(normal, delivery_extra_days=10, late_return_increase=0.5))
    assert (delayed["logistics"].delivered_at > delayed["logistics"].promised_at).sum() > (
        a["logistics"].delivered_at > a["logistics"].promised_at
    ).sum()
    assert len(delayed["returns"]) > len(a["returns"])
    assert validate(delayed)["status"] == "passed"


def test_price_change_reduces_actual_purchasing(config):
    from app.datasets.synthetic import FunnelConfig

    normal = FunnelConfig(calibrate_baseline=False)
    a = generate(config, normal)
    b = generate(config, replace(normal, price_multiplier=2))
    assert len(b["orders"]) < len(a["orders"])
    assert b["products"].list_price.mean() > a["products"].list_price.mean()
    assert validate(a)["status"] == validate(b)["status"] == "passed"


def test_regional_demand_intervention_is_scoped_to_requested_window(config):
    from app.datasets.synthetic import FunnelConfig

    normal = FunnelConfig(calibrate_baseline=False, experience_strength=0)
    changed = replace(
        normal,
        demand_region="North",
        demand_multiplier=0.0,
        intervention_start_day=10,
        intervention_end_day=40,
    )
    a, b = generate(config, normal), generate(config, changed)
    start = pd.Timestamp(config.start, tz="Asia/Kolkata").tz_convert("UTC")

    def count(table, region, inside):
        o = table["orders"]
        day = (o.ordered_at - start).dt.total_seconds() / 86400
        window = (day >= 10) & (day < 40)
        return int(((o.region == region) & (window if inside else ~window)).sum())

    assert count(a, "North", True) > 0 and count(b, "North", True) == 0
    assert count(a, "North", False) == count(b, "North", False)
    assert count(a, "South", True) == count(b, "South", True)


def test_validation_rejects_session_customer_and_payment_chronology_corruption(config):
    original = generate(config)
    data = {name: frame.copy() for name, frame in original.items()}
    linked = data["website_activity"].converted_order_id.notna()
    row = data["website_activity"].index[linked][0]
    old = data["website_activity"].at[row, "customer_id"]
    alternative = data["customers"].loc[data["customers"].customer_id != old, "customer_id"].iloc[0]
    data["website_activity"].at[row, "customer_id"] = alternative
    assert any(
        "conversion customer differs" in x for x in validate(data, require_v2=True)["issues"]
    )
    data = {name: frame.copy() for name, frame in original.items()}
    data["website_activity"].at[row, "started_at"] = pd.Timestamp("2020-01-01", tz="UTC")
    assert any(
        "session before customer creation" in x for x in validate(data, require_v2=True)["issues"]
    )
    data = {name: frame.copy() for name, frame in original.items()}
    data["website_activity"].at[row, "converted_order_id"] = None
    assert any(
        "orders missing conversion sessions" in x for x in validate(data, require_v2=True)["issues"]
    )


def test_prior_experience_changes_repeat_purchasing_without_future_delivery_leakage():
    from app.datasets.synthetic import FunnelConfig

    config = GenerationConfig(
        orders=1500,
        customers=150,
        products=100,
        start=date(2023, 1, 1),
        end=date(2024, 1, 1),
        seed=42,
    )
    base = FunnelConfig(
        calibrate_baseline=False,
        acquisition_probability=0.05,
        payment_failure_probability=0.7,
        retry_failure_probability=0.7,
        experience_strength=0,
    )
    neutral = generate(config, base)
    feedback = generate(config, replace(base, experience_strength=1))
    assert (
        feedback["website_activity"].purchase_attempt.sum()
        < neutral["website_activity"].purchase_attempt.sum()
    )
    assert (feedback["website_activity"].prior_experience < 0).any()
    assert feedback["website_activity"].days_since_last_purchase.notna().any()
    delayed = generate(config, replace(base, experience_strength=1, delivery_extra_days=20))
    early = feedback["website_activity"].started_at < feedback[
        "website_activity"
    ].started_at.min() + pd.Timedelta(days=1)
    assert (
        feedback["website_activity"].loc[early, "purchase_attempt"].tolist()
        == delayed["website_activity"].loc[early, "purchase_attempt"].tolist()
    )
    assert validate(feedback)["status"] == "passed"


def test_no_intervention_control_preserves_all_observations(config, tmp_path, monkeypatch):
    monkeypatch.setattr(storage, "ROOT", tmp_path)
    monkeypatch.setattr(storage, "OUTPUT", tmp_path / "processed")
    baseline, _ = storage.publish(config)
    monkeypatch.setattr(corruption, "ROOT", tmp_path)
    monkeypatch.setattr(corruption, "OUTPUT", tmp_path / "processed")
    monkeypatch.setattr(corruption, "TRUTH", tmp_path / "truth")
    sid, report = corruption.make_variant(baseline.name, "null")
    assert report["status"] == "passed"
    for table in KEYS:
        a = pd.read_parquet(baseline / f"{table}.parquet").drop(columns="snapshot_id")
        b = pd.read_parquet(tmp_path / "processed" / sid / f"{table}.parquet").drop(
            columns="snapshot_id"
        )
        pd.testing.assert_frame_equal(a, b, check_dtype=False)


def test_discount_controls_affect_purchase_and_reconcile(config):
    from app.datasets.synthetic import FunnelConfig

    control = FunnelConfig(calibrate_baseline=False)
    baseline = generate(config, control)
    discounted = generate(
        config,
        replace(
            control,
            item_discount_probability=0.8,
            order_discount_probability=0.8,
            discount_rate=0.4,
        ),
    )
    assert len(discounted["orders"]) > len(baseline["orders"])
    assert discounted["order_items"].discount.sum() > baseline["order_items"].discount.sum()
    assert validate(discounted)["status"] == "passed"


def test_refund_validation_caps_partial_quantity(config):
    data = generate(replace(config, orders=300, customers=100, products=30))
    returned = data["returns"]
    items = data["order_items"]
    joined = returned.merge(items, on=["order_id", "line_no"], suffixes=("_return", "_sold"))
    partial = joined[joined.quantity_return < joined.quantity_sold]
    assert len(partial) > 0
    row = partial.iloc[0]
    idx = returned.index[returned.return_id == row.return_id][0]
    returned.loc[idx, "refund_amount"] = float(row.quantity_sold * row.unit_price - row.discount)
    assert any("refunds exceed purchase" in x for x in validate(data)["issues"])


def test_validator_rejects_missing_nullable_field_and_numeric_strings(config):
    tables = generate(config)
    tables["website_activity"] = tables["website_activity"].drop(columns="converted_order_id")
    assert any("missing columns" in x for x in validate(tables)["issues"])
    tables = generate(config)
    tables["order_items"]["unit_price"] = tables["order_items"].unit_price.astype(str)
    assert any("invalid numeric type" in x for x in validate(tables)["issues"])


def test_validator_rejects_nonintegral_quantity(config):
    data = generate(config)
    data["order_items"]["quantity"] = data["order_items"].quantity.astype(float)
    data["order_items"].loc[0, "quantity"] += 0.5
    assert any("nonintegral values" in x for x in validate(data)["issues"])
