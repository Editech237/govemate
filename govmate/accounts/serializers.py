"""Serializers for the accounts app."""

from django.contrib.auth import get_user_model
from rest_framework import serializers

UserModel = get_user_model()


class RegisterSerializer(serializers.ModelSerializer):
    """Citizen self-registration. Admins are created via management command."""

    password = serializers.CharField(write_only=True, min_length=8)

    class Meta:
        model = UserModel
        fields = [
            "id",
            "email",
            "password",
            "first_name",
            "last_name",
            "phone_number",
            "country",
            "region",
            "preferred_language",
            "role",
        ]
        read_only_fields = ["id", "role"]

    def create(self, validated_data):
        password = validated_data.pop("password")
        user = UserModel(**validated_data)
        user.set_password(password)
        user.save()
        return user


class UserSerializer(serializers.ModelSerializer):
    class Meta:
        model = UserModel
        fields = [
            "id",
            "email",
            "first_name",
            "last_name",
            "phone_number",
            "country",
            "region",
            "preferred_language",
            "role",
            "date_joined",
        ]
        read_only_fields = ["id", "role", "date_joined"]


class MeUpdateSerializer(serializers.ModelSerializer):
    class Meta:
        model = UserModel
        fields = [
            "first_name",
            "last_name",
            "phone_number",
            "country",
            "region",
            "preferred_language",
        ]
