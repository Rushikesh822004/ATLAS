"""
ATLAS — Celery Worker Configuration
Background task processing for long-running analysis jobs.
"""
from __future__ import annotations

from celery import Celery

from app.core.config import get_settings

settings = get_settings()

celery_app = Celery(
    "atlas",
    broker=settings.CELERY_BROKER_URL,
    backend=settings.REDIS_URL,
    include=["app.workers.tasks"],
)

celery_app.conf.update(
    task_serializer="json",
    accept_content=["json"],
    result_serializer="json",
    timezone="UTC",
    enable_utc=True,
    task_track_started=True,
    task_acks_late=True,
    worker_prefetch_multiplier=1,
    task_queues={
        "atlas_tasks": {"exchange": "atlas_tasks", "routing_key": "atlas.#"},
    },
    task_default_queue="atlas_tasks",
    task_routes={
        "app.workers.tasks.*": {"queue": "atlas_tasks"},
    },
)

