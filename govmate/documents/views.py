"""Views for the documents app.

Citizens manage their own journey documents (query set scoped to the owner).
Content administrators review submissions under the ``/admin/`` namespace.
File bytes are streamed only to the owner (or an administrator) via the
``file`` action; S3 deployments instead expose a presigned ``download_url``.
"""

from django.http import HttpResponse
from rest_framework import permissions, status, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response

from govmate.core.exceptions import GovMateError
from govmate.core.permissions import IsContentAdmin
from govmate.journeys.models import CitizenJourney

from .models import JourneyDocument
from .serializers import (
    AdminReviewSerializer,
    DocumentUploadSerializer,
    JourneyDocumentSerializer,
)
from .services import (
    read_file_bytes,
    review_document,
    submit_document,
    upload_journey_document,
)


class DocumentViewSet(viewsets.ModelViewSet):
    """Citizen-facing document uploads (own documents only)."""

    serializer_class = JourneyDocumentSerializer
    permission_classes = [permissions.IsAuthenticated]
    http_method_names = ["get", "post", "patch", "head", "options"]
    pagination_class = None

    def get_queryset(self):
        queryset = JourneyDocument.objects.filter(owner=self.request.user).select_related(
            "journey__service", "step"
        )
        journey = self.request.query_params.get("journey")
        doc_status = self.request.query_params.get("status")
        if journey:
            queryset = queryset.filter(journey_id=journey)
        if doc_status:
            queryset = queryset.filter(status=doc_status)
        return queryset

    def initial(self, request, *args, **kwargs):
        self.throttle_scope = "uploads" if self.action == "create" else None
        super().initial(request, *args, **kwargs)

    def create(self, request, *args, **kwargs):
        serializer = DocumentUploadSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        journey = CitizenJourney.objects.filter(pk=serializer.validated_data["journey"]).first()
        if journey is None:
            raise GovMateError("NOT_YOUR_JOURNEY", "Journey not found.", status_code=404)

        document = upload_journey_document(
            request.user,
            journey,
            serializer.validated_data["file"],
            step_id=serializer.validated_data.get("step"),
            required_document_id=serializer.validated_data.get("required_document"),
        )
        return Response(JourneyDocumentSerializer(document).data, status=status.HTTP_201_CREATED)

    @action(detail=True, methods=["post"])
    def submit(self, request, pk=None):
        document = submit_document(request.user, self.get_object().id)
        return Response(JourneyDocumentSerializer(document).data)

    @action(detail=True, methods=["get"], url_path="file", url_name="file")
    def document_file(self, request, pk=None):
        """Stream the stored file bytes to its owner (or a reviewer)."""
        document = self.get_object()
        data = read_file_bytes(document)
        response = HttpResponse(
            data,
            content_type=document.content_type or "application/octet-stream",
        )
        response["Content-Disposition"] = f'attachment; filename="{document.original_filename}"'
        response["Content-Length"] = str(len(data))
        return response


class AdminDocumentViewSet(viewsets.ReadOnlyModelViewSet):
    """Content-administrator review queue for submitted documents."""

    serializer_class = JourneyDocumentSerializer
    permission_classes = [IsContentAdmin]
    http_method_names = ["get", "post", "head", "options"]

    def get_queryset(self):
        queryset = JourneyDocument.objects.select_related("journey__service", "step", "owner")
        doc_status = self.request.query_params.get("status")
        if doc_status:
            queryset = queryset.filter(status=doc_status)
        return queryset

    def retrieve(self, request, *args, **kwargs):
        document = self.get_object()
        return Response(JourneyDocumentSerializer(document).data)

    @action(detail=True, methods=["post"])
    def review(self, request, pk=None):
        serializer = AdminReviewSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        document = review_document(
            request.user,
            self.get_object().id,
            approved=serializer.validated_data["approved"],
            notes=serializer.validated_data["notes"],
        )
        return Response(JourneyDocumentSerializer(document).data)
