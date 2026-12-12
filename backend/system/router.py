"""Dashboard aggregation belongs to the backend, not the static frontend."""

from datetime import UTC, datetime
from typing import Any

from fastapi import APIRouter, Request

from shared import __version__
from shared.common.application import system_information
from shared.common.health import readiness

router = APIRouter(prefix="/api/v1/system", tags=["foundation"])


@router.get("/status")
async def system_status(request: Request) -> dict[str, Any]:
    settings = request.app.state.settings
    report = await readiness("backend", settings, request.app.state.probes)
    info = system_information("backend", settings)
    return {
        "request_id": request.state.request_id,
        "checked_at": datetime.now(UTC).isoformat().replace("+00:00", "Z"),
        # This handler executing confirms backend HTTP liveness; no HTTP self-probe needed.
        "live": {
            "available": True,
            "data": {"service": "backend", "status": "alive", "stage": info["stage"], "version": __version__},
        },
        "info": {"available": True, "data": info},
        "ready": {"available": True, "data": report.model_dump(mode="json")},
    }
