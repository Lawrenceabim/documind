from typing import ClassVar

from django.db import models

from apps.tenancy.models import TenantOwnedModel, TenantQuerySet


class KnowledgeBase(TenantOwnedModel):
    """A named collection of documents that is searched together."""

    name = models.CharField(max_length=120)
    description = models.TextField(blank=True)

    objects = TenantQuerySet["KnowledgeBase"].as_manager()

    class Meta:
        constraints: ClassVar[list[models.BaseConstraint]] = [
            models.UniqueConstraint(
                fields=["organisation", "name"], name="knowledge_base_name_unique_in_org"
            ),
        ]

    def __str__(self) -> str:
        return self.name
