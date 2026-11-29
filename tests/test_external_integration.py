import os

import pytest
from fastapi.testclient import TestClient

from doc_assistant.backend.main import create_app as backend_app
from doc_assistant.common.config import Settings
from doc_assistant.rag.main import create_app as rag_app

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(
        os.getenv("DA_RUN_INTEGRATION") != "1",
        reason="Opt in only after starting and configuring real infrastructure",
    ),
]


@pytest.mark.parametrize("factory", [backend_app, rag_app])
def test_configured_external_readiness(factory):
    with TestClient(factory(Settings())) as client:
        response = client.get("/health/ready")
    assert response.status_code == 200, response.text
    assert all(check["status"] == "ok" for check in response.json()["checks"])
