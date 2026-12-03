from contextlib import contextmanager
from datetime import date, timedelta
from types import SimpleNamespace

from app.anomaly import service


def test_gate_blocks_queries(monkeypatch):
    monkeypatch.setattr(service, "assess", lambda warehouse: {})
    monkeypatch.setattr(service, "metric_gate", lambda *args: {"status": "BLOCKED"})
    monkeypatch.setattr(service, "series", lambda *args: (_ for _ in ()).throw(AssertionError()))
    warehouse = type(
        "Warehouse",
        (),
        {"snapshot": "x", "manifest": {"dataset_version": "1"}, "dataset_type": "synthetic"},
    )()
    result = service.analyze(
        warehouse, "gross_sales", date(2024, 1, 1), date(2024, 2, 1), "day", "retrospective"
    )
    assert result["status"] == "quality_blocked"
    assert not result["alerts"]


def test_warning_and_unavailable_observations(monkeypatch):
    monkeypatch.setattr(service, "assess", lambda warehouse: {})
    monkeypatch.setattr(service, "metric_gate", lambda *args: {"status": "WARNING"})
    monkeypatch.setattr(
        service,
        "series",
        lambda *args: [
            {
                "time_window": {"start": "2024-01-01"},
                "value": None,
                "status": "unavailable",
                "observation_count": 0,
            }
        ],
    )
    warehouse = type(
        "Warehouse",
        (),
        {"snapshot": "x", "manifest": {"dataset_version": "1"}, "dataset_type": "synthetic"},
    )()
    result = service.analyze(
        warehouse, "gross_sales", date(2024, 1, 1), date(2024, 2, 1), "day", "retrospective"
    )
    assert result["quality"]["status"] == "WARNING"
    assert result["status"] == "insufficient_evidence"
    assert result["observations"][0]["value"] is None


def test_chronological_mode_does_not_read_future_quality_or_metrics(monkeypatch):
    def forbidden(*args, **kwargs):
        raise AssertionError("historical scope is not implemented")

    monkeypatch.setattr(service, "assess", forbidden)
    monkeypatch.setattr(service, "series", forbidden)
    warehouse = type(
        "Warehouse",
        (),
        {"snapshot": "x", "manifest": {"dataset_version": "1"}, "dataset_type": "synthetic"},
    )()
    result = service.analyze(
        warehouse, "gross_sales", date(2024, 1, 1), date(2024, 2, 1), "day", "chronological"
    )
    assert result["mode"] == "chronological"
    assert result["status"] == "unavailable"
    assert result["quality"]["status"] == "UNAVAILABLE"
    assert result["observations"] == result["alerts"] == []


def test_future_quality_block_does_not_change_earlier_chronological_alerts(monkeypatch):
    start = date(2024, 1, 1)
    warehouse = SimpleNamespace(
        snapshot="fixture",
        manifest={"dataset_version": "1"},
        dataset_type="synthetic",
        currency="INR",
    )
    rows = []
    for index in range(12):
        day = start + timedelta(days=index)
        rows.append(
            {
                "time_window": {
                    "start": day.isoformat(),
                    "end_exclusive": (day + timedelta(days=1)).isoformat(),
                },
                "value": 30.0 if index == 9 else 10.0,
                "status": "complete",
                "observation_count": 10,
            }
        )
    monkeypatch.setattr(service, "event_time_series", lambda *args: rows)

    @contextmanager
    def scope(wh, cutoff):
        wh.cutoff = cutoff.date()
        yield wh

    monkeypatch.setattr(service, "historical_quality_scope", scope)
    monkeypatch.setattr(service, "assess", lambda wh, **kwargs: wh.cutoff)
    monkeypatch.setattr(service, "metric_gate", lambda report, *args: {"status": "PASS"})
    before = service._chronological(
        warehouse, "gross_sales", start, start + timedelta(days=12), "day"
    )
    monkeypatch.setattr(
        service,
        "metric_gate",
        lambda report, *args: {"status": "BLOCKED" if report >= date(2024, 1, 12) else "PASS"},
    )
    after = service._chronological(
        warehouse, "gross_sales", start, start + timedelta(days=12), "day"
    )
    assert before["alerts"]
    assert [a for a in before["alerts"] if a["date"] < "2024-01-11"] == [
        a for a in after["alerts"] if a["date"] < "2024-01-11"
    ]
    assert after["observations"][-1]["status"] == "quality_blocked"
    assert after["observations"][-1]["value"] is None


def test_sparse_retrospective_segment_is_not_treated_as_supported_evidence(monkeypatch):
    monkeypatch.setattr(service, "assess", lambda warehouse: {})
    monkeypatch.setattr(
        service,
        "metric_gate",
        lambda *args: {"status": "PASS", "scope": {"supported_dimensions": ["region"]}},
    )
    monkeypatch.setattr(
        service,
        "series",
        lambda *args: [
            {
                "time_window": {"start": "2024-01-01", "end_exclusive": "2024-01-02"},
                "value": 100,
                "status": "complete",
                "observation_count": 50,
            }
        ],
    )
    monkeypatch.setattr(
        service,
        "grouped",
        lambda *args, **kwargs: {"status": "complete", "rows": [{"value": 15, "order_count": 2}]},
    )
    warehouse = SimpleNamespace(
        snapshot="x", manifest={"dataset_version": "1"}, dataset_type="synthetic"
    )
    result = service.analyze(
        warehouse,
        "gross_sales",
        date(2024, 1, 1),
        date(2024, 1, 2),
        "day",
        "retrospective",
        "region",
        "North",
    )
    assert result["segment"] == {"region": "North"}
    assert result["observations"][0]["status"] == "insufficient_observations"
    assert result["alerts"] == []


def test_chronological_segment_uses_bucket_end_cutoff(monkeypatch):
    warehouse = SimpleNamespace(
        snapshot="x", manifest={"dataset_version": "1"}, dataset_type="synthetic", currency="INR"
    )
    rows = [
        {
            "time_window": {"start": "2024-01-01", "end_exclusive": "2024-01-02"},
            "value": 99,
            "status": "complete",
            "observation_count": 40,
        }
    ]
    monkeypatch.setattr(service, "event_time_series", lambda *args: rows)
    cutoffs = []

    def fake_grouped(*args, **kwargs):
        cutoffs.append(kwargs["as_of"])
        return {"status": "complete", "rows": [{"value": 10, "order_count": 35}]}

    @contextmanager
    def scope(wh, cutoff):
        yield wh

    monkeypatch.setattr(service, "grouped", fake_grouped)
    monkeypatch.setattr(service, "historical_quality_scope", scope)
    monkeypatch.setattr(service, "assess", lambda *args, **kwargs: {})
    monkeypatch.setattr(service, "metric_gate", lambda *args: {"status": "PASS"})
    result = service._chronological(
        warehouse, "gross_sales", date(2024, 1, 1), date(2024, 1, 2), "day", "region", "East"
    )
    assert cutoffs[0].date() == date(2024, 1, 2)
    assert result["segment"] == {"region": "East"}
    assert result["observations"][0]["value"] == 10
