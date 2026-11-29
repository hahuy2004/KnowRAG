import asyncio
import json
import logging

import httpx
import pytest
from pydantic import ValidationError

from doc_assistant.common.config import Settings
from doc_assistant.common.health import check_dependency, database_probe, http_probe
from doc_assistant.common.observability import JsonFormatter


def test_production_configuration_is_refused():
    with pytest.raises(ValidationError):
        Settings(_env_file=None, environment="production")


@pytest.mark.parametrize(
    "origin",
    ["file:///private", "http://user:password@localhost", "http://localhost/path", "http://localhost?q=x"],
)
def test_service_origins_reject_credentials_and_arbitrary_paths(origin):
    with pytest.raises(ValidationError):
        Settings(_env_file=None, rag_url=origin)


def test_secret_fields_are_redacted(settings_factory):
    settings = settings_factory(search_password="PRIVATE_SECRET")
    assert "PRIVATE_SECRET" not in repr(settings)
    assert "PRIVATE_SECRET" not in settings.model_dump_json()


def test_cors_wildcard_is_rejected():
    with pytest.raises(ValidationError):
        Settings(_env_file=None, cors_origins=["*"])


async def test_probe_timeout_is_bounded():
    async def slow():
        await asyncio.sleep(5)

    result = await check_dependency("synthetic", True, slow, 0.01)
    assert result.status == "unavailable"
    assert result.error_code == "dependency_unavailable"


async def test_disabled_probe_is_not_executed():
    async def must_not_run():
        pytest.fail("Disabled dependency was contacted")

    result = await check_dependency("synthetic", False, must_not_run, 1)
    assert result.status == "not_configured"


async def test_real_sql_connection_on_synthetic_sqlite(tmp_path, settings_factory):
    settings = settings_factory(database_url=f"sqlite+aiosqlite:///{tmp_path / 'probe.db'}")
    await database_probe(settings)


@pytest.mark.parametrize("dependency", ["search", "rag"])
async def test_http_200_with_wrong_shape_is_not_ready(monkeypatch, dependency, settings_factory):
    original_client = httpx.AsyncClient

    def transport(request):
        return httpx.Response(200, json={"status": "red", "service": "wrong"}, request=request)

    monkeypatch.setattr(
        "doc_assistant.common.health.httpx.AsyncClient",
        lambda **kwargs: original_client(transport=httpx.MockTransport(transport)),
    )
    with pytest.raises(RuntimeError):
        await http_probe(settings_factory(), dependency)


def test_log_formatter_uses_only_safe_fields():
    record = logging.LogRecord("doc_assistant.http", logging.INFO, "", 0, "safe_event", (), None)
    record.password = "PRIVATE_SECRET"
    record.body = "private document"
    payload = JsonFormatter().format(record)
    assert json.loads(payload)["event"] == "safe_event"
    assert "PRIVATE_SECRET" not in payload
    assert "private document" not in payload
