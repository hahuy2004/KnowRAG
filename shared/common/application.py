import logging
from http import HTTPStatus
from typing import Any

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException
from starlette.middleware.cors import CORSMiddleware
from starlette.middleware.trustedhost import TrustedHostMiddleware

from shared import __version__
from shared.common.config import Settings
from shared.common.health import Probe, ReadinessReport, ServiceName, probes_for, readiness
from shared.common.observability import (
    RequestContextMiddleware,
    configure_logging,
    normalize_request_id,
)
from shared.contracts import CONTRACT_VERSION, ErrorBody, ErrorEnvelope, contract_schemas

FEATURES: list[dict[str, str | int]] = [
    {"id": "authentication", "status": "not_implemented", "planned_stage": 2},
    {"id": "notebooks", "status": "not_implemented", "planned_stage": 2},
    {"id": "upload_ingestion", "status": "not_implemented", "planned_stage": 3},
    {"id": "hybrid_retrieval", "status": "not_implemented", "planned_stage": 4},
    {"id": "chat_citations", "status": "not_implemented", "planned_stage": 5},
    {"id": "summaries", "status": "not_implemented", "planned_stage": 6},
    {"id": "shared_notebooks", "status": "not_implemented", "planned_stage": 7},
    {"id": "multimodal", "status": "not_implemented", "planned_stage": 8},
]


def system_information(service: ServiceName, settings: Settings) -> dict[str, Any]:
    is_backend = service == "backend"
    features = [
        {**feature, "status": "implemented" if is_backend and feature["id"] in
         {"authentication", "notebooks", "upload_ingestion", "hybrid_retrieval"} else feature["status"]} for feature in FEATURES
    ]
    return {
        "service": service,
        "version": __version__,
        "contract_version": CONTRACT_VERSION,
        "environment": settings.environment,
        "stage": 4 if is_backend else 1,
        "implementation": "hybrid_retrieval" if is_backend else "foundation_only",
        "authentication_implemented": is_backend,
        "ingestion_enabled": settings.ingestion_enabled if is_backend else False,
        "retrieval_enabled": settings.retrieval_enabled if is_backend else False,
        "features": features,
    }


def error_response(
    request: Request,
    status_code: int,
    code: str,
    message: str,
    details: list[dict[str, str | list[str | int]]] | None = None,
) -> JSONResponse:
    request_id = getattr(request.state, "request_id", normalize_request_id(None))
    body = ErrorEnvelope(
        error=ErrorBody(
            code=code,
            message=message,
            request_id=request_id,
            retriable=status_code in {429, 502, 503, 504},
            details=details or [],
        )
    )
    return JSONResponse(
        status_code=status_code,
        content=body.model_dump(mode="json"),
        headers={"X-Request-ID": request_id, "Cache-Control": "no-store"},
    )


def build_app(
    service: ServiceName, settings: Settings, probes: dict[str, Probe] | None = None
) -> FastAPI:
    configure_logging(settings.log_level)
    app = FastAPI(
        title=f"Document Assistant — {service} foundation",
        version=__version__,
        description=(
            "Local development only. Backend: accounts, notebooks, ingestion and local hybrid retrieval. "
            "Parser library runs in background workers. RAG HTTP API: diagnostics only. "
            "Embedding/search require explicit configuration. OCR and answer generation are NOT implemented."
        ),
    )
    app.state.settings = settings
    configured_probes = probes if probes is not None else probes_for(settings)
    app.state.probes = configured_probes

    app.add_middleware(TrustedHostMiddleware, allowed_hosts=["localhost", "127.0.0.1", "testserver"])
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=service == "backend",
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"] if service == "backend" else ["GET"],
        allow_headers=["X-Request-ID", "X-CSRF-Token", "Content-Type", "Idempotency-Key"],
        expose_headers=["X-Request-ID"],
    )
    app.add_middleware(RequestContextMiddleware, service=service)

    @app.exception_handler(HTTPException)
    async def handle_http_error(request: Request, exc: HTTPException) -> JSONResponse:
        return error_response(
            request, exc.status_code, "http_error", HTTPStatus(exc.status_code).phrase
        )

    @app.exception_handler(RequestValidationError)
    async def handle_validation(request: Request, exc: RequestValidationError) -> JSONResponse:
        details: list[dict[str, str | list[str | int]]] = [
            {"location": list(error["loc"]), "type": error["type"]} for error in exc.errors()
        ]
        return error_response(request, 422, "validation_error", "Request validation failed", details)

    @app.exception_handler(Exception)
    async def handle_unexpected(request: Request, exc: Exception) -> JSONResponse:
        logging.getLogger("doc_assistant.errors").error(
            "unhandled_request_error",
            extra={
                "service": service,
                "error_type": type(exc).__name__,
                "request_id": getattr(request.state, "request_id", ""),
            },
        )
        return error_response(request, 500, "internal_error", "An unexpected error occurred")

    @app.get("/health/live", tags=["health"])
    async def live() -> dict[str, str | int]:
        return {"service": service, "status": "alive", "stage": 4 if service == "backend" else 1, "version": __version__}

    @app.get(
        "/health/ready",
        tags=["health"],
        response_model=ReadinessReport,
        responses={503: {"model": ReadinessReport, "description": "Dependencies are not ready"}},
    )
    async def ready() -> JSONResponse:
        report = await readiness(service, settings, configured_probes)
        return JSONResponse(
            status_code=200 if report.status == "ready" else 503,
            content=report.model_dump(mode="json"),
        )

    @app.get("/api/v1/system/info", tags=["foundation"])
    async def system_info() -> dict[str, Any]:
        return system_information(service, settings)

    @app.get("/api/v1/system/contracts", tags=["foundation"])
    async def schemas() -> dict[str, object]:
        result = contract_schemas()
        if service == "backend":
            result["implemented_business_endpoints"] = True
            result["implemented_endpoint_groups"] = ["auth", "notebooks", "admin_users", "sources"]
        return result

    return app
