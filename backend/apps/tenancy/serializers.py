from typing import Any, ClassVar

from rest_framework import serializers

from apps.knowledge.models import KnowledgeBase

from .models import ApiKey, Membership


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


class ApiKeySerializer(serializers.ModelSerializer[ApiKey]):
    created_by = serializers.EmailField(source="created_by.email", default=None, read_only=True)

    class Meta:
        model = ApiKey
        fields = (
            "id",
            "name",
            "access",
            "knowledge_base",
            "prefix",
            "created_by",
            "created_at",
            "last_used_at",
            "revoked_at",
        )
        read_only_fields = fields


class NewApiKeySerializer(serializers.ModelSerializer[ApiKey]):
    class Meta:
        model = ApiKey
        fields = ("name", "access", "knowledge_base")
        extra_kwargs: ClassVar[dict[str, Any]] = {
            "knowledge_base": {
                "help_text": "Limit the key to this knowledge base. Leave out for all of them."
            }
        }

    def validate_knowledge_base(self, value: KnowledgeBase | None) -> KnowledgeBase | None:
        if value and value.organisation_id != self.context["organisation"].id:
            # The same answer as for an id that does not exist.
            self.fields["knowledge_base"].fail("does_not_exist", pk_value=value.pk)
        return value


class CreatedApiKeySerializer(ApiKeySerializer):
    key = serializers.CharField(
        read_only=True, help_text="The secret key. Copy it now, because it is never shown again."
    )

    class Meta(ApiKeySerializer.Meta):
        fields = (*ApiKeySerializer.Meta.fields, "key")  # type: ignore[assignment]
        read_only_fields = fields  # type: ignore[assignment]


class UsageCountSerializer(serializers.Serializer[Any]):
    used = serializers.IntegerField()
    limit = serializers.IntegerField(
        allow_null=True, help_text="Null if there is none, for the owner of the site."
    )


class UsageSerializer(serializers.Serializer[Any]):
    uploads = UsageCountSerializer()
    answers = UsageCountSerializer()
    resets_at = serializers.DateTimeField()
