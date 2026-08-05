"""Object-level and role-based permissions used across the API."""

from rest_framework.permissions import SAFE_METHODS, BasePermission


class IsContentAdmin(BasePermission):
    """Allow only authenticated users with the content-administrator role."""

    def has_permission(self, request, view) -> bool:
        user = request.user
        return bool(user and user.is_authenticated and getattr(user, "is_content_admin", False))


class IsContentAdminOrReadOnly(BasePermission):
    """Allow anonymous/citizen reads; writes require a content administrator."""

    def has_permission(self, request, view) -> bool:
        if request.method in SAFE_METHODS:
            return True
        return IsContentAdmin().has_permission(request, view)
