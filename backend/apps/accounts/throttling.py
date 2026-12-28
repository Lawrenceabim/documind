from rest_framework.request import Request
from rest_framework.throttling import SimpleRateThrottle
from rest_framework.views import APIView


class LoginThrottle(SimpleRateThrottle):
    """Slows down password guessing against one account.

    It counts per email and not per IP address, because an attacker can change address
    and people in one office share theirs.
    """

    scope = "login"
    rate = "10/min"

    def get_cache_key(self, request: Request, view: APIView) -> str | None:
        data = request.data
        email = str(data.get("email", "")).strip().lower() if isinstance(data, dict) else ""
        return self.cache_format % {"scope": self.scope, "ident": email}
