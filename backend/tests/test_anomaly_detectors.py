from datetime import date, timedelta

import pytest

from app.anomaly.detectors import detect, registry


def observations(values):
    start = date(2023, 1, 1)
    return [{"date": start + timedelta(days=i), "value": value} for i, value in enumerate(values)]


def test_constant_series_and_zero_baseline():
    assert detect(observations([0.0] * 30)) == []
    alerts = detect(observations([0.0] * 10 + [10.0]))
    assert alerts[0]["detector"] == "rolling_mad"
    assert alerts[0]["relative_deviation"] is None


def test_point_and_chronological_prefix_invariance():
    items = observations([10.0] * 10 + [30.0] + [10.0] * 10)
    assert any(a["detector"] == "rolling_mad" and a["observed"] == 30 for a in detect(items))
    assert detect(items[:11]) == [
        a for a in detect(items) if a["date"] <= items[10]["date"].isoformat()
    ]


def test_missing_and_partial_are_not_zero():
    items = observations([10.0] * 10 + [None, 10.0, 10.0])
    items[11]["status"] = "partial"
    assert detect(items) == []


def test_seasonality_and_shift():
    items = observations([10.0 if i % 7 < 5 else 30.0 for i in range(42)])
    assert not [a for a in detect(items) if a["detector"] == "seasonal_weekday"]
    items[-1]["value"] = 100.0
    assert any(a["detector"] == "seasonal_weekday" for a in detect(items))
    alerts = detect(observations([10.0] * 12 + [30.0] * 4))
    assert {"sustained_shift", "change_point"} <= {a["detector"] for a in alerts}


def test_limits_and_registry():
    assert len(registry()) == 4
    with pytest.raises(ValueError):
        detect(observations([1.0] * 101))
    with pytest.raises(ValueError):
        detect(observations([1.0]), window=2)


def test_change_point_does_not_report_opposite_direction_to_shift():
    items = observations([10.0] * 8 + [30.0, 30.0, 30.0, 5.0])
    alerts = detect(items)
    assert not [
        alert
        for alert in alerts
        if alert["date"] == items[-1]["date"].isoformat() and alert["detector"] == "change_point"
    ]


def test_change_point_requires_persistent_shift_beyond_reference_variability():
    variable = observations([5.0, 15.0] * 8 + [14.0] * 4)
    assert not [a for a in detect(variable) if a["detector"] == "change_point"]
    shifted = observations([9.0, 11.0] * 8 + [30.0] * 4)
    alerts = [a for a in detect(shifted) if a["detector"] == "change_point"]
    assert alerts and alerts[-1]["version"] == "1.2"


def test_sparse_count_reference_is_unavailable_without_imputing_zero():
    items = observations([0.0, 1.0] * 6 + [20.0])
    for item in items:
        item["observation_count"] = int(item["value"])
    assert detect(items, minimum_reference_support=30) == []
    assert items[0]["value"] == 0.0
    for item in items[:-1]:
        item["observation_count"] = 3
    assert detect(items, minimum_reference_support=30)
