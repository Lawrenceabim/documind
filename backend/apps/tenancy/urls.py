from django.urls import path

from .views import (
    ApiKeyDetailView,
    ApiKeyListView,
    MemberListView,
    OrganisationDetailView,
    OrganisationListView,
    UsageView,
)

app_name = "tenancy"

urlpatterns = [
    path("organisations/", OrganisationListView.as_view(), name="organisation-list"),
    path(
        "organisations/<uuid:org_id>/", OrganisationDetailView.as_view(), name="organisation-detail"
    ),
    path("organisations/<uuid:org_id>/members/", MemberListView.as_view(), name="member-list"),
    path("organisations/<uuid:org_id>/api-keys/", ApiKeyListView.as_view(), name="api-key-list"),
    path(
        "organisations/<uuid:org_id>/api-keys/<uuid:key_id>/",
        ApiKeyDetailView.as_view(),
        name="api-key-detail",
    ),
    path("organisations/<uuid:org_id>/usage/", UsageView.as_view(), name="usage"),
]
