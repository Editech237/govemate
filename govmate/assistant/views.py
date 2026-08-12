"""Views for the assistant app.

Citizens own their conversations (queryset scoped to the authenticated user).
Asking a question persists a grounded, cited answer onto the conversation.
"""

from rest_framework import mixins, permissions, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response

from .models import Conversation
from .serializers import (
    AskSerializer,
    ConversationCreateSerializer,
    ConversationDetailSerializer,
    ConversationMessageSerializer,
    ConversationSerializer,
)
from .services import ask_question


class ConversationViewSet(
    mixins.ListModelMixin,
    mixins.RetrieveModelMixin,
    mixins.CreateModelMixin,
    viewsets.GenericViewSet,
):
    permission_classes = [permissions.IsAuthenticated]
    http_method_names = ["get", "post", "head", "options"]

    def get_queryset(self):
        return Conversation.objects.filter(user=self.request.user).prefetch_related("messages")

    def get_serializer_class(self):
        if self.action == "retrieve":
            return ConversationDetailSerializer
        if self.action == "create":
            return ConversationCreateSerializer
        return ConversationSerializer

    def perform_create(self, serializer):
        serializer.save(
            user=self.request.user,
            language=serializer.validated_data.get("language", "en"),
        )

    @action(detail=True, methods=["post"])
    def ask(self, request, pk=None):
        conversation = self.get_object()
        serializer = AskSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        if serializer.validated_data.get("language"):
            conversation.language = serializer.validated_data["language"]
            conversation.save(update_fields=["language", "updated_at"])

        message = ask_question(
            request.user,
            conversation,
            serializer.validated_data["question"],
            journey_id=serializer.validated_data.get("journey"),
        )
        return Response(ConversationMessageSerializer(message).data)
