"""Views for the knowledge app.

Admin endpoints (under ``/admin/knowledge/``) let content administrators
register sources, upload files, trigger ingestion, and approve/reject sources.
The public search endpoint is the retrieval gateway for citizens.
"""

import uuid
from pathlib import Path

from rest_framework import permissions, status, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response
from rest_framework.views import APIView

from govmate.core.permissions import IsContentAdmin

from .ingestion import ingest_source, review_source
from .models import KnowledgeSource
from .retrieval import search_knowledge
from .serializers import (
    KnowledgeChunkSerializer,
    KnowledgeSourceSerializer,
    ReviewSerializer,
    SearchRequestSerializer,
    SourceUploadSerializer,
)
from .storage import get_storage_backend


class AdminKnowledgeSourceViewSet(viewsets.ModelViewSet):
    """Content-administrator CRUD plus ingest/review actions for sources."""

    serializer_class = KnowledgeSourceSerializer
    permission_classes = [IsContentAdmin]
    queryset = KnowledgeSource.objects.select_related("agency", "service")

    def perform_create(self, serializer):
        serializer.save(
            uploaded_by=self.request.user,
            verification_status=KnowledgeSource.VerificationStatus.PENDING,
        )

    @action(detail=True, methods=["post"])
    def upload(self, request, pk=None):
        """Save an uploaded file to storage and attach it to the source."""
        source = self.get_object()
        serializer = SourceUploadSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        uploaded = serializer.validated_data["file"]

        ext = Path(uploaded.name).suffix.lower() or ".bin"
        key = f"knowledge/source-{source.id}/{uuid.uuid4()}{ext}"
        get_storage_backend().save_file(key, uploaded.read())

        source.s3_object_key = key
        if ext == ".pdf":
            source.source_type = KnowledgeSource.SourceType.PDF_DOCUMENT
        source.save(update_fields=["s3_object_key", "source_type", "updated_at"])
        return Response(KnowledgeSourceSerializer(source).data, status=status.HTTP_200_OK)

    @action(detail=True, methods=["post"])
    def ingest(self, request, pk=None):
        """Extract text, chunk and embed; source moves to under_review."""
        source = ingest_source(self.get_object().id)
        return Response(KnowledgeSourceSerializer(source).data, status=status.HTTP_200_OK)

    @action(detail=True, methods=["post"])
    def review(self, request, pk=None):
        """Approve or reject a source; approval activates its chunks."""
        serializer = ReviewSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        source = review_source(
            self.get_object().id,
            approved=serializer.validated_data["approved"],
            notes=serializer.validated_data["notes"],
            verified_by=request.user,
        )
        return Response(KnowledgeSourceSerializer(source).data)

    @action(detail=True, methods=["get"])
    def chunks(self, request, pk=None):
        source = self.get_object()
        chunks = source.chunks.order_by("chunk_position")
        return Response(KnowledgeChunkSerializer(chunks, many=True).data)


class KnowledgeSearchView(APIView):
    """Citizen-facing semantic search over approved knowledge chunks."""

    permission_classes = [permissions.AllowAny]
    authentication_classes: list = []

    def post(self, request):
        serializer = SearchRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        params = serializer.validated_data
        results = search_knowledge(
            params["query"],
            language=params.get("language"),
            country=params.get("country"),
            category=params.get("category") or None,
            service=params.get("service") or None,
            limit=params.get("limit", 5),
        )
        return Response({"results": results})
