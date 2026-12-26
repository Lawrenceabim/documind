import logging
import uuid
from typing import Any

from celery import Task, shared_task

from .services import index_document_version, mark_failed

logger = logging.getLogger(__name__)

MAX_RETRIES = 3


@shared_task(name="knowledge.index_document", bind=True, max_retries=MAX_RETRIES)
def index_document_task(self: "Task[Any, Any]", org_id: str, version_id: str) -> None:
    """Index one uploaded file, retrying problems that may pass, such as a lost connection."""
    org, version = uuid.UUID(org_id), uuid.UUID(version_id)
    try:
        index_document_version(org, version)
    except Exception as error:
        if self.request.retries < MAX_RETRIES:
            raise self.retry(exc=error, countdown=5 * 2**self.request.retries) from error
        logger.exception("Giving up on document version %s", version_id)
        mark_failed(org, version, "Indexing failed. Upload the file again to retry.")
