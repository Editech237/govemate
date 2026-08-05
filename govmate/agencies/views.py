"""Views for the agencies app."""

from rest_framework import mixins, permissions, viewsets

from govmate.core.permissions import IsContentAdmin

from .models import GovernmentAgency
from .serializers import AgencySerializer


class AgencyViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, viewsets.GenericViewSet):
    """Public, read-only listing of active agencies."""

    serializer_class = AgencySerializer
    permission_classes = [permissions.AllowAny]
    queryset = GovernmentAgency.objects.filter(is_active=True)


class AdminAgencyViewSet(viewsets.ModelViewSet):
    """Full CRUD for content administrators."""

    serializer_class = AgencySerializer
    permission_classes = [IsContentAdmin]
    queryset = GovernmentAgency.objects.all()
