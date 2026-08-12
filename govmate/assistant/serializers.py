"""Serializers for the assistant app."""

from django.conf import settings
from rest_framework import serializers

from .models import Conversation, ConversationMessage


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
