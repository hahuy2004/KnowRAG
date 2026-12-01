import asyncio
from collections.abc import Awaitable, Callable
from time import perf_counter
from typing import Literal

import httpx
from pydantic import BaseModel
from redis.asyncio import Redis
from sqlalchemy import text

from shared.common.config import Settings
from shared.common.db import make_engine
from shared.common.observability import request_id_context

ServiceName = Literal["backend", "rag"]
Probe = Callable[[], Awaitable[None]]


class DependencyState(BaseModel):
    name: str
    status: Literal["ok", "unavailable", "not_configured"]
    duration_ms: float
    error_code: str | None = None


class ReadinessReport(BaseModel):
    service: ServiceName
    stage: int = 1
    status: Literal["ready", "not_ready"]
    readiness_scope: Literal["infrastructure_only"] = "infrastructure_only"
    business_features_ready: bool = False
    request_id: str
    checks: list[DependencyState]


async def database_probe(settings: Settings) -> None:
    engine = make_engine(settings.database_url.get_secret_value())
    try:
        async with engine.connect() as connection:
            await connection.execute(text("SELECT 1"))
    finally:
        await engine.dispose()


async def redis_probe(settings: Settings) -> None:
    client = Redis.from_url(
        settings.redis_url.get_secret_value(),
        socket_connect_timeout=settings.dependency_timeout_seconds,
        socket_timeout=settings.dependency_timeout_seconds,
    )
    try:
        if not await client.ping():
            raise RuntimeError("Redis did not acknowledge")
    finally:
        await client.aclose()


async def http_probe(settings: Settings, dependency: Literal["search", "storage", "rag"]) -> None:
    base = {
        "search": settings.search_url,
        "storage": settings.storage_url,
        "rag": settings.rag_url,
    }[dependency]
    path = {
        "search": "/_cluster/health",
        "storage": "/minio/health/ready",
        "rag": "/health/ready",
    }[dependency]
    auth = (
        httpx.BasicAuth(settings.search_username, settings.search_password.get_secret_value())
        if dependency == "search"
        else None
    )
    async with httpx.AsyncClient(
        timeout=settings.dependency_timeout_seconds, follow_redirects=False, trust_env=False
    ) as client:
        response = await client.get(
            base + path, auth=auth, headers={"X-Request-ID": request_id_context.get()}
        )
        response.raise_for_status()
        if dependency == "search":
            if response.json().get("status") not in {"green", "yellow"}:
                raise RuntimeError("Search cluster is not usable")
        elif dependency == "rag":
            body = response.json()
            if body.get("service") != "rag" or body.get("status") != "ready":
                raise RuntimeError("RAG readiness has not passed")


def probes_for(settings: Settings) -> dict[str, Probe]:
    async def database() -> None:
        await database_probe(settings)

    async def redis() -> None:
        await redis_probe(settings)

    async def search() -> None:
        await http_probe(settings, "search")

    async def storage() -> None:
        await http_probe(settings, "storage")

    async def rag() -> None:
        await http_probe(settings, "rag")

    return {"database": database, "redis": redis, "search": search, "storage": storage, "rag": rag}


def required_dependencies(service: ServiceName) -> tuple[str, ...]:
    return ("database", "redis", "storage", "rag") if service == "backend" else (
        "redis",
        "search",
        "storage",
    )


async def check_dependency(
    name: str, enabled: bool, probe: Probe, timeout_seconds: float
) -> DependencyState:
    if not enabled:
        return DependencyState(
            name=name, status="not_configured", duration_ms=0, error_code="dependency_disabled"
        )
    started = perf_counter()
    try:
        async with asyncio.timeout(timeout_seconds):
            await probe()
        return DependencyState(
            name=name, status="ok", duration_ms=round((perf_counter() - started) * 1000, 2)
        )
    except Exception:
        # Never return or log exception text: it can contain DSNs, passwords or provider data.
        return DependencyState(
            name=name,
            status="unavailable",
            duration_ms=round((perf_counter() - started) * 1000, 2),
            error_code="dependency_unavailable",
        )


async def readiness(
    service: ServiceName, settings: Settings, probes: dict[str, Probe]
) -> ReadinessReport:
    checks = await asyncio.gather(
        *(
            check_dependency(
                name,
                bool(getattr(settings, f"{name}_enabled")),
                probes[name],
                settings.dependency_timeout_seconds,
            )
            for name in required_dependencies(service)
        )
    )
    return ReadinessReport(
        service=service,
        stage=3 if service == "backend" else 1,
        status="ready" if all(check.status == "ok" for check in checks) else "not_ready",
        request_id=request_id_context.get(),
        checks=list(checks),
    )
