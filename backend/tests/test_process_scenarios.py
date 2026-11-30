"""Observable tests for process-level scenario variants."""

import importlib.util
from datetime import date
from pathlib import Path

import pandas as pd
import pytest

from app.datasets.config import GenerationConfig
from app.datasets.synthetic import FunnelConfig, generate
from app.datasets.validation import validate

path = Path(__file__).resolve().parents[2] / "experiments" / "scenarios" / "process.py"
spec = importlib.util.spec_from_file_location("process_scenarios", path)
process = importlib.util.module_from_spec(spec)
import sys

sys.modules[spec.name] = process
spec.loader.exec_module(process)


@pytest.fixture(scope="module")
def baseline():
    config = GenerationConfig(
        orders=500,
        customers=150,
        products=30,
        start=date(2024, 1, 1),
        end=date(2024, 3, 1),
        seed=42,
    )
    return config, generate(config, FunnelConfig(calibrate_baseline=False))


@pytest.mark.parametrize("number", [1, 2, 3, 4, 6, 8, 9, 13])
def test_observable_process_scenarios(number, baseline):
    config, control = baseline
    controls = process.definitions()[number].controls
    if number == 1:
        from dataclasses import replace

        controls = replace(controls, experience_strength=0)
        control = generate(config, FunnelConfig(calibrate_baseline=False, experience_strength=0))
    scenario = generate(config, controls)
    assert validate(scenario)["status"] == "passed"
    a, b = control["orders"], scenario["orders"]

    def completed_sales(tables):
        orders = tables["orders"]
        items = tables["order_items"]
        eligible = set(orders.loc[orders.status == "completed", "order_id"])
        lines = items[items.order_id.isin(eligible)]
        return (lines.quantity * lines.unit_price - lines.discount).sum()

    if number == 1:
        assert (b.region == "North").sum() < (a.region == "North").sum()
        start = pd.Timestamp(config.start, tz="Asia/Kolkata").tz_convert("UTC")

        def other_regions_outside_frame(df):
            day = (df.ordered_at - start).dt.total_seconds() / 86400
            return ((df.region != "North") & (day >= 10) & (day < 40)).sum()

        assert other_regions_outside_frame(a) == other_regions_outside_frame(b)

        def window_sales(tables, region):
            orders = tables["orders"]
            day = (orders.ordered_at - start).dt.total_seconds() / 86400
            eligible = orders[(day >= 10) & (day < 40) & (orders.status == "completed")]
            selected = (
                eligible[eligible.region == region]
                if region == "North"
                else eligible[eligible.region != "North"]
            )
            lines = tables["order_items"]
            lines = lines[lines.order_id.isin(selected.order_id)]
            return (lines.quantity * lines.unit_price - lines.discount).sum()

        north_change = window_sales(scenario, "North") / window_sales(control, "North")
        other_change = window_sales(scenario, "Other") / window_sales(control, "Other")
        assert north_change < 0.5 and north_change < other_change
    if number in {2, 13}:
        assert (
            scenario["website_activity"].unfulfilled_units.sum()
            > control["website_activity"].unfulfilled_units.sum()
        )
        assert len(b) < len(a)
        assert completed_sales(scenario) < completed_sales(control)
    if number in {3, 13}:

        def card_failure_rate(t):
            p = t["payments"]
            card = p[p.gateway == "card"]
            return (card.status == "failed").mean()

        assert card_failure_rate(scenario) > card_failure_rate(control)
        if number == 3:
            assert (b.status == "cancelled").sum() > (a.status == "cancelled").sum()
            assert completed_sales(scenario) < completed_sales(control)
    if number == 4:
        assert scenario["marketing"].spend.sum() < control["marketing"].spend.sum()
        assert (scenario["website_activity"].channel != "organic").sum() < (
            control["website_activity"].channel != "organic"
        ).sum()
        assert len(scenario["customers"]) < len(control["customers"])
        assert len(b) < len(a)
    if number == 6:
        assert len(scenario["returns"]) > len(control["returns"])

        def fashion_returns(tables):
            returned = tables["returns"].merge(
                tables["order_items"][["order_id", "line_no", "product_id"]],
                on=["order_id", "line_no"],
            )
            returned = returned.merge(
                tables["products"][["product_id", "category"]], on="product_id"
            )
            return (returned.category == "fashion").sum()

        assert fashion_returns(scenario) > fashion_returns(control)
        assert scenario["returns"].refund_amount.sum() > control["returns"].refund_amount.sum()
        assert (
            completed_sales(scenario) - scenario["returns"].refund_amount.sum()
            < completed_sales(control) - control["returns"].refund_amount.sum()
        )
    if number == 8:
        assert scenario["products"].list_price.mean() > control["products"].list_price.mean()
        products = scenario["products"].merge(
            control["products"], on="product_id", suffixes=("_scenario", "_control")
        )
        assert (
            products.loc[products.category_scenario != "fashion", "list_price_scenario"]
            == products.loc[products.category_scenario != "fashion", "list_price_control"]
        ).all()
        assert (
            products.loc[products.category_scenario == "fashion", "list_price_scenario"]
            > products.loc[products.category_scenario == "fashion", "list_price_control"]
        ).all()
        assert len(b) < len(a)
        assert completed_sales(scenario) != completed_sales(control)
    if number == 9:
        x, y = scenario["logistics"], control["logistics"]
        assert (x.delivered_at > x.promised_at).sum() > (y.delivered_at > y.promised_at).sum()


