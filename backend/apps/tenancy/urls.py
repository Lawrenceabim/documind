from django.urls import path

from .views import MemberListView, OrganisationDetailView, OrganisationListView

app_name = "tenancy"

urlpatterns = [
    path("organisations/", OrganisationListView.as_view(), name="organisation-list"),
    path(
        "organisations/<uuid:org_id>/", OrganisationDetailView.as_view(), name="organisation-detail"
    ),
    path("organisations/<uuid:org_id>/members/", MemberListView.as_view(), name="member-list"),
]
