import hashlib

from rest_framework.request import Request
from rest_framework.views import APIView

from apps.tenancy.limits import MINUTE, UsageLimit


class SignInsPerMinute(UsageLimit):
    """Slows down password guessing against one account.

    It counts per email and not per IP address, because an attacker can change address
    and people in one office share theirs.
    """

    name = "sign_ins_per_minute_per_account"
    window = MINUTE
    message = "Too many tries. The limit is {limit} per minute."
    refuse_when_unavailable = True

    def subject(self, request: Request, view: APIView) -> str:
        data = request.data
        email = str(data.get("email", "")) if isinstance(data, dict) else ""
        # Hashed, so a very long value cannot fill up Redis.
        return hashlib.sha256(email.strip().lower().encode()).hexdigest()
