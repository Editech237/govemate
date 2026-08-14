"""Versioned API router for the v1 namespace."""

from django.urls import include, path
from rest_framework.routers import DefaultRouter

from govmate.agencies.views import AdminAgencyViewSet, AgencyViewSet
from govmate.assistant.views import (
    CitationViewSet,
    ConversationViewSet,
    MemoryViewSet,
    RunViewSet,
)
from govmate.documents.views import AdminDocumentViewSet, DocumentViewSet
from govmate.journeys.views import JourneyViewSet
from govmate.knowledge.views import AdminKnowledgeSourceViewSet
from govmate.services.views import (
    AdminCategoryViewSet,
    AdminRequiredDocumentViewSet,
    AdminServiceViewSet,
    AdminStepViewSet,
    ServiceViewSet,
)

public_router = DefaultRouter()
public_router.register("services", ServiceViewSet, basename="service")
public_router.register("agencies", AgencyViewSet, basename="agency")
public_router.register("journeys", JourneyViewSet, basename="journey")
public_router.register("documents", DocumentViewSet, basename="document")
public_router.register("conversations", ConversationViewSet, basename="conversation")
public_router.register("memories", MemoryViewSet, basename="memory")
public_router.register("runs", RunViewSet, basename="run")
public_router.register("citations", CitationViewSet, basename="citation")

admin_router = DefaultRouter()
admin_router.register("agencies", AdminAgencyViewSet, basename="admin-agency")
admin_router.register("services", AdminServiceViewSet, basename="admin-service")
admin_router.register("categories", AdminCategoryViewSet, basename="admin-category")
admin_router.register("steps", AdminStepViewSet, basename="admin-step")
admin_router.register(
    "required-documents", AdminRequiredDocumentViewSet, basename="admin-required-document"
)
admin_router.register("knowledge", AdminKnowledgeSourceViewSet, basename="admin-knowledge")
admin_router.register("documents", AdminDocumentViewSet, basename="admin-document")

urlpatterns = [
    path("", include("govmate.accounts.urls")),
    path("", include("govmate.knowledge.urls")),
    path("", include(public_router.urls)),
    path("admin/", include(admin_router.urls)),
]
