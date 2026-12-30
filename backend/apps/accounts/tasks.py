from celery import shared_task

from .services import send_password_reset
from .sign_up import send_sign_up


@shared_task(
    name="accounts.send_password_reset",
    autoretry_for=(OSError,),  # the mail server cannot be reached, or refuses
    max_retries=3,
    retry_backoff=5,
)
def send_password_reset_task(email: str) -> None:
    send_password_reset(email)


@shared_task(name="accounts.send_sign_up", autoretry_for=(OSError,), max_retries=3, retry_backoff=5)
def send_sign_up_task(email: str) -> None:
    send_sign_up(email)
