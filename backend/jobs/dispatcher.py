"""Durable outbox delivery, expired-lease recovery and delayed S3 garbage collection."""

import argparse
import asyncio
import logging
from collections.abc import Callable
from typing import Any

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import async_sessionmaker

import backend.db.registry  # noqa: F401
from backend.core.security import now
from backend.jobs.models import IngestionJob, JobOutbox
from backend.jobs.worker import lock_job
from backend.sources.models import StoredObject
from backend.sources.service import OBJECT_GRACE_SECONDS
from backend.sources.storage import ObjectStorage, StorageUnavailable
from shared.common.config import Settings, get_settings
from shared.common.db import make_engine


def send_job(job_id: str) -> None:
    from backend.jobs.tasks import process_document

    process_document.apply_async(args=[job_id])


async def tick(
    settings: Settings, sender: Callable[[str], Any] = send_job, storage: ObjectStorage | None = None,
) -> dict[str, int]:
    if not settings.ingestion_enabled or not settings.database_enabled:
        raise ValueError("Enable database and ingestion before starting the dispatcher")
    engine = make_engine(settings.database_url.get_secret_value())
    factory = async_sessionmaker(engine, expire_on_commit=False)
    counts = {"recovered": 0, "dispatched": 0, "deleted_objects": 0}
    try:
        async with factory() as db:
            expired = (await db.scalars(select(IngestionJob.id).where(
                IngestionJob.status == "processing", IngestionJob.lease_expires_at <= now(),
            ).limit(100))).all()
        for job_id in expired:
            async with factory() as db:
                locked = await lock_job(db, job_id)
                if not locked:
                    continue
                source, job = locked
                if job.status != "processing" or (job.lease_expires_at or 0) > now():
                    continue
                job.status = "queued" if job.attempts < 3 else "failed"
                if source.deleted_at is not None or source.notebook_id is None:
                    job.status = "cancelled"
                job.stage, job.error_code, job.updated_at = job.status, "worker_lost", now()
                job.run_token, job.lease_expires_at = None, None
                obj = await db.get(StoredObject, job.artifact_key) if job.artifact_key else None
                if obj and obj.state != "active":
                    obj.state, obj.not_before = "delete_pending", now() + OBJECT_GRACE_SECONDS
                outbox = await db.get(JobOutbox, job.id)
                if outbox:
                    outbox.available_at = now()
                await db.commit()
                counts["recovered"] += 1
        async with factory() as db:
            pending = (await db.scalars(select(JobOutbox.job_id).join(IngestionJob).where(
                IngestionJob.status == "queued", JobOutbox.available_at <= now(),
            ).order_by(JobOutbox.available_at).limit(50))).all()
        for job_id in pending:
            async with factory() as db:
                result = await db.execute(update(JobOutbox).where(
                    JobOutbox.job_id == job_id, JobOutbox.available_at <= now(),
                ).values(available_at=now() + 30, deliveries=JobOutbox.deliveries + 1).returning(JobOutbox.job_id))
                reserved = result.scalar_one_or_none()
                await db.commit()
                if reserved is None:
                    continue
            try:
                await asyncio.to_thread(sender, job_id)
                counts["dispatched"] += 1
            except Exception:
                # Durable outbox remains queued; next dispatch retries without losing identity.
                logging.getLogger("doc_assistant.dispatcher").warning("broker_delivery_deferred")
                break  # A broker outage must not multiply the timeout by all 50 due jobs.
        try:
            storage = storage or ObjectStorage(settings)
        except StorageUnavailable:
            return counts
        async with factory() as db:
            keys = (await db.scalars(select(StoredObject.key).where(
                StoredObject.state.in_(["staging", "delete_pending"]), StoredObject.not_before <= now(),
            ).order_by(StoredObject.not_before).limit(100))).all()
        for key in keys:
            reservation = now() + 60
            async with factory() as db:
                result = await db.execute(update(StoredObject).where(
                    StoredObject.key == key, StoredObject.state != "active", StoredObject.not_before <= now(),
                ).values(state="delete_pending", not_before=reservation,
                         attempts=StoredObject.attempts + 1).returning(StoredObject.key))
                reserved = result.scalar_one_or_none()
                await db.commit()
                if reserved is None:
                    continue
            try:
                await asyncio.to_thread(storage.delete, key)
            except StorageUnavailable:
                break  # Return to lease recovery/dispatch instead of timing out on 100 objects.
            async with factory() as db:
                # Keep the tombstone and periodically re-delete: a very late PUT must not
                # become an untracked object just because the first DELETE already succeeded.
                await db.execute(update(StoredObject).where(
                    StoredObject.key == key, StoredObject.state != "active", StoredObject.not_before == reservation,
                ).values(state="delete_pending", not_before=now() + 3600))
                await db.commit()
                counts["deleted_objects"] += 1
        return counts
    finally:
        await engine.dispose()


async def loop(once: bool) -> None:
    settings = get_settings()
    while True:
        try:
            await tick(settings)
        except Exception as exc:
            logging.getLogger("doc_assistant.dispatcher").warning(
                "dispatcher_tick_deferred", extra={"error_type": type(exc).__name__},
            )
            if once:
                raise SystemExit("Dispatcher failed; verify database, migrations and storage configuration") from None
        if settings.retrieval_enabled:
            from backend.retrieval.dispatcher import tick as retrieval_tick

            try:
                await retrieval_tick(settings)
            except Exception as exc:
                logging.getLogger("doc_assistant.dispatcher").warning(
                    "retrieval_tick_deferred", extra={"error_type": type(exc).__name__},
                )
                if once:
                    raise SystemExit("Retrieval dispatcher failed; verify migrations and embedding configuration") from None
        if once:
            return
        await asyncio.sleep(2)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--once", action="store_true")
    args = parser.parse_args()
    try:
        asyncio.run(loop(args.once))
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
