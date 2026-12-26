from rest_framework import serializers

from .models import KnowledgeBase


class KnowledgeBaseSerializer(serializers.ModelSerializer[KnowledgeBase]):
    class Meta:
        model = KnowledgeBase
        fields = ("id", "name", "description", "created_at")

    def validate_name(self, value: str) -> str:
        organisation = self.context["view"].membership.organisation
        if KnowledgeBase.objects.for_org(organisation).filter(name=value).exists():
            raise serializers.ValidationError("A knowledge base with this name already exists.")
        return value
