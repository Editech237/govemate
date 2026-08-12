"""Serializers for the knowledge app."""

from rest_framework import serializers

from .models import KnowledgeChunk, KnowledgeSource


class KnowledgeSourceSerializer(serializers.ModelSerializer):
    class Meta:
        model = KnowledgeSource
        fields = [
            "id",
            "agency",
            "service",
            "title",
            "source_type",
            "official_source_url",
            "content_text",
            "s3_object_key",
            "language",
            "country",
            "publication_date",
            "effective_date",
            "expiration_date",
            "verification_status",
            "version",
            "checksum",
            "is_active",
            "is_demo_data",
            "last_verified_at",
            "ingestion_errors",
            "created_at",
            "updated_at",
        ]
        read_only_fields = [
            "id",
            "s3_object_key",
            "verification_status",
            "version",
            "checksum",
            "is_active",
            "last_verified_at",
            "ingestion_errors",
            "created_at",
            "updated_at",
        ]


class SourceUploadSerializer(serializers.Serializer):
    file = serializers.FileField()


class ReviewSerializer(serializers.Serializer):
    approved = serializers.BooleanField()
    notes = serializers.CharField(required=False, allow_blank=True, default="")


class KnowledgeChunkSerializer(serializers.ModelSerializer):
    class Meta:
        model = KnowledgeChunk
        fields = [
            "id",
            "chunk_position",
            "content",
            "section_title",
            "page_number",
            "metadata",
            "language",
            "is_active",
            "created_at",
        ]
        read_only_fields = fields


class SearchRequestSerializer(serializers.Serializer):
    query = serializers.CharField(trim_whitespace=True, max_length=1000)
    language = serializers.ChoiceField(choices=["en", "fr"], required=False, default="en")
    country = serializers.CharField(required=False, default="CM", max_length=2)
    category = serializers.CharField(required=False, allow_blank=True, default="")
    service = serializers.CharField(required=False, allow_blank=True, default="")
    limit = serializers.IntegerField(required=False, default=5, min_value=1, max_value=20)
