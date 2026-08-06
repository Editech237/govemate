from django.contrib import admin

from .models import CitizenJourney, JourneyEvent, JourneyStepProgress


class JourneyStepInline(admin.TabularInline):
    model = JourneyStepProgress
    extra = 0
    ordering = ("service_step__position",)


@admin.register(CitizenJourney)
class CitizenJourneyAdmin(admin.ModelAdmin):
    list_display = ("id", "user", "service", "status", "progress_percentage", "updated_at")
    list_filter = ("status",)
    search_fields = ("user__email", "service__name")
    readonly_fields = ("created_at", "updated_at")
    inlines = [JourneyStepInline]


@admin.register(JourneyStepProgress)
class JourneyStepProgressAdmin(admin.ModelAdmin):
    list_display = ("journey", "service_step", "status", "completed_at")
    list_filter = ("status",)


@admin.register(JourneyEvent)
class JourneyEventAdmin(admin.ModelAdmin):
    list_display = ("journey", "event_type", "created_at")
    list_filter = ("event_type",)
    readonly_fields = ("created_at",)
