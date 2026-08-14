"""Views for the assistant app.

Citizens own their conversations, memories, runs and citations (query sets
scoped to the authenticated user). Asking a question persists a grounded,
cited answer onto the conversation and returns it either as a normal JSON
response or as a Server-Sent Events stream when ``stream=true``.
"""

from django.http import StreamingHttpResponse
from rest_framework import mixins, permissions, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response

from .models import AgentMemory, AgentRun, AnswerCitation, Conversation
from .serializers import (
    AgentMemorySerializer,
    AgentMemoryWriteSerializer,
    AgentRunSerializer,
    AnswerCitationSerializer,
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

    def initial(self, request, *args, **kwargs):
        # Chat turns are rate-limited per user via the "chat" throttle scope.
        self.throttle_scope = "chat" if self.action == "ask" else None
        super().initial(request, *args, **kwargs)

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
        data = ConversationMessageSerializer(message).data
        if serializer.validated_data.get("stream"):
            return StreamingHttpResponse(
                _sse_stream(message, data),
                content_type="text/event-stream",
            )
        return Response(data)


class MemoryViewSet(
    mixins.ListModelMixin,
    mixins.CreateModelMixin,
    mixins.DestroyModelMixin,
    viewsets.GenericViewSet,
):
    """Citizen memories: list own active memories, add one, or delete one."""

    permission_classes = [permissions.IsAuthenticated]
    http_method_names = ["get", "post", "delete", "head", "options"]

    def get_queryset(self):
        queryset = AgentMemory.objects.filter(user=self.request.user, is_active=True)
        memory_type = self.request.query_params.get("memory_type")
        if memory_type:
            queryset = queryset.filter(memory_type=memory_type)
        return queryset

    def get_serializer_class(self):
        if self.action == "create":
            return AgentMemoryWriteSerializer
        return AgentMemorySerializer

    def perform_create(self, serializer):
        serializer.save()

    def destroy(self, request, *args, **kwargs):
        instance = self.get_object()
        instance.is_active = False
        instance.save(update_fields=["is_active", "updated_at"])
        return Response(status=204)


class RunViewSet(
    mixins.ListModelMixin,
    mixins.RetrieveModelMixin,
    viewsets.GenericViewSet,
):
    """Agent run telemetry for the authenticated citizen (read-only)."""

    permission_classes = [permissions.IsAuthenticated]
    http_method_names = ["get", "head", "options"]
    serializer_class = AgentRunSerializer

    def get_queryset(self):
        return AgentRun.objects.filter(user=self.request.user).prefetch_related("citations")


class CitationViewSet(
    mixins.ListModelMixin,
    mixins.RetrieveModelMixin,
    viewsets.GenericViewSet,
):
    """First-class citation records behind the citizen's answers."""

    permission_classes = [permissions.IsAuthenticated]
    http_method_names = ["get", "head", "options"]
    serializer_class = AnswerCitationSerializer

    def get_queryset(self):
        queryset = AnswerCitation.objects.filter(run__user=self.request.user)
        run_id = self.request.query_params.get("run")
        conversation_id = self.request.query_params.get("conversation")
        if run_id:
            queryset = queryset.filter(run_id=run_id)
        if conversation_id:
            queryset = queryset.filter(run__conversation_id=conversation_id)
        return queryset.select_related("run")


def _sse_stream(message, data: dict):
    """Yield Server-Sent Events streaming the answer content in chunks."""
    content = data["content"]
    words = content.split(" ")
    buffer = ""
    for word in words:
        buffer += (word + " ") if buffer else word
        if len(buffer) >= 24:
            yield f"data: {buffer.rstrip()}\n\n"
            buffer = ""
    if buffer:
        yield f"data: {buffer.rstrip()}\n\n"
    yield "data: [DONE]\n\n"
