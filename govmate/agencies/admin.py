from django.contrib import admin

from .models import GovernmentAgency


@admin.register(GovernmentAgency)
class GovernmentAgencyAdmin(admin.ModelAdmin):
    list_display = ("name", "country", "is_active", "is_demo_data", "updated_at")
    search_fields = ("name", "description")
    list_filter = ("is_active", "is_demo_data", "country")
    prepopulated_fields = {"slug": ("name",)}