def test_segment_composition_scenario(baseline):
    config, control = baseline
    scenario = generate(config, process.definitions()[10].controls)
    assert (scenario["customers"].segment == "new").mean() > (
        control["customers"].segment == "new"
    ).mean()

    def rates(tables):
        sessions = tables["website_activity"].merge(
            tables["customers"][["customer_id", "segment"]], on="customer_id"
        )
        return sessions.purchase_attempt.mean(), sessions.groupby("segment").purchase_attempt.mean()

    overall_a, segments_a = rates(control)
    overall_b, segments_b = rates(scenario)
    assert overall_b < overall_a
    assert ((segments_a - segments_b).abs() < 0.06).all()
    assert validate(scenario)["status"] == "passed"


def test_recurring_card_incidents_occur_in_both_windows(baseline):
    config, control = baseline
    scenario = generate(config, process.definitions()[16].controls)
    start = pd.Timestamp(config.start, tz="Asia/Kolkata").tz_convert("UTC")

    def failures(data, lo, hi):
        p = data["payments"]
        day = (p.attempted_at - start).dt.total_seconds() / 86400
        return int(
            ((day >= lo) & (day < hi) & (p.gateway == "card") & (p.status == "failed")).sum()
        )

    assert failures(scenario, 5, 15) > failures(control, 5, 15)
    assert failures(scenario, 35, 45) > failures(control, 35, 45)
    assert failures(scenario, 15, 35) == failures(control, 15, 35)
    payments = scenario["payments"]
    day = (payments.attempted_at - start).dt.total_seconds() / 86400
    first = payments[(day >= 5) & (day < 15) & (payments.gateway == "card")]
    second = payments[(day >= 35) & (day < 45) & (payments.gateway == "card")]
    assert (first.status == "failed").mean() > (second.status == "failed").mean()
    assert validate(scenario)["status"] == "passed"


def test_seasonal_response_changes_observed_conversion():
    config = GenerationConfig(
        orders=1500,
        customers=400,
        products=80,
        start=date(2023, 1, 1),
        end=date(2024, 1, 1),
        seed=42,
    )
    control = generate(config, FunnelConfig(calibrate_baseline=False))
    seasonal = generate(config, process.definitions()[7].controls)
    start = pd.Timestamp(config.start, tz="Asia/Kolkata").tz_convert("UTC")

    def contrast(tables):
        s = tables["website_activity"]
        day = (s.started_at - start).dt.total_seconds() / 86400
        spring, autumn = (day >= 45) & (day < 135), (day >= 225) & (day < 315)
        return s.loc[spring, "purchase_attempt"].mean() - s.loc[autumn, "purchase_attempt"].mean()

    assert contrast(seasonal) > contrast(control) + 0.1
    assert validate(seasonal)["status"] == "passed"


