from django.contrib import admin

from .models import Category, GovernmentService, RequiredDocumentType, ServiceStep


@admin.register(Category)
class CategoryAdmin(admin.ModelAdmin):
    list_display = ("slug", "name", "name_fr", "position", "is_active")
    list_editable = ("position", "is_active")
    search_fields = ("name", "name_fr", "slug")


class ServiceStepInline(admin.TabularInline):
    model = ServiceStep
    extra = 0
    ordering = ("position",)


class RequiredDocumentInline(admin.TabularInline):
    model = RequiredDocumentType
    extra = 0


@admin.register(GovernmentService)
class GovernmentServiceAdmin(admin.ModelAdmin):
    list_display = (
        "name",
        "category",
        "agency",
        "country",
        "is_active",
        "is_demo_data",
        "last_verified_at",
    )
    list_filter = ("is_active", "is_demo_data", "category", "country")
    search_fields = ("name", "short_description", "full_description")
    prepopulated_fields = {"slug": ("name",)}
    inlines = [ServiceStepInline, RequiredDocumentInline]


@admin.register(ServiceStep)
class ServiceStepAdmin(admin.ModelAdmin):
    list_display = ("title", "service", "position", "is_mandatory", "is_active")
    list_filter = ("is_active", "is_mandatory", "service")
    ordering = ("service", "position")


@admin.register(RequiredDocumentType)
class RequiredDocumentTypeAdmin(admin.ModelAdmin):
    list_display = ("name", "service", "service_step", "is_mandatory")
    list_filter = ("is_mandatory", "service")
