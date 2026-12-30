"""How often the API may be used.

To limit a costly endpoint, extend its view's `throttle_classes`:

    throttle_classes = (*OrganisationScopedView.throttle_classes, AnswersPerMinute, AnswersPerDay)

Each limit counts calls in a fixed window (a minute, or a UTC day) in Redis. Counting is
atomic, so calls that arrive at the same moment cannot slip past a limit together.
"""

import logging
import time
import uuid
from collections.abc import Iterable
from typing import TYPE_CHECKING, ClassVar, cast

from django.conf import settings
from django.core.cache import cache
from redis.exceptions import RedisError
from rest_framework import status
from rest_framework.exceptions import APIException, ErrorDetail, Throttled
from rest_framework.request import Request
from rest_framework.throttling import BaseThrottle
from rest_framework.views import APIView

from apps.accounts.models import User

from .models import ApiKey

if TYPE_CHECKING:
    from .views import OrganisationScopedView

logger = logging.getLogger(__name__)

MINUTE = 60
HOUR = 60 * MINUTE
DAY = 24 * 60 * 60


class LimitUnavailable(APIException):
    status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    default_detail = "Usage limits cannot be checked right now. Try again shortly."


class UsageLimit(BaseThrottle):
    """At most `settings.USAGE_LIMITS[name]` calls per subject and window."""

    name: ClassVar[str]
    window: ClassVar[int]
    message: ClassVar[str]
    methods: ClassVar[frozenset[str] | None] = None  # None means all
    # What to do when Redis is down: let the call through, or refuse it. Limits on
    # costly work refuse, so an outage never means unlimited use.
    refuse_when_unavailable: ClassVar[bool] = False

    def subject(self, request: Request, view: APIView) -> str:
        """Whose calls are counted together."""
        raise NotImplementedError

    def allow_request(self, request: Request, view: APIView) -> bool:
        if self.methods is not None and request.method not in self.methods:
            return True
        key = self._cache_key(self.subject(request, view))
        try:
            cache.add(key, 0, timeout=self.window)
            return cache.incr(key) <= self.limit()
        except RedisError as problem:
            logger.error("Could not check the limit %s: %s", self.name, problem)
            if self.refuse_when_unavailable:
                raise LimitUnavailable from problem
            return True

    def wait(self) -> float:
        return self.window - time.time() % self.window

    def text(self) -> str:
        return self.message.format(limit=self.limit())

    @classmethod
    def limit(cls) -> int:
        return int(settings.USAGE_LIMITS[cls.name])

    @classmethod
    def used(cls, subject: str) -> int:
        # A refused call is counted too, but it did not use anything.
        return min(cls.asked(subject), cls.limit())

    @classmethod
    def asked(cls, subject: str) -> int:
        try:
            return int(cache.get(cls._cache_key(subject), 0))
        except RedisError as problem:
            raise LimitUnavailable from problem

    @classmethod
    def _cache_key(cls, subject: str) -> str:
        return f"limit:{cls.name}:{int(time.time() // cls.window)}:{subject}"


def check_limits(throttles: Iterable[BaseThrottle], request: Request, view: APIView) -> None:
    """Refuse the request at the first limit that it has reached.

    DRF asks every throttle even after one refuses. A client stuck in a loop would then
    use up its organisation's daily limit with calls that did nothing.
    """
    for throttle in throttles:
        if not throttle.allow_request(request, view):
            detail = throttle.text() if isinstance(throttle, UsageLimit) else None
            wait = throttle.wait()
            refused = Throttled(wait, detail)
            if detail and wait and wait > HOUR:
                # Not "expected available in 54836 seconds". Retry-After still says that.
                refused.detail = ErrorDetail(f"{detail} Try again tomorrow.", refused.default_code)
            raise refused


def _is_demo(request: Request) -> bool:
    return isinstance(request.user, User) and request.user.is_demo


def _is_site_owner(request: Request) -> bool:
    # Not with an API key: that is for programs, and may be shared.
    return isinstance(request.user, User) and request.user.is_site_owner


class PerAddress(UsageLimit):
    """Checked before the API key or session, so it also slows down guessing."""

    name = "requests_per_minute_per_address"
    window = MINUTE
    message = "Too many requests from this address. The limit is {limit} per minute."

    def subject(self, request: Request, view: APIView) -> str:
        return self.get_ident(request)


class PerCaller(UsageLimit):
    """Counts each API key and each signed-in person separately.

    Visitors of the demo share one account, so they are told apart by address.
    """

    name = "requests_per_minute"
    window = MINUTE
    message = "Too many requests. The limit is {limit} per minute."

    def subject(self, request: Request, view: APIView) -> str:
        if isinstance(request.auth, ApiKey):
            return f"key:{request.auth.pk}"
        if _is_demo(request):
            return f"demo:{self.get_ident(request)}"
        return f"user:{request.user.pk}"


class _PerOrganisation(UsageLimit):
    refuse_when_unavailable = True

    def subject(self, request: Request, view: APIView) -> str:
        organisation_id: uuid.UUID = cast("OrganisationScopedView", view).membership.organisation_id
        return str(organisation_id)


class OnSite(UsageLimit):
    """Counts everybody together."""

    window = DAY
    refuse_when_unavailable = True

    def subject(self, request: Request, view: APIView) -> str:
        return "all"


class UploadsPerDay(_PerOrganisation):
    name = "uploads_per_day"
    window = DAY
    message = "This organisation has used its {limit} uploads for today."
    methods = frozenset({"POST"})


class UploadsPerDayOnSite(OnSite):
    name = "uploads_per_day_on_site"
    message = "This site has read its {limit} documents for today."
    methods = frozenset({"POST"})


class AnswersPerMinute(PerCaller):
    name = "answers_per_minute"
    message = "Too many questions. The limit is {limit} per minute."
    refuse_when_unavailable = True


class AnswersPerDay(_PerOrganisation):
    name = "answers_per_day"
    window = DAY
    message = "This organisation has used its {limit} answers for today."

    def allow_request(self, request: Request, view: APIView) -> bool:
        if _is_demo(request):
            return True
        # The owner's answers are counted too, to show them.
        return super().allow_request(request, view) or _is_site_owner(request)


class DemoAnswersPerDay(_PerOrganisation):
    """Of the demo's own, so that accounts cannot use up its answers, nor the other way round."""

    name = "demo_answers_per_day"
    window = DAY
    message = "The demo has used its {limit} answers for today, but search still works."

    def allow_request(self, request: Request, view: APIView) -> bool:
        return not _is_demo(request) or super().allow_request(request, view)


class AnswersPerDayOnSite(OnSite):
    """Not of the site's owner, who would otherwise use up what visitors have."""

    name = "answers_per_day_on_site"
    message = "This site has used its {limit} answers for today, but search still works."

    def allow_request(self, request: Request, view: APIView) -> bool:
        exempt = _is_demo(request) or _is_site_owner(request)
        return exempt or super().allow_request(request, view)


class OrganisationsPerDay(PerCaller):
    """Without this, a new organisation would be a way around the daily limits."""

    name = "new_organisations_per_day"
    window = DAY
    message = "You can create {limit} organisations per day."
    methods = frozenset({"POST"})
    refuse_when_unavailable = True
