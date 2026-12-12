import asyncio
import logging

from backend.jobs.celery_app import app
from backend.jobs.worker import ingest


def run_ingestion(job_id: str) -> None:
    try:
        asyncio.run(ingest(job_id))
    except Exception as exc:
        # DB error strings/tracebacks can include document text, SQL parameters or DSNs.
        # The durable lease reconciler recovers this run; do not log the raw exception.
        logging.getLogger("doc_assistant.worker").warning(
            "ingestion_interrupted", extra={"error_type": type(exc).__name__},
        )


process_document = app.task(name="knowrag.ingest")(run_ingestion)


def run_index(identity: str) -> None:
    from backend.retrieval.jobs import index_version

    try:
        asyncio.run(index_version(identity))
    except Exception as exc:
        logging.getLogger("doc_assistant.worker").warning(
            "indexing_interrupted", extra={"error_type": type(exc).__name__},
        )


process_index = app.task(name="knowrag.index")(run_index)
