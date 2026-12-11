from drf_spectacular.utils import extend_schema, inline_serializer
from rest_framework import serializers, status
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from . import health

_HealthResponse = inline_serializer(
    name="HealthResponse",
    fields={
        "status": serializers.ChoiceField(choices=["ok", "degraded"]),
        "checks": serializers.DictField(child=serializers.CharField()),
    },
)


class LivenessView(APIView):
    """Answers as long as the process can serve requests. No dependency checks."""

    authentication_classes = ()
    permission_classes = ()

    @extend_schema(responses={200: _HealthResponse}, tags=["health"])
    def get(self, request: Request) -> Response:
        return Response({"status": "ok", "checks": {}})


class ReadinessView(APIView):
    """Reports whether the API can reach its database and task broker."""

    authentication_classes = ()
    permission_classes = ()

    @extend_schema(responses={200: _HealthResponse, 503: _HealthResponse}, tags=["health"])
    def get(self, request: Request) -> Response:
        results = {"database": health.check_database(), "broker": health.check_broker()}
        checks = {name: error or "ok" for name, error in results.items()}
        healthy = all(error is None for error in results.values())
        return Response(
            {"status": "ok" if healthy else "degraded", "checks": checks},
            status=status.HTTP_200_OK if healthy else status.HTTP_503_SERVICE_UNAVAILABLE,
        )
