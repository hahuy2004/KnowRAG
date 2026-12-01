from typing import Any

from celery import Celery

from shared.common.config import get_settings

QUEUE = "knowrag-ingestion"
app: Any = Celery("knowrag", broker=get_settings().redis_url.get_secret_value(), include=["backend.jobs.tasks"])
app.conf.update(
    accept_content=["json"], task_serializer="json", result_serializer="json",
    task_ignore_result=True, task_acks_late=True, task_reject_on_worker_lost=True,
    worker_prefetch_multiplier=1, task_default_queue=QUEUE,
    broker_connection_timeout=3, broker_connection_retry_on_startup=True,
    broker_transport_options={"visibility_timeout": 300, "socket_timeout": 3, "socket_connect_timeout": 3},
    task_publish_retry=False,
)
