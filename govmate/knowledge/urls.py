"""URL routes for the knowledge app (public search; admin routes live under api/urls.py)."""

from django.urls import path

from .views import KnowledgeSearchView

urlpatterns = [
    path("knowledge/search/", KnowledgeSearchView.as_view(), name="knowledge-search"),
]
