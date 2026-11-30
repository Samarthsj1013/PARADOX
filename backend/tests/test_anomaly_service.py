from datetime import date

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
