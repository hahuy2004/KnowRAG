from fastapi import FastAPI

from doc_assistant.common.application import build_app
from doc_assistant.common.config import Settings, get_settings
from doc_assistant.common.health import Probe


def create_app(
    settings: Settings | None = None, probes: dict[str, Probe] | None = None
) -> FastAPI:
    return build_app("backend", settings or get_settings(), probes)
