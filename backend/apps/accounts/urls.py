from django.urls import path

from .views import (
    DemoView,
    LoginView,
    LogoutView,
    NewPasswordView,
    PasswordResetView,
    SessionView,
)

app_name = "accounts"

urlpatterns = [
    path("auth/session/", SessionView.as_view(), name="session"),
    path("auth/login/", LoginView.as_view(), name="login"),
    path("auth/demo/", DemoView.as_view(), name="demo"),
    path("auth/logout/", LogoutView.as_view(), name="logout"),
    path("auth/password-reset/", PasswordResetView.as_view(), name="password-reset"),
    path("auth/password-reset/confirm/", NewPasswordView.as_view(), name="new-password"),
]
