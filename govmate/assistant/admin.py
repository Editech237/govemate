from django.contrib import admin

from .models import AgentMemory, AgentRun, AnswerCitation, Conversation, ConversationMessage


class ConversationMessageInline(admin.TabularInline):
    model = ConversationMessage
    extra = 0
    ordering = ("created_at",)


@admin.register(Conversation)
class ConversationAdmin(admin.ModelAdmin):
    list_display = ("id", "user", "journey", "title", "language", "updated_at")
    list_filter = ("language",)
    search_fields = ("title", "user__email")
    inlines = [ConversationMessageInline]


@admin.register(ConversationMessage)
class ConversationMessageAdmin(admin.ModelAdmin):
    list_display = ("id", "conversation", "role", "created_at")
    list_filter = ("role",)


class AnswerCitationInline(admin.TabularInline):
    model = AnswerCitation
    extra = 0
    ordering = ("position",)


@admin.register(AgentRun)
class AgentRunAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "user",
        "conversation",
        "status",
        "model_id",
        "total_tokens",
        "duration_ms",
        "created_at",
    )
    list_filter = ("status", "model_id")
    search_fields = ("user__email", "error_message")
    readonly_fields = ("tool_calls",)
    inlines = [AnswerCitationInline]


@admin.register(AgentMemory)
class AgentMemoryAdmin(admin.ModelAdmin):
    list_display = ("id", "user", "memory_type", "key", "value", "is_active", "expires_at")
    list_filter = ("memory_type", "source", "is_active")
    search_fields = ("user__email", "key", "value")


@admin.register(AnswerCitation)
class AnswerCitationAdmin(admin.ModelAdmin):
    list_display = ("id", "run", "position", "title", "agency", "is_demo_data", "created_at")
    list_filter = ("is_demo_data",)
    search_fields = ("title", "official_source_url")
