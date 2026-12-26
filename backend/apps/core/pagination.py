from rest_framework.pagination import CursorPagination


class NewestFirstPagination(CursorPagination):
    """Stable pages even while rows are being added. The id breaks timestamp ties."""

    page_size = 50
    ordering = ("-created_at", "-id")
