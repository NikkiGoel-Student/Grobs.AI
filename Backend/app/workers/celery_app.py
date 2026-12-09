"""
Celery app. Redis and a worker are required outside tests (D-005); under ENVIRONMENT=testing tasks
run eagerly in-process.

    celery -A app.workers.celery_app worker -P solo -l info     (Windows)
    celery -A app.workers.celery_app beat -l info               (schedule: exactly one instance)
"""
from celery import Celery
from celery.schedules import crontab
from kombu import Queue

from app.core.config import settings

celery = Celery("grobsai", include=["app.modules.resumes.tasks", "app.modules.jobs.tasks", "app.workers.email", "app.modules.notifications.tasks"])
celery.conf.update(
    broker_url=settings.CELERY_BROKER_URL,
    result_backend=None,                      # status lives in the database; results are never read
    task_ignore_result=True,
    task_serializer="json", accept_content=["json"], timezone="UTC", enable_utc=True,
    task_acks_late=True, task_reject_on_worker_lost=True, worker_prefetch_multiplier=1,
    task_time_limit=1800, task_soft_time_limit=1740,
    broker_connection_timeout=5, broker_connection_retry_on_startup=True,
    task_publish_retry_policy={"max_retries": 2, "interval_start": 0, "interval_step": 0.5, "interval_max": 1},
    broker_transport_options={"visibility_timeout": 3600, "queue_order_strategy": "priority"},
    task_queues=(Queue("high"), Queue("default"), Queue("low")), task_default_queue="default",
    task_routes={"resumes.*": {"queue": "high"}, "email.*": {"queue": "default"}, "jobs.*": {"queue": "low"}},
    beat_schedule={
        "ingest-jobs": {"task": "jobs.ingest", "schedule": crontab(minute=7, hour="*/6")},
        "sweep-stuck-resumes": {"task": "resumes.sweep_stuck", "schedule": 120.0},
        "reminders": {"task": "notifications.reminders", "schedule": crontab(minute=0, hour=8)},
        "job-matches": {"task": "jobs.notify_matches", "schedule": crontab(minute=30, hour=9)},
    },
)
if settings.ENVIRONMENT.lower() == "testing":
    celery.conf.update(task_always_eager=True, task_eager_propagates=False, broker_url="memory://")
