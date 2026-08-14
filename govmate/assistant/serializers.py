"""Serializers for the assistant app."""

from django.conf import settings
from rest_framework import serializers

from .models import AgentMemory, AgentRun, AnswerCitation, Conversation, ConversationMessage


class ConversationMessageSerializer(serializers.ModelSerializer):
    class Meta:
        model = ConversationMessage
        fields = ["id", "role", "content", "citations", "metadata", "created_at"]
        read_only_fields = fields


class ConversationSerializer(serializers.ModelSerializer):
    last_message = serializers.SerializerMethodField()

    class Meta:
        model = Conversation
        fields = ["id", "journey", "title", "language", "last_message", "created_at", "updated_at"]
        read_only_fields = ["id", "title", "created_at", "updated_at"]

    def get_last_message(self, obj) -> dict | None:
        message = obj.messages.last()
        if message is None:
            return None
        return ConversationMessageSerializer(message).data


class ConversationDetailSerializer(ConversationSerializer):
    messages = ConversationMessageSerializer(many=True, read_only=True)

    class Meta(ConversationSerializer.Meta):
        fields = ConversationSerializer.Meta.fields + ["messages"]


class ConversationCreateSerializer(serializers.ModelSerializer):
    language = serializers.ChoiceField(choices=settings.GOVMATE_SUPPORTED_LANGUAGES, required=False)

    class Meta:
        model = Conversation
        fields = ["id", "journey", "language", "title"]
        read_only_fields = ["id"]


class AskSerializer(serializers.Serializer):
    question = serializers.CharField(trim_whitespace=True, max_length=2000)
    journey = serializers.IntegerField(required=False, allow_null=True)
    language = serializers.ChoiceField(choices=["en", "fr"], required=False, default="en")
    stream = serializers.BooleanField(required=False, default=False)


class AgentMemorySerializer(serializers.ModelSerializer):
    class Meta:
        model = AgentMemory
        fields = [
            "id",
            "memory_type",
            "key",
            "value",
            "source",
            "expires_at",
            "is_active",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["id", "source", "created_at", "updated_at"]


class AgentMemoryWriteSerializer(serializers.ModelSerializer):
    expires_in_days = serializers.IntegerField(
        required=False, allow_null=True, min_value=1, write_only=True
    )

    class Meta:
        model = AgentMemory
        fields = ["memory_type", "key", "value", "expires_in_days"]

    def create(self, validated_data):
        from datetime import timedelta

        from django.utils import timezone

        expires_in_days = validated_data.pop("expires_in_days", None)
        expires_at = None
        if expires_in_days:
            expires_at = timezone.now() + timedelta(days=expires_in_days)
        return AgentMemory.objects.update_or_create(
            user=self.context["request"].user,
            key=validated_data["key"],
            defaults={
                "value": validated_data["value"],
                "memory_type": validated_data.get("memory_type", AgentMemory.MemoryType.OTHER),
                "source": AgentMemory.Source.EXPLICIT,
                "expires_at": expires_at,
                "is_active": True,
            },
        )[0]


class AnswerCitationNestedSerializer(serializers.ModelSerializer):
    class Meta:
        model = AnswerCitation
        fields = [
            "id",
            "position",
            "title",
            "official_source_url",
            "agency",
            "is_demo_data",
            "relevance",
        ]
        read_only_fields = fields


class AgentRunSerializer(serializers.ModelSerializer):
    citations = AnswerCitationNestedSerializer(many=True, read_only=True)

    class Meta:
        model = AgentRun
        fields = [
            "id",
            "conversation",
            "status",
            "model_id",
            "prompt_tokens",
            "completion_tokens",
            "total_tokens",
            "duration_ms",
            "error_code",
            "error_message",
            "tool_calls",
            "citations",
            "created_at",
            "updated_at",
        ]
        read_only_fields = fields


class AnswerCitationSerializer(serializers.ModelSerializer):
    class Meta:
        model = AnswerCitation
        fields = [
            "id",
            "run",
            "position",
            "title",
            "official_source_url",
            "agency",
            "is_demo_data",
            "relevance",
            "chunk_id",
            "created_at",
        ]
        read_only_fields = fields
