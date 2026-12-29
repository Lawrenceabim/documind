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


class NewPasswordSerializer(serializers.Serializer[Any]):
    token = serializers.CharField(max_length=200, help_text="The part of the link after the #.")
    password = serializers.CharField(max_length=128, trim_whitespace=False)


class UserSerializer(serializers.ModelSerializer[User]):
    is_demo = serializers.BooleanField(
        read_only=True,
        help_text="Everyone who tries the demo shares this account. It can only read.",
    )

    class Meta:
        model = User
        fields = ("id", "email", "is_demo")
        read_only_fields = fields


class SessionSerializer(serializers.Serializer[Any]):
    user = UserSerializer(allow_null=True, help_text="Null when nobody is signed in.")
    demo_available = serializers.BooleanField(
        help_text="Whether visitors can look around without an account."
    )
