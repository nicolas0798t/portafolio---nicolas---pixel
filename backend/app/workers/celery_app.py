"""Celery application and beat schedule.

Heavy ingestion never runs inside an HTTP request: the API enqueues these
tasks and returns immediately.
"""

from celery import Celery
from celery.schedules import crontab

from app.core.config import settings

celery_app = Celery(
    "medvanta",
    broker=settings.redis_url,
    backend=settings.redis_url,
    include=["app.workers.tasks"],
)

celery_app.conf.update(
    task_serializer="json",
    result_serializer="json",
    accept_content=["json"],
    timezone="UTC",
    enable_utc=True,
    task_acks_late=True,
    worker_max_tasks_per_child=200,
    task_default_queue="medvanta",
)

celery_app.conf.beat_schedule = {
    "daily-source-synchronization": {
        "task": "medvanta.sync_sources",
        "schedule": crontab(hour=2, minute=0),
    },
    "weekly-evidence-refresh": {
        "task": "medvanta.update_evidence_scores",
        "schedule": crontab(hour=3, minute=0, day_of_week=1),
    },
    "license-verification": {
        "task": "medvanta.verify_licenses",
        "schedule": crontab(hour=4, minute=0, day_of_week=2),
    },
    "stale-evidence-detection": {
        "task": "medvanta.detect_stale_evidence",
        "schedule": crontab(hour=5, minute=0),
    },
    "failed-ingestion-retry": {
        "task": "medvanta.retry_failed_ingestions",
        "schedule": crontab(minute="*/30"),
    },
}
