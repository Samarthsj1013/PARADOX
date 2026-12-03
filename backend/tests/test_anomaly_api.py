import ast
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.main import app


def test_anomaly_api_rejects_unknown_snapshot_metric_and_mode():
    client = TestClient(app)
    snapshot = "00000000-0000-4000-8000-000000000000"
    params = {"start": "2024-01-01", "end": "2024-02-01"}
    assert (
        client.get(f"/api/v1/datasets/{snapshot}/anomalies/unknown", params=params).status_code
        == 404
    )
    assert (
        client.get(f"/api/v1/datasets/{snapshot}/anomalies/gross_sales", params=params).status_code
        == 404
    )
    assert (
        client.get(
            f"/api/v1/datasets/{snapshot}/anomalies/gross_sales",
            params={**params, "mode": "invalid"},
        ).status_code
        == 422
    )
    assert (
        client.get(
            f"/api/v1/datasets/{snapshot}/anomalies/gross_sales",
            params={**params, "reference_window": 7},
        ).status_code
        == 422
    )
    assert (
        client.get("/api/v1/datasets/not-a-uuid/anomalies/gross_sales", params=params).status_code
        == 422
    )


def test_detector_discovery_contains_versioned_methods():
    result = TestClient(app).get("/api/v1/anomaly/detectors")
    assert result.status_code == 200
    definitions = result.json()
    assert {definition["id"] for definition in definitions} == {
        "rolling_mad",
        "seasonal_weekday",
        "sustained_shift",
        "change_point",
    }
    assert all(definition["version"] and definition["limitations"] for definition in definitions)


def test_capabilities_respect_source_and_chronological_support(monkeypatch):
    from app.anomaly import api

    snapshot = "00000000-0000-4000-8000-000000000000"
    source = {
        "dataset_id": snapshot,
        "dataset_version": "1",
        "currency": "GBP",
        "metrics": {"gross_sales": True, "stockout_rate": False},
    }
    monkeypatch.setattr(api, "warehouse_capabilities", lambda _: source)
    client = TestClient(app)
    response = client.get(f"/api/v1/datasets/{snapshot}/anomalies/capabilities")
    assert response.status_code == 200
    gross = response.json()["metrics"]["gross_sales"]
    assert gross["retrospective"] and not gross["chronological"]
    assert gross["retrospective_dimensions"] == ["country", "product"]
    assert not response.json()["metrics"]["stockout_rate"]["retrospective"]
    source["currency"] = "INR"
    source["metrics"]["stockout_rate"] = True
    metrics = client.get(f"/api/v1/datasets/{snapshot}/anomalies/capabilities").json()["metrics"]
    assert metrics["stockout_rate"]["chronological"]
    assert "region" in metrics["stockout_rate"]["chronological_dimensions"]


def test_approved_scenario_response_exposes_incident_evidence_and_provenance():
    snapshot = "e8243899-0447-45a2-b028-22cc5962867c"
    response = TestClient(app).get(
        f"/api/v1/datasets/{snapshot}/anomalies/order_volume",
        params={
            "start": "2023-01-01",
            "end": "2023-03-02",
            "mode": "retrospective",
        },
    )
    if response.status_code == 404:
        pytest.skip("Approved scenario snapshot is not present")
    assert response.status_code == 200
    result = response.json()
    assert result["incidents"]
    incident = result["incidents"][0]
    assert incident["incident_id"] and incident["dataset_version"] and incident["metric_version"]
    assert incident["severity_basis"] and incident["severity_thresholds"]
    evidence = incident["evidence"][0]
    assert evidence["anomaly_id"] and evidence["detector_definition"]["threshold"]
    assert evidence["context"]["dataset_id"] == snapshot
    assert evidence["context"]["reference_window"] == 28
    assert evidence["provenance"]["source_checksums"]
    assert evidence["quality_status"] in {"PASS", "WARNING"}


def test_incident_discovery_and_details_preserve_evidence(monkeypatch):
    from app.anomaly import api

    incident_id = "a" * 64
    incident = {
        "incident_id": incident_id,
        "dataset_id": "snapshot",
        "dataset_version": "1",
        "metric_id": "gross_sales",
        "metric_version": "1",
        "grain": "day",
        "segment": {},
        "date": "2024-01-01",
        "end_date": "2024-01-02",
        "severity": "high",
        "severity_basis": "relative deviation",
        "severity_thresholds": {"high": 1},
        "evidence": [],
    }
    report = {
        "dataset_id": "snapshot",
        "metric_id": "gross_sales",
        "status": "anomalies_detected",
        "mode": "retrospective",
        "quality": {"status": "PASS"},
        "observations": [],
        "alerts": [],
        "incidents": [incident],
        "limitations": [],
    }
    monkeypatch.setattr(api, "anomaly_assessment", lambda *args: report)
    client = TestClient(app)
    base = "/api/v1/datasets/00000000-0000-4000-8000-000000000000/anomalies/gross_sales"
    params = {"start": "2024-01-01", "end": "2024-02-01"}
    summary = client.get(base + "/summary", params=params)
    assert summary.status_code == 200 and summary.json()["incident_count"] == 1
    listing = client.get(base + "/incidents", params=params)
    assert listing.status_code == 200 and listing.json()[0]["incident_id"] == incident_id
    detail = client.get(base + "/incidents/" + incident_id, params=params)
    assert detail.status_code == 200 and detail.json()["end_date"] == "2024-01-02"
    assert client.get(base + "/incidents/invalid", params=params).status_code == 400
    assert client.get(base + "/incidents/" + "b" * 64, params=params).status_code == 404


def test_runtime_anomaly_modules_do_not_import_evaluator_or_truth():
    directory = Path(__file__).resolve().parents[1] / "app" / "anomaly"
    for path in directory.glob("*.py"):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                modules = [alias.name for alias in node.names]
            elif isinstance(node, ast.ImportFrom):
                modules = [node.module or ""]
            else:
                modules = []
            assert all(not name.startswith(("experiments", "evaluator")) for name in modules)
            if isinstance(node, ast.Constant) and isinstance(node.value, str):
                assert "ground_truth" not in node.value.lower()
