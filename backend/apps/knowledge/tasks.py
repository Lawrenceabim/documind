import logging
import uuid
from typing import Any

from celery import Task, shared_task

from .services import index_document, mark_failed

logger = logging.getLogger(__name__)

MAX_RETRIES = 3


@shared_task(name="knowledge.index_document", bind=True, max_retries=MAX_RETRIES)
def index_document_task(self: "Task[Any, Any]", org_id: str, document_id: str) -> None:
    """Index one document, retrying problems that may pass, such as a lost connection."""
    org, document = uuid.UUID(org_id), uuid.UUID(document_id)
    try:
        index_document(org, document)
    except Exception as error:
        if self.request.retries < MAX_RETRIES:
            raise self.retry(exc=error, countdown=5 * 2**self.request.retries) from error
        logger.exception("Giving up on document %s", document_id)
        mark_failed(org, document, "Indexing failed. Delete the document and upload it again.")
