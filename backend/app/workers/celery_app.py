from __future__ import annotations

from celery import Celery
from app.core.config import get_settings

settings = get_settings()

celery_app = Celery(
    "outreach_platform",
    broker=settings.CELERY_BROKER_URL,
    backend=settings.CELERY_RESULT_BACKEND,
    include=["app.workers.tasks"],
)

celery_app.conf.update(
    task_serializer="json",
    accept_content=["json"],
    result_serializer="json",
    timezone="UTC",
    enable_utc=True,
    task_acks_late=True,
    worker_prefetch_multiplier=1,
    task_reject_on_worker_lost=True,
    broker_transport_options={"visibility_timeout": 21600},
    beat_schedule={
        "process-due-followups-every-5m": {
            "task": "app.workers.tasks.process_due_followups_task",
            "schedule": 300.0,
        },
        "poll-inbox-replies-every-10m": {
            "task": "app.workers.tasks.poll_all_replies_task",
            "schedule": 600.0,
        },
        "recover-stalled-jobs-every-15m": {
            "task": "app.workers.tasks.recover_stalled_jobs_task",
            "schedule": 900.0,
        },
    },
)
