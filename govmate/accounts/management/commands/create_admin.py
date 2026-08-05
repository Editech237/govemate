"""Create an admin user non-interactively from environment variables.

Usage:
    python manage.py create_admin

Environment:
    ADMIN_USERNAME (default: admin)
    ADMIN_EMAIL   (required)
    ADMIN_PASSWORD(required)
"""

import os

from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand

User = get_user_model()


class Command(BaseCommand):
    help = "Create or update a content administrator from environment variables."

    def handle(self, *args, **options) -> None:
        email = os.environ.get("ADMIN_EMAIL")
        password = os.environ.get("ADMIN_PASSWORD")
        username = os.environ.get("ADMIN_USERNAME", "admin")

        if not (email and password):
            raise SystemExit("ADMIN_EMAIL and ADMIN_PASSWORD are required.")

        user, created = User.objects.get_or_create(username=username, defaults={"email": email})
        user.email = email
        user.set_password(password)
        user.role = user.Roles.ADMIN
        user.is_staff = True
        user.is_superuser = True
        user.save()
        self.stdout.write(self.style.SUCCESS(f"admin '{username}' ready (created={created})"))
