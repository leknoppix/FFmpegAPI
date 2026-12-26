"""Celery application configuration."""

from celery import Celery
from app.core.config import settings

celery_app = Celery(
    "audio_converter",
    broker=settings.celery_broker_url,
    backend=settings.celery_result_backend,
)

celery_app.conf.update(
    task_serializer="json",
    accept_content=["json"],
    result_serializer="json",
    timezone="UTC",
    enable_utc=True,
    task_acks_late=True,
    worker_prefetch_multiplier=1,
    worker_max_tasks_per_child=settings.worker_max_tasks_per_child,
    task_default_retry_delay=60,
    task_max_retries=settings.max_retries,
    task_time_limit=300,
    task_soft_time_limit=270,
)

# Scheduled tasks
celery_app.conf.beat_schedule = {
    "cleanup-expired-files": {
        "task": "app.workers.tasks.cleanup_expired_files",
        "schedule": settings.cleanup_interval_minutes * 60,
    },
    "cleanup-old-jobs": {
        "task": "app.workers.tasks.cleanup_old_jobs",
        "schedule": 3600,  # hourly
    },
}

celery_app.autodiscover_tasks(["app.workers"])