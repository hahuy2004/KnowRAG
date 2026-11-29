from fastapi import FastAPI

from shared.common.application import build_app
from shared.common.config import Settings, get_settings
from shared.common.health import Probe


def create_app(
    settings: Settings | None = None, probes: dict[str, Probe] | None = None
) -> FastAPI:
    return build_app("rag", settings or get_settings(), probes)
