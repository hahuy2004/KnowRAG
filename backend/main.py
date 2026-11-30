from fastapi import FastAPI

from backend.auth.router import router as auth_router
from backend.db.session import lifespan
from backend.notebooks.router import router as notebook_router
from backend.system.router import router
from backend.users.router import router as admin_router
from shared.common.application import build_app
from shared.common.config import Settings, get_settings
from shared.common.health import Probe


def create_app(
    settings: Settings | None = None, probes: dict[str, Probe] | None = None
) -> FastAPI:
    app = build_app("backend", settings or get_settings(), probes)
    app.router.lifespan_context = lifespan
    app.include_router(router)
    app.include_router(auth_router)
    app.include_router(notebook_router)
    app.include_router(admin_router)
    return app
