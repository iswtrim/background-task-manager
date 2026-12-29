from celery import Celery

from app.core.config import settings

celery_app = Celery(
    "background_task_manager",
    broker=settings.redis_url,
)

celery_app.conf.update(
    task_serializer="json",
    accept_content=["json"],
    task_ignore_result=True,
    imports=("app.tasks.import_tasks",),
    enable_utc=True,
    timezone="UTC"
)
