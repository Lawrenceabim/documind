from django.urls import path

from .views import KnowledgeBaseDetailView, KnowledgeBaseListView

app_name = "knowledge"

urlpatterns = [
    path(
        "organisations/<uuid:org_id>/knowledge-bases/",
        KnowledgeBaseListView.as_view(),
        name="knowledge-base-list",
    ),
    path(
        "organisations/<uuid:org_id>/knowledge-bases/<uuid:kb_id>/",
        KnowledgeBaseDetailView.as_view(),
        name="knowledge-base-detail",
    ),
]
