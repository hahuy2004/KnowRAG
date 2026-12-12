import json
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient

from backend.main import create_app as backend_app
from rag.main import create_app as rag_app


@pytest.mark.parametrize("factory,service", [(backend_app, "backend"), (rag_app, "rag")])
def test_live_without_dependencies(factory, service, settings_factory):
    with TestClient(factory(settings_factory())) as client:
        response = client.get("/health/live")
    assert response.status_code == 200
    assert response.json()["service"] == service
    assert response.json()["status"] == "alive"
    UUID(response.headers["X-Request-ID"])
    assert response.headers["Cache-Control"] == "no-store"


@pytest.mark.parametrize("factory", [backend_app, rag_app])
def test_disabled_checks_do_not_fake_readiness(factory, settings_factory):
    with TestClient(factory(settings_factory())) as client:
        response = client.get("/health/ready")
    assert response.status_code == 503
    assert response.json()["business_features_ready"] is False
    assert all(item["status"] == "not_configured" for item in response.json()["checks"])


def test_request_id_is_preserved(settings_factory):
    identifier = str(uuid4())
    with TestClient(backend_app(settings_factory())) as client:
        response = client.get("/health/live", headers={"X-Request-ID": identifier})
    assert response.headers["X-Request-ID"] == identifier


@pytest.mark.parametrize("bad_id", ["not-a-uuid", "a" * 500, "customer-private-value"])
def test_untrusted_request_id_is_replaced(bad_id, settings_factory):
    with TestClient(backend_app(settings_factory())) as client:
        response = client.get("/health/live", headers={"X-Request-ID": bad_id})
    assert response.headers["X-Request-ID"] != bad_id
    UUID(response.headers["X-Request-ID"])


@pytest.mark.parametrize("factory", [backend_app, rag_app])
def test_info_is_explicit_and_secret_free(factory, settings_factory):
    settings = settings_factory(search_password="DO_NOT_EXPOSE", database_url="secret-dsn")
    with TestClient(factory(settings)) as client:
        response = client.get("/api/v1/system/info")
    assert response.status_code == 200
    backend = response.json()["service"] == "backend"
    assert response.json()["authentication_implemented"] is backend
    implemented = {f["id"] for f in response.json()["features"] if f["status"] == "implemented"}
    assert implemented == ({"authentication", "notebooks", "upload_ingestion", "hybrid_retrieval"} if backend else set())
    assert "DO_NOT_EXPOSE" not in response.text
    assert "secret-dsn" not in response.text
    assert "database_url" not in response.text


def test_contract_schema_distinguishes_account_routes_from_deferred_rag_routes(settings_factory):
    with TestClient(backend_app(settings_factory())) as client:
        schemas = client.get("/api/v1/system/contracts").json()
        openapi = client.get("/openapi.json").json()
        response = client.post("/api/v1/notebooks", json={"title": "synthetic"})
    assert "AuthorizedScope" in schemas["schemas"]
    assert schemas["implemented_business_endpoints"] is True
    assert response.status_code == 503  # Database disabled; never fake a working notebook API.
    assert "/api/v1/notebooks" in openapi["paths"]
    source_path = "/api/v1/notebooks/{notebook_id}/sources"
    upload_schema = openapi["paths"][source_path]["post"]["requestBody"]["content"]["multipart/form-data"]["schema"]
    assert upload_schema["properties"]["files"]["items"]["format"] == "binary"
    assert "DocumentPage" in openapi["components"]["schemas"]
    assert not any("chat" in path or "upload" in path for path in openapi["paths"])
    assert response.json()["error"]["request_id"] == response.headers["X-Request-ID"]


def test_cors_allows_only_explicit_local_origin(settings_factory):
    with TestClient(backend_app(settings_factory())) as client:
        allowed = client.get("/health/live", headers={"Origin": "http://localhost:3000"})
        denied = client.get("/health/live", headers={"Origin": "https://untrusted.example"})
    assert allowed.headers["Access-Control-Allow-Origin"] == "http://localhost:3000"
    assert "Access-Control-Allow-Origin" not in denied.headers


def test_invalid_host_is_rejected(settings_factory):
    with TestClient(backend_app(settings_factory())) as client:
        response = client.get("/health/live", headers={"Host": "untrusted.example"})
    assert response.status_code == 400


def test_unhandled_error_is_redacted(settings_factory):
    app = backend_app(settings_factory())

    @app.get("/test-error")
    async def fail():
        raise RuntimeError("password=NEVER_SHOW_THIS")

    with TestClient(app, raise_server_exceptions=False) as client:
        response = client.get("/test-error")
    assert response.status_code == 500
    assert response.json()["error"]["code"] == "internal_error"
    assert "NEVER_SHOW_THIS" not in response.text
    UUID(response.headers["X-Request-ID"])


def test_all_enabled_probes_must_pass(settings_factory):
    async def good():
        return None

    probes = {name: good for name in ("database", "redis", "storage", "rag")}
    settings = settings_factory(
        database_enabled=True, redis_enabled=True, storage_enabled=True, rag_enabled=True
    )
    with TestClient(backend_app(settings, probes)) as client:
        response = client.get("/health/ready")
    assert response.status_code == 200
    assert response.json()["readiness_scope"] == "infrastructure_only"
    assert response.json()["business_features_ready"] is False


def test_probe_error_is_safe(settings_factory):
    async def failing():
        raise RuntimeError("redis://username:PRIVATE_PASSWORD@private-host")

    probes = {name: failing for name in ("redis", "search", "storage")}
    settings = settings_factory(redis_enabled=True, search_enabled=True, storage_enabled=True)
    with TestClient(rag_app(settings, probes)) as client:
        response = client.get("/health/ready")
    assert response.status_code == 503
    assert "PRIVATE_PASSWORD" not in json.dumps(response.json())
    assert "private-host" not in response.text
    assert all(check["status"] == "unavailable" for check in response.json()["checks"])