def test_common_cause_association_is_not_marketing_effect():
    from dataclasses import replace

    config = GenerationConfig(
        orders=1500,
        customers=400,
        products=80,
        start=date(2023, 1, 1),
        end=date(2024, 1, 1),
        seed=42,
    )
    controls = process.definitions()[14].controls
    data = generate(config, controls)
    changed_spend = generate(config, replace(controls, marketing_multiplier=4))
    assert (data["website_activity"].channel == "organic").all()
    pd.testing.assert_frame_equal(data["orders"], changed_spend["orders"])
    spend = data["marketing"].groupby("day").spend.sum()
    day = data["orders"].ordered_at.dt.tz_convert("Asia/Kolkata").dt.date
    orders = day.value_counts().reindex(spend.index, fill_value=0)
    weekly = pd.DataFrame({"spend": spend.to_numpy(), "orders": orders.to_numpy()})
    weekly = weekly.groupby(weekly.index // 14).sum()
    assert weekly.corr().loc["spend", "orders"] > 0.3
    assert validate(data)["status"] == "passed"


def test_insufficient_evidence_scenario_has_anomaly_and_equivalent_mechanisms(baseline):
    config, control = baseline
    scenario = generate(config, process.definitions()[18].controls)
    alternative = generate(config, process.insufficient_evidence_alternative())
    for name in scenario:
        pd.testing.assert_frame_equal(scenario[name], alternative[name])
    assert (scenario["orders"].region == "North").sum() < (
        control["orders"].region == "North"
    ).sum()
    assert validate(scenario)["status"] == "passed"


@pytest.mark.parametrize("seed", [42, 43])
def test_simpsons_paradox_reverses_aggregate_and_regional_rates(seed):
    config = GenerationConfig(
        orders=5000,
        customers=1500,
        products=150,
        start=date(2023, 1, 1),
        end=date(2024, 1, 1),
        seed=seed,
    )
    tables = generate(config, process.definitions()[15].controls)
    s = tables["website_activity"].dropna(subset=["customer_id"]).copy()
    start = pd.Timestamp(config.start, tz="Asia/Kolkata").tz_convert("UTC")
    s["later"] = ((s.started_at - start).dt.total_seconds() / 86400) >= 180
    rates = s.groupby(["later", "region"]).purchase_attempt.mean().unstack()
    overall = s.groupby("later").purchase_attempt.mean()
    assert overall[True] < overall[False]
    assert rates.loc[True, "North"] > rates.loc[False, "North"]
    assert rates.loc[True, "South"] > rates.loc[False, "South"]
    assert validate(tables)["status"] == "passed"


def test_churn_scenario_reduces_loyal_repeat_purchasing():
    from dataclasses import replace

    config = GenerationConfig(
        orders=4000,
        customers=600,
        products=120,
        start=date(2023, 1, 1),
        end=date(2024, 1, 1),
        seed=42,
    )
    intervention = process.definitions()[5].controls
    control = generate(config, replace(intervention, repeat_purchase_multiplier=1))
    scenario = generate(config, intervention)
    start = pd.Timestamp(config.start, tz="Asia/Kolkata").tz_convert("UTC")
    loyal = set(control["customers"].loc[control["customers"].segment == "loyal", "customer_id"])

    def repeat_customers(data):
        orders = data["orders"]
        orders = orders[(orders.status == "completed") & orders.customer_id.isin(loyal)]
        day = (orders.ordered_at - start).dt.total_seconds() / 86400
        before = set(orders.loc[day < 90, "customer_id"])
        after = set(orders.loc[day >= 90, "customer_id"])
        return before, before & after

    before, retained = repeat_customers(control)
    before_scenario, retained_scenario = repeat_customers(scenario)
    assert before == before_scenario and len(before) >= 10
    assert len(retained_scenario) < len(retained)
    assert validate(scenario)["status"] == "passed"


def test_process_scenario_manifest_keeps_truth_and_seed_off_runtime(tmp_path, monkeypatch):
    import json

    from app.datasets import storage
    from app.datasets.registry import LocalSnapshotRegistry

    monkeypatch.setattr(storage, "ROOT", tmp_path)
    monkeypatch.setattr(storage, "OUTPUT", tmp_path / "processed")
    monkeypatch.setattr(process, "TRUTH", tmp_path / "truth")
    config = GenerationConfig(
        orders=100, customers=40, products=15, start=date(2024, 1, 1), end=date(2024, 3, 1), seed=42
    )
    sid = process.make_variant(config, 3)
    path, manifest = LocalSnapshotRegistry(tmp_path / "processed").open(sid)
    assert "seed" not in manifest and "seed" not in manifest["generation_config"]
    text = (path / "manifest.json").read_text(encoding="utf-8").lower()
    for forbidden in ("scenario", "ground_truth", "disrupted_gateway", "expected_root"):
        assert forbidden not in text
    truth = json.loads((tmp_path / "truth" / f"{sid}.json").read_text())
    assert truth["number"] == 3 and truth["generation_seed"] == 42
