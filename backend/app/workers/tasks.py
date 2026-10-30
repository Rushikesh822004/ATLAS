"""
ATLAS — Background Tasks
Celery tasks for async analysis operations.
"""
from __future__ import annotations

from app.core.logging import get_logger
from app.workers.celery_app import celery_app

logger = get_logger(__name__)


@celery_app.task(name="app.workers.tasks.analyze_change", bind=True, max_retries=3)
def analyze_change_task(self, change_id: str) -> dict:
    """
    Background task: run consequence analysis for a change request.
    This task is queued when a change is submitted via the API.
    """
    logger.info("analyze_change_task_start", change_id=change_id)
    # Async database operations require a sync adapter in Celery workers
    # Full implementation in Phase 2 when Celery is activated
    return {"change_id": change_id, "status": "queued"}

