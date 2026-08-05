"""Views for the accounts app."""

from rest_framework import generics, permissions
from rest_framework.parsers import FormParser, JSONParser

from .serializers import MeUpdateSerializer, RegisterSerializer, UserSerializer


class RegisterView(generics.CreateAPIView):
    serializer_class = RegisterSerializer
    permission_classes = [permissions.AllowAny]
    parser_classes = [JSONParser, FormParser]


class MeView(generics.RetrieveUpdateAPIView):
    serializer_class = MeUpdateSerializer
    permission_classes = [permissions.IsAuthenticated]

    def get_object(self):
        return self.request.user

    def get_serializer_class(self):
        if self.request.method == "GET":
            return UserSerializer
        return MeUpdateSerializer
