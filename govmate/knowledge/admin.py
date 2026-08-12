"""Django admin registrations for the knowledge app."""

from django.contrib import admin

from .models import KnowledgeChunk, KnowledgeSource


@admin.register(KnowledgeSource)
class KnowledgeSourceAdmin(admin.ModelAdmin):
    list_display = (
        "title",
        "agency",
        "source_type",
        "verification_status",
        "is_active",
        "is_demo_data",
    )
    list_filter = ("verification_status", "source_type", "is_demo_data", "is_active")
    search_fields = ("title", "official_source_url")
    autocomplete_fields = ("agency", "service")


@admin.register(KnowledgeChunk)
class KnowledgeChunkAdmin(admin.ModelAdmin):
    list_display = ("id", "knowledge_source", "chunk_position", "is_active")
    list_filter = ("is_active", "language")
    search_fields = ("content",)
