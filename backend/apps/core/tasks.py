from celery import shared_task


@shared_task(name="core.ping")
def ping() -> str:
    """Round-trip task used to prove the worker is wired up."""
    return "pong"
