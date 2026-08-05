"""Views for the services app.

Public endpoints expose only active services and categories. Write operations
are isolated under the ``/admin/`` namespace for content administrators.
"""

from django.db.models import Prefetch
from rest_framework import permissions, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response

from govmate.core.permissions import IsContentAdmin

from .models import Category, GovernmentService, RequiredDocumentType, ServiceStep
from .serializers import (
    AdminServiceSerializer,
    CategorySerializer,
    RequiredDocumentTypeSerializer,
    ServiceDetailSerializer,
    ServiceListSerializer,
    ServiceStepSerializer,
)


class ServiceViewSet(viewsets.ReadOnlyModelViewSet):
    """Citizen-facing service catalogue (active services only)."""

    lookup_field = "slug"
    permission_classes = [permissions.AllowAny]

    def get_queryset(self):
        queryset = GovernmentService.objects.filter(is_active=True)
        category = self.request.query_params.get("category")
        country = self.request.query_params.get("country")
        if category:
            queryset = queryset.filter(category__slug=category)
        if country:
            queryset = queryset.filter(country=country)
        return queryset.select_related("agency", "category")

    def get_serializer_class(self):
        if self.action == "retrieve":
            return ServiceDetailSerializer
        return ServiceListSerializer

    def retrieve(self, request, *args, **kwargs):
        instance = self.get_object()
        steps = Prefetch(
            "steps",
            queryset=ServiceStep.objects.filter(is_active=True).order_by("position", "id"),
        )
        instance = (
            GovernmentService.objects.select_related("agency", "category")
            .prefetch_related(steps, "required_documents")
            .get(pk=instance.pk)
        )
        serializer = ServiceDetailSerializer(instance)
        return Response(serializer.data)

    @action(detail=False, methods=["get"])
    def categories(self, request):
        cats = Category.objects.filter(is_active=True).order_by("position", "name")
        return Response(CategorySerializer(cats, many=True).data)


class AdminServiceViewSet(viewsets.ModelViewSet):
    serializer_class = AdminServiceSerializer
    permission_classes = [IsContentAdmin]
    lookup_field = "slug"
    queryset = GovernmentService.objects.select_related("agency", "category").prefetch_related(
        "steps", "required_documents"
    )

    def get_serializer_class(self):
        if self.action in ("create", "update", "partial_update"):
            return AdminServiceSerializer
        if self.action == "list":
            return ServiceListSerializer
        return ServiceDetailSerializer


class AdminStepViewSet(viewsets.ModelViewSet):
    serializer_class = ServiceStepSerializer
    permission_classes = [IsContentAdmin]
    queryset = ServiceStep.objects.select_related("service")


class AdminRequiredDocumentViewSet(viewsets.ModelViewSet):
    serializer_class = RequiredDocumentTypeSerializer
    permission_classes = [IsContentAdmin]
    queryset = RequiredDocumentType.objects.select_related("service", "service_step")


class AdminCategoryViewSet(viewsets.ModelViewSet):
    serializer_class = CategorySerializer
    permission_classes = [IsContentAdmin]
    queryset = Category.objects.all()
