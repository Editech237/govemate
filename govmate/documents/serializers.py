"""Serializers for the documents app."""

from django.urls import reverse
from rest_framework import serializers

from .models import JourneyDocument


class DocumentUploadSerializer(serializers.Serializer):
    journey = serializers.IntegerField()
    step = serializers.IntegerField(required=False, allow_null=True)
    required_document = serializers.IntegerField(required=False, allow_null=True)
    file = serializers.FileField()


class JourneyDocumentSerializer(serializers.ModelSerializer):
    journey_slug = serializers.CharField(source="journey.service.slug", read_only=True)
    service_name = serializers.CharField(source="journey.service.name", read_only=True)
    step_title = serializers.CharField(source="step.title", read_only=True)
    download_url = serializers.SerializerMethodField()

    class Meta:
        model = JourneyDocument
        fields = [
            "id",
            "journey",
            "journey_slug",
            "service_name",
            "step",
            "step_title",
            "required_document",
            "original_filename",
            "file_size_bytes",
            "content_type",
            "checksum",
            "status",
            "submitted_at",
            "review_notes",
            "reviewed_at",
            "download_url",
            "created_at",
            "updated_at",
        ]
        read_only_fields = fields

    def get_download_url(self, obj: JourneyDocument) -> str:
        from django.conf import settings

        if settings.GOVMATE_STORAGE_BACKEND == "s3":
            from govmate.knowledge.storage import get_storage_backend

            return get_storage_backend().presigned_url(obj.storage_key)
        return reverse("document-file", kwargs={"pk": obj.pk})


class AdminReviewSerializer(serializers.Serializer):
    approved = serializers.BooleanField()
    notes = serializers.CharField(required=False, allow_blank=True, default="")
