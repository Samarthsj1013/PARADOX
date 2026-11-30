from datetime import date

from app.anomaly import history


def test_each_bucket_uses_its_own_end_cutoff(monkeypatch):
    calls = []

    def fake_evaluate(warehouse, metric, start, end, as_of):
        calls.append((start, end, as_of))
        return {"status": "complete", "warnings": []}

    monkeypatch.setattr(history, "evaluate", fake_evaluate)
    rows = history.event_time_series(None, "gross_sales", date(2024, 1, 1), date(2024, 1, 4), "day")
    assert len(rows) == 3
    assert all(end == cutoff.date() for _, end, cutoff in calls)
    assert all(cutoff.utcoffset().total_seconds() == 19800 for _, _, cutoff in calls)


def test_partial_calendar_bucket_is_not_complete(monkeypatch):
    monkeypatch.setattr(history, "evaluate", lambda *args: {"status": "complete", "warnings": []})
    rows = history.event_time_series(
        None, "gross_sales", date(2024, 1, 2), date(2024, 1, 10), "week"
    )
    assert all(row["status"] == "partial" for row in rows)
