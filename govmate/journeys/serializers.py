"""Serializers for the journeys app."""

from rest_framework import serializers

from govmate.services.models import GovernmentService, ServiceStep

from .models import CitizenJourney, JourneyStepProgress


class ServiceLightSerializer(serializers.ModelSerializer):
    category_slug = serializers.CharField(source="category.slug", read_only=True)
    agency_name = serializers.CharField(source="agency.name", read_only=True)

    class Meta:
        model = GovernmentService
        fields = ["id", "slug", "name", "category_slug", "agency_name"]


class CurrentStepSerializer(serializers.ModelSerializer):
    class Meta:
        model = ServiceStep
        fields = ["id", "position", "title", "is_mandatory"]


class JourneyStepProgressSerializer(serializers.ModelSerializer):
    position = serializers.IntegerField(source="service_step.position", read_only=True)
    title = serializers.CharField(source="service_step.title", read_only=True)
    is_mandatory = serializers.BooleanField(source="service_step.is_mandatory", read_only=True)

    class Meta:
        model = JourneyStepProgress
        fields = [
            "id",
            "service_step",
            "position",
            "title",
            "is_mandatory",
            "status",
            "citizen_notes",
            "completed_at",
            "updated_at",
        ]
        read_only_fields = fields


class JourneySerializer(serializers.ModelSerializer):
    service_slug = serializers.CharField(source="service.slug", read_only=True)
    service_name = serializers.CharField(source="service.name", read_only=True)
    current_step_title = serializers.CharField(source="current_step.title", read_only=True)

    class Meta:
        model = CitizenJourney
        fields = [
            "id",
            "service_slug",
            "service_name",
            "status",
            "progress_percentage",
            "current_step_title",
            "started_at",
            "completed_at",
            "created_at",
            "updated_at",
        ]
        read_only_fields = fields


class JourneyDetailSerializer(serializers.ModelSerializer):
    service = ServiceLightSerializer(read_only=True)
    current_step = CurrentStepSerializer(read_only=True)
    steps = JourneyStepProgressSerializer(many=True, read_only=True)

    class Meta:
        model = CitizenJourney
        fields = [
            "id",
            "service",
            "status",
            "progress_percentage",
            "current_step",
            "steps",
            "started_at",
            "completed_at",
            "created_at",
            "updated_at",
        ]
        read_only_fields = fields


class JourneyCreateSerializer(serializers.Serializer):
    service = serializers.SlugRelatedField(
        slug_field="slug",
        queryset=GovernmentService.objects.filter(is_active=True),
    )


class StepUpdateSerializer(serializers.Serializer):
    status = serializers.ChoiceField(choices=JourneyStepProgress.Status.choices)
    citizen_notes = serializers.CharField(
        required=False, allow_blank=True, max_length=2000, default=""
    )
