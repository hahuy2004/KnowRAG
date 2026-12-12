import json
from datetime import datetime
from uuid import UUID

import pytest
from fastapi.testclient import TestClient

from backend.main import create_app
from rag.main import create_app as rag_app
from scripts.smoke import assert_backend_snapshot


def test_dashboard_reports_disabled_dependencies_without_faking_readiness(settings_factory):
    with TestClient(create_app(settings_factory(ingestion_enabled=False, retrieval_enabled=False))) as client:
        response = client.get("/api/v1/system/status")
        standalone = client.get("/health/ready")
    body = response.json()
    assert response.status_code == 200
    assert standalone.status_code == 503
    assert body["live"]["data"]["status"] == "alive"
    assert body["info"]["data"]["authentication_implemented"] is True
    assert body["ready"]["data"]["status"] == "not_ready"
    assert body["ready"]["data"]["business_features_ready"] is False
    assert_backend_snapshot(body)
    assert all(c["status"] == "not_configured" for c in body["ready"]["data"]["checks"])
    UUID(body["request_id"])
    datetime.fromisoformat(body["checked_at"])
    assert body["request_id"] == response.headers["X-Request-ID"]
    assert body["ready"]["data"]["request_id"] == body["request_id"]
    assert response.headers["Cache-Control"] == "no-store"


@pytest.mark.parametrize("field,value", [
    ("implementation", "document_ingestion"),
    ("stage", 3),
    ("ingestion_enabled", True),
    ("retrieval_enabled", True),
])
def test_http_smoke_rejects_stale_or_enabled_capability_snapshots(settings_factory, field, value):
    with TestClient(create_app(settings_factory(ingestion_enabled=False, retrieval_enabled=False))) as client:
        body = client.get("/api/v1/system/status").json()
    body["info"]["data"][field] = value
    with pytest.raises(AssertionError):
        assert_backend_snapshot(body)


def test_dashboard_sanitizes_probe_errors(settings_factory):
    async def unavailable():
        raise RuntimeError("PRIVATE_SECRET")

    settings = settings_factory(
        database_enabled=True, redis_enabled=True, storage_enabled=True, rag_enabled=True
    )
    probes = dict.fromkeys(("database", "redis", "storage", "rag"), unavailable)
    with TestClient(create_app(settings, probes)) as client:
        response = client.get("/api/v1/system/status")
    assert response.status_code == 200
    assert all(c["status"] == "unavailable" for c in response.json()["ready"]["data"]["checks"])
    assert "PRIVATE_SECRET" not in json.dumps(response.json())


def test_dashboard_ready_remains_infrastructure_only(settings_factory):
    async def healthy():
        pass

    settings = settings_factory(
        database_enabled=True, redis_enabled=True, storage_enabled=True, rag_enabled=True
    )
    probes = dict.fromkeys(("database", "redis", "storage", "rag"), healthy)
    with TestClient(create_app(settings, probes)) as client:
        body = client.get("/api/v1/system/status").json()
    assert body["ready"]["data"]["status"] == "ready"
    assert body["ready"]["data"]["business_features_ready"] is False
    assert body["ready"]["data"]["readiness_scope"] == "infrastructure_only"


def test_dashboard_endpoint_is_backend_only(settings_factory):
    with TestClient(rag_app(settings_factory())) as client:
        assert client.get("/api/v1/system/status").status_code == 404
