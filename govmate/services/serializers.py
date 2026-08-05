"""Serializers for the services app."""

from rest_framework import serializers

from govmate.agencies.serializers import AgencySerializer

from .models import Category, GovernmentService, RequiredDocumentType, ServiceStep


class CategorySerializer(serializers.ModelSerializer):
    class Meta:
        model = Category
        fields = ["id", "slug", "name", "name_fr", "position", "is_active"]
        read_only_fields = ["id"]


class ServiceStepSerializer(serializers.ModelSerializer):
    class Meta:
        model = ServiceStep
        fields = [
            "id",
            "service",
            "position",
            "title",
            "instructions",
            "completion_guidance",
            "is_mandatory",
            "is_active",
        ]
        read_only_fields = ["id"]


class RequiredDocumentTypeSerializer(serializers.ModelSerializer):
    class Meta:
        model = RequiredDocumentType
        fields = [
            "id",
            "service",
            "service_step",
            "name",
            "description",
            "is_mandatory",
            "accepted_file_types",
            "validation_notes",
        ]
        read_only_fields = ["id"]


class ServiceListSerializer(serializers.ModelSerializer):
    agency_name = serializers.CharField(source="agency.name", read_only=True)
    category_slug = serializers.CharField(source="category.slug", read_only=True)
    category_name = serializers.CharField(source="category.name", read_only=True)

    class Meta:
        model = GovernmentService
        fields = [
            "id",
            "name",
            "slug",
            "country",
            "category_slug",
            "category_name",
            "agency_name",
            "short_description",
            "estimated_processing_time_text",
            "official_service_url",
            "is_demo_data",
            "last_verified_at",
        ]


class ServiceDetailSerializer(ServiceListSerializer):
    agency = AgencySerializer(read_only=True)
    category = CategorySerializer(read_only=True)
    steps = ServiceStepSerializer(source="active_steps", many=True, read_only=True)
    required_documents = RequiredDocumentTypeSerializer(many=True, read_only=True)

    class Meta(ServiceListSerializer.Meta):
        fields = ServiceListSerializer.Meta.fields + [
            "agency",
            "category",
            "full_description",
            "eligibility_summary",
            "version",
            "steps",
            "required_documents",
        ]


class AdminServiceSerializer(serializers.ModelSerializer):
    """Writable serializer for content administrators (PK-based relations)."""

    class Meta:
        model = GovernmentService
        fields = [
            "id",
            "agency",
            "category",
            "name",
            "slug",
            "country",
            "short_description",
            "full_description",
            "eligibility_summary",
            "estimated_processing_time_text",
            "official_service_url",
            "is_active",
            "is_demo_data",
            "version",
            "last_verified_at",
            "verified_by",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["id", "created_at", "updated_at"]
