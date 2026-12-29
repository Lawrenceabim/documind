from celery import shared_task

from .services import send_password_reset


@shared_task(
    name="accounts.send_password_reset",
    autoretry_for=(OSError,),  # the mail server cannot be reached, or refuses
    max_retries=3,
    retry_backoff=5,
)
def send_password_reset_task(email: str) -> None:
    send_password_reset(email)
