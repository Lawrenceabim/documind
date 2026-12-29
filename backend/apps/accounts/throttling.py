import hashlib

from rest_framework.request import Request
from rest_framework.views import APIView

from apps.tenancy.limits import HOUR, MINUTE, UsageLimit


class _PerAccount(UsageLimit):
    """Counts per email in the request, whether or not it has an account."""

    refuse_when_unavailable = True

    def subject(self, request: Request, view: APIView) -> str:
        data = request.data
        email = str(data.get("email", "")) if isinstance(data, dict) else ""
        # Hashed, so a very long value cannot fill up Redis.
        return hashlib.sha256(email.strip().lower().encode()).hexdigest()


class SignInsPerMinute(_PerAccount):
    """Slows down password guessing against one account.

    It counts per email and not per IP address, because an attacker can change address
    and people in one office share theirs.
    """

    name = "sign_ins_per_minute_per_account"
    window = MINUTE
    message = "Too many tries. The limit is {limit} per minute."


class PasswordResetsPerHour(_PerAccount):
    """Stops somebody from filling another person's inbox."""

    name = "password_resets_per_hour_per_account"
    window = HOUR
    message = "Too many reset emails for this address. The limit is {limit} per hour."
