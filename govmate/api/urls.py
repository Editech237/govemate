"""Versioned API router for the v1 namespace."""

from django.urls import include, path

urlpatterns = [
    path("", include("govmate.accounts.urls")),
]
