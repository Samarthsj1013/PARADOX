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
