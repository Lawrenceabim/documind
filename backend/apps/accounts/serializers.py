from typing import Any

from rest_framework import serializers

from .models import User


class LoginSerializer(serializers.Serializer[Any]):
    email = serializers.EmailField()
    # Spaces can be part of a password, so they are not trimmed.
    password = serializers.CharField(max_length=128, trim_whitespace=False)


class PasswordResetSerializer(serializers.Serializer[Any]):
    email = serializers.EmailField()


class PasswordResetSentSerializer(serializers.Serializer[Any]):
    test_inbox = serializers.URLField(
        allow_null=True,
        help_text="Where to read the email when DocuMind keeps emails on this computer. "
        "Null when it sends real ones.",
    )


class SignUpSerializer(serializers.Serializer[Any]):
    email = serializers.EmailField()


class NewPasswordSerializer(serializers.Serializer[Any]):
    token = serializers.CharField(max_length=200, help_text="The part of the link after the #.")
    password = serializers.CharField(max_length=128, trim_whitespace=False)


class UserSerializer(serializers.ModelSerializer[User]):
    is_demo = serializers.BooleanField(
        read_only=True,
        help_text="Everyone who tries the demo shares this account. It can only read.",
    )

    expires_at = serializers.DateTimeField(
        read_only=True,
        allow_null=True,
        help_text="When the account and its documents are deleted. Null if they stay.",
    )

    class Meta:
        model = User
        fields = ("id", "email", "is_demo", "expires_at")
        read_only_fields = fields


class SiteLimitsSerializer(serializers.Serializer[Any]):
    max_upload_bytes = serializers.IntegerField()
    max_passages = serializers.IntegerField(
        allow_null=True, help_text="Per document. A page has about eight. Null: no limit."
    )
    max_documents = serializers.IntegerField(allow_null=True, help_text="Per organisation.")
    account_days = serializers.IntegerField(
        allow_null=True, help_text="Accounts are deleted after this many days. Null: never."
    )
    can_add_organisations = serializers.BooleanField()


class SessionSerializer(serializers.Serializer[Any]):
    user = UserSerializer(allow_null=True, help_text="Null when nobody is signed in.")
    demo_available = serializers.BooleanField(
        help_text="Whether visitors can look around without an account."
    )
    sign_up_available = serializers.BooleanField(help_text="Whether anybody can make an account.")
    contact_email = serializers.CharField(
        allow_null=True, help_text="Whom to ask about personal data on this site."
    )
    limits = SiteLimitsSerializer()
