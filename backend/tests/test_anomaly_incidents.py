from app.anomaly.incidents import consolidate


def test_consolidates_detectors_with_stable_identity_and_preserves_evidence():
    alerts = [
        {"date": "2024-01-01", "detector": "point", "version": "1", "relative_deviation": 0.6},
        {"date": "2024-01-01", "detector": "seasonal", "version": "1", "relative_deviation": 1.2},
    ]
    context = {
        "dataset_id": "a",
        "dataset_version": "1",
        "metric_id": "sales",
        "metric_version": "1",
        "grain": "day",
    }
    first = consolidate(alerts, **context)
    second = consolidate(list(reversed(alerts)), **context)
    assert first == second
    assert len(first) == 1
    assert first[0]["severity"] == "high"
    assert [item["detector"] for item in first[0]["evidence"]] == ["point", "seasonal"]
    assert (
        consolidate(alerts, **{**context, "grain": "week"})[0]["incident_id"]
        != first[0]["incident_id"]
    )
    assert (
        consolidate(alerts, **context, configuration={"reference_window": 14})[0]["incident_id"]
        != consolidate(alerts, **context, configuration={"reference_window": 28})[0]["incident_id"]
    )
    assert (
        consolidate(alerts, **context, mode="chronological")[0]["incident_id"]
        != consolidate(alerts, **context, mode="retrospective")[0]["incident_id"]
    )


def test_zero_baseline_has_unknown_relative_severity():
    result = consolidate(
        [{"date": "2024-01-01", "detector": "point", "version": "1", "relative_deviation": None}],
        dataset_id="a",
        dataset_version="1",
        metric_id="sales",
        metric_version="1",
        grain="day",
    )
    assert result[0]["severity"] == "unknown"


def test_adjacent_same_direction_alerts_form_one_window_but_gaps_stay_separate():
    alerts = [
        {
            "date": day,
            "detector": "point",
            "version": "1",
            "relative_deviation": 1,
            "direction": direction,
        }
        for day, direction in [
            ("2024-01-01", "increase"),
            ("2024-01-02", "increase"),
            ("2024-01-03", "decrease"),
            ("2024-01-05", "decrease"),
        ]
    ]
    incidents = consolidate(
        alerts,
        dataset_id="x",
        dataset_version="1",
        metric_id="sales",
        metric_version="1",
        grain="day",
    )
    assert [(item["date"], item["end_date"]) for item in incidents] == [
        ("2024-01-01", "2024-01-02"),
        ("2024-01-03", "2024-01-03"),
        ("2024-01-05", "2024-01-05"),
    ]
    assert len(incidents[0]["evidence"]) == 2
