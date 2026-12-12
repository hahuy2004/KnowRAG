import asyncio

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from backend.auth.router import router as auth_router
from backend.db import registry  # noqa: F401 -- register all models
from backend.db.session import lifespan
from backend.notebooks.router import router as notebook_router
from backend.retrieval.config import RetrievalError
from backend.retrieval.router import router as retrieval_router
from backend.sources.middleware import UploadBodyLimit
from backend.sources.router import router as sources_router
from backend.sources.service import SourceError
from backend.sources.storage import StorageUnavailable
from backend.system.router import router
from backend.users.router import router as admin_router
from shared.common.application import build_app, error_response
from shared.common.config import Settings, get_settings
from shared.common.health import Probe


def create_app(
    settings: Settings | None = None, probes: dict[str, Probe] | None = None
) -> FastAPI:
    app = build_app("backend", settings or get_settings(), probes)
    app.router.lifespan_context = lifespan
    app.state.search_slots = asyncio.Semaphore(2)
    app.add_middleware(UploadBodyLimit, max_bytes=app.state.settings.upload_request_bytes + 1024 * 1024)

    @app.exception_handler(SourceError)
    async def source_error(request: Request, exc: SourceError) -> JSONResponse:
        return error_response(request, exc.status, exc.code, "Document operation could not be completed")

    @app.exception_handler(StorageUnavailable)
    async def storage_error(request: Request, exc: StorageUnavailable) -> JSONResponse:
        return error_response(request, 503, "storage_unavailable", "Document storage is unavailable")

    @app.exception_handler(RetrievalError)
    async def retrieval_error(request: Request, exc: RetrievalError) -> JSONResponse:
        return error_response(request, exc.status, exc.code, "Document search could not be completed")
    app.include_router(router)
    app.include_router(auth_router)
    app.include_router(notebook_router)
    app.include_router(admin_router)
    app.include_router(sources_router)
    app.include_router(retrieval_router)
    return app
