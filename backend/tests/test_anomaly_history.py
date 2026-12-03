from datetime import date
from types import SimpleNamespace

import duckdb

from app.anomaly import history


def test_each_bucket_uses_its_own_end_cutoff(monkeypatch):
    calls = []

    def fake_evaluate(warehouse, metric, start, end, as_of):
        calls.append((start, end, as_of))
        return {"status": "complete", "warnings": []}

    monkeypatch.setattr(history, "evaluate", fake_evaluate)
    warehouse = SimpleNamespace(manifest={})
    rows = history.event_time_series(
        warehouse, "gross_sales", date(2024, 1, 1), date(2024, 1, 4), "day"
    )
    assert len(rows) == 3
    assert all(end == cutoff.date() for _, end, cutoff in calls)
    assert all(cutoff.utcoffset().total_seconds() == 19800 for _, _, cutoff in calls)


def test_partial_calendar_bucket_is_not_complete(monkeypatch):
    monkeypatch.setattr(history, "evaluate", lambda *args: {"status": "complete", "warnings": []})
    rows = history.event_time_series(
        SimpleNamespace(manifest={}), "gross_sales", date(2024, 1, 2), date(2024, 1, 10), "week"
    )
    assert all(row["status"] == "partial" for row in rows)


def test_later_order_and_refund_do_not_change_earlier_event_time_value():
    connection = duckdb.connect()
    connection.execute("SET TimeZone='Asia/Kolkata'")
    connection.execute("""CREATE TABLE fact_orders (
        order_id VARCHAR, ordered_at TIMESTAMPTZ, status VARCHAR, available_at TIMESTAMPTZ
    )""")
    connection.execute("""CREATE TABLE fact_order_items (
        order_id VARCHAR, line_no INTEGER, quantity INTEGER, unit_price DOUBLE,
        unit_cost DOUBLE, discount DOUBLE, available_at TIMESTAMPTZ
    )""")
    connection.execute("""CREATE TABLE fact_returns (
        order_id VARCHAR, line_no INTEGER, quantity INTEGER, refund_amount DOUBLE,
        returned_at TIMESTAMPTZ, available_at TIMESTAMPTZ
    )""")
    connection.execute(
        "INSERT INTO fact_orders VALUES ('a','2024-01-02 10:00:00+05:30','completed','2024-01-02 10:00:00+05:30')"
    )
    connection.execute(
        "INSERT INTO fact_order_items VALUES ('a',1,1,100,50,0,'2024-01-02 10:00:00+05:30')"
    )
    wh = SimpleNamespace(
        connection=connection,
        currency="INR",
        snapshot="fixture",
        manifest={
            "dataset_version": "1",
            "tables": {},
            "date_start": "2024-01-01",
            "date_end_exclusive": "2024-02-01",
        },
    )
    start, end = date(2024, 1, 2), date(2024, 1, 3)
    before = history.event_time_series(wh, "net_revenue", start, end, "day")[0]
    connection.execute(
        "INSERT INTO fact_orders VALUES ('late','2024-01-02 11:00:00+05:30','completed','2024-01-10 00:00:00+05:30')"
    )
    connection.execute(
        "INSERT INTO fact_order_items VALUES ('late',1,1,900,50,0,'2024-01-10 00:00:00+05:30')"
    )
    connection.execute(
        "INSERT INTO fact_returns VALUES ('a',1,1,100,'2024-01-10 00:00:00+05:30','2024-01-10 00:00:00+05:30')"
    )
    after = history.event_time_series(wh, "net_revenue", start, end, "day")[0]
    assert before["value"] == after["value"] == 100
    assert before["status"] == after["status"] == "complete"
    connection.close()
