"""Custom user model with citizen/content-administrator roles.

Kept deliberately small: authentication and profile concerns only. Government
and journey data live in dedicated apps added in later phases.
"""

from typing import ClassVar

from django.contrib.auth.models import AbstractUser
from django.db import models
from django.utils.translation import gettext_lazy as _

GOVMATE_ROLE_CHOICES = (
    ("citizen", "Citizen"),
    ("admin", "Government Content Administrator"),
)


class User(AbstractUser):
    """A GovMate user.

    Roles are modelled on the model so permissions are cheap to reason about
    and to inspect in the CockroachDB memory demonstrations. First name and
    last name come from Django's built-in ``AbstractUser`` fields.
    """

    class Roles(models.TextChoices):
        CITIZEN = "citizen", _("Citizen")
        ADMIN = "admin", _("Government Content Administrator")

    email = models.EmailField(_("email address"), unique=True)
    phone_number = models.CharField(_("phone number"), max_length=32, blank=True)
    country = models.CharField(_("country"), max_length=2, default="CM")
    region = models.CharField(_("region"), max_length=64, blank=True)
    preferred_language = models.CharField(_("preferred language"), max_length=2, default="en")
    role = models.CharField(_("role"), max_length=16, choices=Roles.choices, default=Roles.CITIZEN)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    USERNAME_FIELD = "email"
    REQUIRED_FIELDS: ClassVar[list[str]] = []

    def save(self, *args, **kwargs) -> None:
        # The inherited username field is unique; mirror the email so the
        # constraint is never violated while email remains the identifier.
        if not self.username:
            self.username = self.email
        super().save(*args, **kwargs)

    def __str__(self) -> str:
        return self.get_username()

    @property
    def is_content_admin(self) -> bool:
        return self.role == self.Roles.ADMIN
