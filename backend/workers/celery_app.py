"""
Celery Application Configuration
"""
from celery import Celery
from backend.core.config import settings

# Create Celery app
celery_app = Celery(
    "kinetic_workers",
    broker=settings.CELERY_BROKER_URL,
    backend=settings.CELERY_RESULT_BACKEND,
    include=["backend.workers.tasks"]
)

# Configure Celery
celery_app.conf.update(
    task_serializer="json",
    accept_content=["json"],
    result_serializer="json",
    timezone="UTC",
    enable_utc=True,
    task_track_started=True,
    task_time_limit=3600,  # 1 hour max per task
    worker_prefetch_multiplier=1,
    worker_max_tasks_per_child=50,
    beat_schedule={} if settings.ENVIRONMENT == "development" and not settings.INGEST_DATABASE_URL else {
        "dispatch-ingest-outbox": {
            "task": "workers.tasks.dispatch_ingest_outbox",
            "schedule": 10.0,
            "options": {"queue": "control"},
        },
        "reconcile-ingest": {
            "task": "workers.tasks.reconcile_ingest",
            "schedule": 300.0,
            "options": {"queue": "control"},
        },
    },
)
