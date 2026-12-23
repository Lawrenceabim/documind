from typing import Any, ClassVar

from rest_framework import serializers

from .models import Membership


class OrganisationSerializer(serializers.ModelSerializer[Membership]):
    """An organisation as the signed-in user sees it, including their own role."""

    id = serializers.UUIDField(source="organisation.id", read_only=True)
    name = serializers.CharField(source="organisation.name", max_length=120)
    created_at = serializers.DateTimeField(source="organisation.created_at", read_only=True)

    class Meta:
        model = Membership
        fields = ("id", "name", "role", "created_at")
        read_only_fields = ("role",)
        extra_kwargs: ClassVar[dict[str, Any]] = {"role": {"help_text": "Your role."}}


class MemberSerializer(serializers.ModelSerializer[Membership]):
    user_id = serializers.UUIDField(read_only=True)
    email = serializers.EmailField(source="user.email", read_only=True)

    class Meta:
        model = Membership
        fields = ("user_id", "email", "role", "created_at")
        read_only_fields = fields
