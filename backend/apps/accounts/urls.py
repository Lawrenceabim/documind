from django.urls import path

from .views import LoginView, LogoutView, SessionView

app_name = "accounts"

urlpatterns = [
    path("auth/session/", SessionView.as_view(), name="session"),
    path("auth/login/", LoginView.as_view(), name="login"),
    path("auth/logout/", LogoutView.as_view(), name="logout"),
]
