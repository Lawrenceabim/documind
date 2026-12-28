from django.urls import path

from .views import (
    AnswerView,
    DocumentDetailView,
    DocumentListView,
    DocumentVersionListView,
    KnowledgeBaseDetailView,
    KnowledgeBaseListView,
    LanguageModelView,
    SearchQualityView,
    SearchView,
    TopicView,
)

app_name = "knowledge"

urlpatterns = [
    path("language-model/", LanguageModelView.as_view(), name="language-model"),
    path("search-quality/", SearchQualityView.as_view(), name="search-quality"),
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
    path(
        "organisations/<uuid:org_id>/knowledge-bases/<uuid:kb_id>/documents/",
        DocumentListView.as_view(),
        name="document-list",
    ),
    path(
        "organisations/<uuid:org_id>/knowledge-bases/<uuid:kb_id>/documents/<uuid:document_id>/",
        DocumentDetailView.as_view(),
        name="document-detail",
    ),
    path(
        "organisations/<uuid:org_id>/knowledge-bases/<uuid:kb_id>/documents/<uuid:document_id>"
        "/versions/",
        DocumentVersionListView.as_view(),
        name="document-version-list",
    ),
    path(
        "organisations/<uuid:org_id>/knowledge-bases/<uuid:kb_id>/search/",
        SearchView.as_view(),
        name="search",
    ),
    path(
        "organisations/<uuid:org_id>/knowledge-bases/<uuid:kb_id>/answers/",
        AnswerView.as_view(),
        name="answer",
    ),
    path(
        "organisations/<uuid:org_id>/knowledge-bases/<uuid:kb_id>/topics/",
        TopicView.as_view(),
        name="topic-list",
    ),
]
