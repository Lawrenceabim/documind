from typing import Any

from rest_framework import serializers

from .models import User


class LoginSerializer(serializers.Serializer[Any]):
    email = serializers.EmailField()
    # Spaces can be part of a password, so they are not trimmed.
    password = serializers.CharField(max_length=128, trim_whitespace=False)


class UserSerializer(serializers.ModelSerializer[User]):
    class Meta:
        model = User
        fields = ("id", "email")
        read_only_fields = fields


class SessionSerializer(serializers.Serializer[Any]):
    user = UserSerializer(allow_null=True, help_text="Null when nobody is signed in.")
