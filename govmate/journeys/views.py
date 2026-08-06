"""Views for the journeys app.

Ownership is enforced by filtering the queryset to the authenticated user, so
any attempt to access another citizen's journey resolves to a 404.
"""

from rest_framework import mixins, permissions, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response

from govmate.core.exceptions import GovMateError
from govmate.services.models import ServiceStep

from .models import CitizenJourney
from .serializers import (
    JourneyCreateSerializer,
    JourneyDetailSerializer,
    JourneySerializer,
    StepUpdateSerializer,
)
from .services import cancel_journey, create_journey, update_step_status


class JourneyViewSet(
    mixins.ListModelMixin,
    mixins.RetrieveModelMixin,
    viewsets.GenericViewSet,
):
    permission_classes = [permissions.IsAuthenticated]
    http_method_names = ["get", "post", "patch", "head", "options"]

    def get_queryset(self):
        return (
            CitizenJourney.objects.filter(user=self.request.user)
            .select_related("service", "current_step", "service__agency", "service__category")
            .prefetch_related("steps__service_step")
        )

    def get_serializer_class(self):
        if self.action == "retrieve":
            return JourneyDetailSerializer
        return JourneySerializer

    def create(self, request, *args, **kwargs):
        serializer = JourneyCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        journey = create_journey(request.user, serializer.validated_data["service"])
        return Response(JourneyDetailSerializer(journey).data, status=201)

    @action(detail=True, methods=["patch"], url_path=r"steps/(?P<step_id>[^/.]+)")
    def steps(self, request, pk=None, step_id=None):
        journey = self.get_object()
        serializer = StepUpdateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        step = ServiceStep.objects.filter(pk=step_id, service=journey.service).first()
        if step is None:
            raise GovMateError(
                "STEP_NOT_FOUND",
                "The requested step does not belong to this journey.",
                status_code=404,
            )

        journey = update_step_status(
            journey,
            step,
            serializer.validated_data["status"],
            serializer.validated_data.get("citizen_notes", ""),
        )
        return Response(JourneyDetailSerializer(journey).data)

    @action(detail=True, methods=["post"])
    def cancel(self, request, pk=None):
        journey = self.get_object()
        journey = cancel_journey(journey)
        return Response(JourneyDetailSerializer(journey).data)
