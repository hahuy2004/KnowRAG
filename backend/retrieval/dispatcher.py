"""Reconcile durable indexing jobs, reserve broker delivery and collect stale index builds."""

import asyncio
from collections.abc import Callable
from typing import Any

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import async_sessionmaker

from backend.core.security import now
from backend.db.models import new_id
from backend.retrieval.config import RetrievalError, space_id
from backend.retrieval.elastic import ElasticIndex
from backend.retrieval.jobs import cleanup_marker, discover, lock_job
from backend.retrieval.models import RetrievalJob, SearchCleanup
from shared.common.config import Settings
from shared.common.db import make_engine


def send_job(identity: str) -> None:
    from backend.jobs.tasks import process_index

    process_index.apply_async(args=[identity])


async def tick(
    settings: Settings, sender: Callable[[str], Any] = send_job, index: ElasticIndex | None = None,
) -> dict[str, int]:
    counts = {"discovered": 0, "recovered": 0, "dispatched": 0, "cleaned": 0}
    if not settings.retrieval_enabled or not settings.database_enabled:
        return counts
    space = space_id(settings)
    engine = make_engine(settings.database_url.get_secret_value())
    factory = async_sessionmaker(engine, expire_on_commit=False)
    try:
        async with factory() as db:
            counts["discovered"] = await discover(db, settings)
        async with factory() as db:
            expired = (await db.scalars(select(RetrievalJob.id).where(
                RetrievalJob.status == "indexing", RetrievalJob.lease_expires_at <= now(),
            ).limit(100))).all()
        for identity in expired:
            async with factory() as db:
                locked = await lock_job(db, identity)
                if locked is None:
                    continue
                source, job = locked
                if job.status != "indexing" or (job.lease_expires_at or 0) > now():
                    continue
                # Rotate the build: a late old worker cannot overwrite the recovered build.
                await cleanup_marker(db, job)
                job.build_id, job.cursor, job.total_units, job.lexical_only = new_id(), 0, 0, False
                job.status = "queued" if job.attempts < 3 else "failed"
                if source.deleted_at is not None or source.notebook_id is None:
                    job.status = "deleted"
                job.error_code, job.updated_at = "worker_lost", now()
                job.run_token, job.lease_expires_at = None, None
                job.next_attempt_at = now() + 2 ** min(job.attempts, 3)
                await db.commit()
                counts["recovered"] += 1
        async with factory() as db:
            pending = (await db.scalars(select(RetrievalJob.id).where(
                RetrievalJob.status == "queued", RetrievalJob.space_id == space,
                RetrievalJob.next_attempt_at <= now(),
            ).order_by(RetrievalJob.next_attempt_at, RetrievalJob.id).limit(10))).all()
        for identity in pending:
            async with factory() as db:
                reserved = await db.scalar(update(RetrievalJob).where(
                    RetrievalJob.id == identity, RetrievalJob.status == "queued",
                    RetrievalJob.next_attempt_at <= now(),
                ).values(next_attempt_at=now() + 30).returning(RetrievalJob.id))
                await db.commit()
            if reserved:
                try:
                    await asyncio.to_thread(sender, identity)
                    counts["dispatched"] += 1
                except Exception:
                    break
        index = index or ElasticIndex(settings)
        async with factory() as db:
            markers = (await db.scalars(select(SearchCleanup).where(
                SearchCleanup.available_at <= now(),
            ).order_by(SearchCleanup.available_at).limit(20))).all()
        for marker in markers:
            async with factory() as db:
                reserved = await db.scalar(update(SearchCleanup).where(
                    SearchCleanup.id == marker.id, SearchCleanup.available_at <= now(),
                ).values(available_at=now() + 60).returning(SearchCleanup.id))
                await db.commit()
            if not reserved:
                continue
            try:
                await asyncio.to_thread(index.delete_snapshot, marker.index_name, marker.space_id, marker.build_id)
            except RetrievalError:
                break
            async with factory() as db:
                # Retain/revisit markers to catch arbitrarily late old-worker writes.
                await db.execute(update(SearchCleanup).where(SearchCleanup.id == marker.id)
                                 .values(available_at=now() + 3600))
                await db.commit()
            counts["cleaned"] += 1
        return counts
    finally:
        await engine.dispose()
