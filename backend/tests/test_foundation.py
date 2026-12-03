import ast
import os
from datetime import UTC, datetime
from pathlib import Path

import duckdb
import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from app.core.config import Settings
from app.db.storage import (
    analytical_connection,
    connectivity_query,
    make_metadata_engine,
    postgres_ready,
)
from app.engines.contracts import (
    EngineInput,
    EngineOutput,
    EvidenceReference,
    ExecutionContext,
    ExecutionStatus,
    ResourceBudget,
)
from app.engines.registry import REGISTRY, Availability
from app.main import create_app


@pytest.fixture
def client():
    with TestClient(create_app(Settings(app_env="test", postgres_url=""))) as instance:
        yield instance


def test_health_and_metadata(client):
    response = client.get("/health")
    assert response.json()["status"] == "alive"
    assert response.headers["x-request-id"]
    data = client.get("/api/v1/meta").json()
    assert data["project"] == "PARADOX"
    assert data["phase"] == "anomaly_detection"
    assert len(data["engines"]) == 13
    statuses = {engine["id"]: engine["status"] for engine in data["engines"]}
    assert all(
        statuses[name] == "available" for name in ("ingestion", "metrics", "quality", "anomaly")
    )
    assert all(
        status == "planned"
        for name, status in statuses.items()
        if name not in {"ingestion", "quality", "metrics", "anomaly"}
    )


def test_readiness_is_not_fabricated(client):
    response = client.get("/ready")
    assert response.status_code == 503
    assert response.json()["dependencies"] == {
        "duckdb": "available",
        "postgresql": "not_configured",
    }


def test_cors_and_error(client):
    allowed = client.get("/health", headers={"Origin": "http://localhost:5173"})
    denied = client.get("/health", headers={"Origin": "https://evil.example"})
    assert allowed.headers["access-control-allow-origin"] == "http://localhost:5173"
    assert "access-control-allow-origin" not in denied.headers
    response = client.get("/missing")
    assert response.status_code == 404
    assert response.json()["request_id"] == response.headers["x-request-id"]


def test_settings_validation():
    with pytest.raises(ValidationError):
        Settings(api_port=0)
    with pytest.raises(ValidationError):
        Settings(cors_origins=["*"])
    with pytest.raises(ValidationError):
        Settings(postgres_url="sqlite:///local.db")


def test_duckdb_parameters_and_cleanup():
    assert connectivity_query(":memory:", 41) == 42
    with analytical_connection(":memory:") as connection:
        assert (
            connection.execute("SELECT ?", ["safe'; DROP TABLE x; --"])
            .fetchone()[0]
            .startswith("safe")
        )
    with pytest.raises(duckdb.Error):
        connection.execute("SELECT 1")


def test_registry_and_postgres():
    assert len({entry.identity for entry in REGISTRY}) == 13
    assert {
        entry.identity for entry in REGISTRY if entry.availability == Availability.AVAILABLE
    } == {"ingestion", "quality", "metrics", "anomaly"}
    assert not postgres_ready(None)


def test_engine_contract_preserves_context_and_validates_budget():
    context = ExecutionContext(
        tenant_id="tenant-a",
        snapshot_id="snapshot-1",
        as_of=datetime.now(UTC),
        metric_version="v1",
        policy_version="v1",
        budget=ResourceBudget(max_queries=4),
        audit_metadata={"run_id": "run-1"},
    )
    request = EngineInput(context=context, parameters={"metric": "revenue"})
    evidence = EvidenceReference(
        calculation_id="query-1",
        snapshot_id=context.snapshot_id,
        metric_version=context.metric_version,
    )
    result = EngineOutput(status=ExecutionStatus.COMPLETE, duration_ms=1.2, evidence=[evidence])
    assert request.context.audit_metadata["run_id"] == "run-1"
    assert result.evidence[0].snapshot_id == request.context.snapshot_id
    with pytest.raises(ValidationError):
        ResourceBudget(max_queries=0)
    with pytest.raises(ValidationError):
        EngineOutput(status=ExecutionStatus.FAILED, duration_ms=-1)


def test_unreachable_postgres_and_bad_duckdb_path(tmp_path):
    engine = make_metadata_engine("postgresql+psycopg://nobody:invalid@127.0.0.1:1/nope")
    try:
        assert not postgres_ready(engine)
    finally:
        engine.dispose()
    with pytest.raises(duckdb.Error):
        connectivity_query(str(tmp_path / "missing.duckdb"))


def test_readiness_branches(monkeypatch):
    from app import main

    monkeypatch.setattr(main, "postgres_ready", lambda _engine: True)
    with TestClient(main.create_app(Settings(app_env="test"))) as client:
        assert client.get("/ready").status_code == 200

    def broken(_path):
        raise duckdb.Error("unavailable")

    monkeypatch.setattr(main, "connectivity_query", broken)
    with TestClient(main.create_app(Settings(app_env="test"))) as client:
        response = client.get("/ready")
        assert response.status_code == 503
        assert response.json()["dependencies"]["duckdb"] == "unavailable"


def test_postgres_integration():
    url = os.environ.get("POSTGRES_TEST_URL")
    if not url:
        pytest.skip("POSTGRES_TEST_URL is not configured")
    engine = make_metadata_engine(url)
    try:
        assert postgres_ready(engine)
    finally:
        engine.dispose()


def test_runtime_has_no_evaluator_imports():
    for path in (Path(__file__).parents[1] / "app").rglob("*.py"):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                assert all(not alias.name.startswith("experiments") for alias in node.names)
            if isinstance(node, ast.ImportFrom):
                assert not (node.module or "").startswith("experiments")


def test_runtime_container_copy_allowlist_excludes_experiments():
    backend = Path(__file__).parents[1]
    instructions = (backend / "Dockerfile").read_text(encoding="utf-8").splitlines()
    copy_lines = [line.lower().strip() for line in instructions if line.lower().startswith("copy ")]
    assert copy_lines
    assert all("experiments" not in line and not line.startswith("copy . ") for line in copy_lines)
    ignore = (backend / ".dockerignore").read_text(encoding="utf-8")
    assert "*" in ignore and "!app/" in ignore and "!experiments/" not in ignore
