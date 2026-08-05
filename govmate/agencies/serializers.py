"""Serializers for the agencies app."""

from rest_framework import serializers

from .models import GovernmentAgency


class AgencySerializer(serializers.ModelSerializer):
    class Meta:
        model = GovernmentAgency
        fields = [
            "id",
            "name",
            "slug",
            "country",
            "description",
            "official_website",
            "is_active",
            "is_demo_data",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["id", "created_at", "updated_at"]
