from django.contrib import admin

from .models import JourneyDocument


@admin.register(JourneyDocument)
class JourneyDocumentAdmin(admin.ModelAdmin):
    list_display = (
        "original_filename",
        "owner",
        "journey",
        "status",
        "file_size_bytes",
        "submitted_at",
    )
    list_filter = ("status",)
    search_fields = ("original_filename", "owner__email")
    readonly_fields = ("checksum", "storage_key")
