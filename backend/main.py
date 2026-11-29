from fastapi import FastAPI

from backend.system import router
from shared.common.application import build_app
from shared.common.config import Settings, get_settings
from shared.common.health import Probe


def create_app(
    settings: Settings | None = None, probes: dict[str, Probe] | None = None
) -> FastAPI:
    app = build_app("backend", settings or get_settings(), probes)
    app.include_router(router)
    return app
