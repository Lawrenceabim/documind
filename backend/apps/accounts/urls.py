from django.urls import path

from .views import (
    AccountView,
    ConfirmSignUpView,
    DemoView,
    ExpiredAccountsView,
    LoginView,
    LogoutView,
    NewPasswordView,
    PasswordResetView,
    SessionView,
    SignUpView,
)

app_name = "accounts"

urlpatterns = [
    path("auth/session/", SessionView.as_view(), name="session"),
    path("auth/login/", LoginView.as_view(), name="login"),
    path("auth/demo/", DemoView.as_view(), name="demo"),
    path("auth/logout/", LogoutView.as_view(), name="logout"),
    path("auth/password-reset/", PasswordResetView.as_view(), name="password-reset"),
    path("auth/password-reset/confirm/", NewPasswordView.as_view(), name="new-password"),
    path("auth/sign-up/", SignUpView.as_view(), name="sign-up"),
    path("auth/sign-up/confirm/", ConfirmSignUpView.as_view(), name="confirm-sign-up"),
    path("auth/account/", AccountView.as_view(), name="account"),
    path("auth/expired-accounts/", ExpiredAccountsView.as_view(), name="expired-accounts"),
]
