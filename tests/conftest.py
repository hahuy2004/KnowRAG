from collections.abc import Callable
from typing import Any

import pytest

from doc_assistant.common.config import Settings


@pytest.fixture
def settings_factory() -> Callable[..., Settings]:
    def make_settings(**overrides: Any) -> Settings:
        values: dict[str, Any] = {
            "environment": "test",
            "database_enabled": False,
            "redis_enabled": False,
            "search_enabled": False,
            "storage_enabled": False,
            "rag_enabled": False,
        }
        values.update(overrides)
        return Settings(_env_file=None, **values)

    return make_settings
