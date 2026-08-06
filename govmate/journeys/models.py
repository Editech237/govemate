"""Citizen journey models.

A CitizenJourney is a citizen's personalised walk-through of a GovernmentService.
JourneyStepProgress tracks the citizen's checklist per active service step.
JourneyEvent is the audit trail that makes journey behaviour observable.
"""

from django.conf import settings
from django.db import models
from django.utils.translation import gettext_lazy as _

from govmate.core.models import TimeStampedModel


class CitizenJourney(TimeStampedModel):
    class Status(models.TextChoices):
        NOT_STARTED = "not_started", _("Not started")
        IN_PROGRESS = "in_progress", _("In progress")
        BLOCKED = "blocked", _("Blocked")
        COMPLETED = "completed", _("Completed")
        CANCELLED = "cancelled", _("Cancelled")

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        verbose_name=_("user"),
        related_name="journeys",
        on_delete=models.CASCADE,
    )
    service = models.ForeignKey(
        "services.GovernmentService",
        verbose_name=_("service"),
        related_name="journeys",
        on_delete=models.PROTECT,
    )
    status = models.CharField(
        _("status"), max_length=16, choices=Status.choices, default=Status.NOT_STARTED
    )
    current_step = models.ForeignKey(
        "services.ServiceStep",
        verbose_name=_("current step"),
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="+",
    )
    progress_percentage = models.PositiveSmallIntegerField(_("progress"), default=0)
    started_at = models.DateTimeField(_("started at"), null=True, blank=True)
    completed_at = models.DateTimeField(_("completed at"), null=True, blank=True)

    class Meta:
        verbose_name = _("citizen journey")
        verbose_name_plural = _("citizen journeys")
        ordering = ("-updated_at",)
        indexes = [models.Index(fields=["user", "status"])]

    def __str__(self) -> str:
        return f"{self.user_id} :: {self.service.name} :: {self.status}"


class JourneyStepProgress(TimeStampedModel):
    class Status(models.TextChoices):
        PENDING = "pending", _("Pending")
        IN_PROGRESS = "in_progress", _("In progress")
        COMPLETED = "completed", _("Completed")
        SKIPPED = "skipped", _("Skipped")
        BLOCKED = "blocked", _("Blocked")

    journey = models.ForeignKey(
        CitizenJourney,
        verbose_name=_("journey"),
        related_name="steps",
        on_delete=models.CASCADE,
    )
    service_step = models.ForeignKey(
        "services.ServiceStep",
        verbose_name=_("service step"),
        related_name="progress_records",
        on_delete=models.CASCADE,
    )
    status = models.CharField(
        _("status"), max_length=16, choices=Status.choices, default=Status.PENDING
    )
    citizen_notes = models.TextField(_("citizen notes"), blank=True)
    completed_at = models.DateTimeField(_("completed at"), null=True, blank=True)

    class Meta:
        verbose_name = _("journey step progress")
        verbose_name_plural = _("journey step progress records")
        ordering = ("service_step__position", "service_step__id")
        constraints = [
            models.UniqueConstraint(
                fields=["journey", "service_step"], name="unique_step_per_journey"
            )
        ]

    def __str__(self) -> str:
        return f"{self.journey_id} :: {self.service_step_id} :: {self.status}"


class JourneyEvent(TimeStampedModel):
    """Append-only audit record of journey behaviour."""

    journey = models.ForeignKey(
        CitizenJourney,
        verbose_name=_("journey"),
        related_name="events",
        on_delete=models.CASCADE,
    )
    event_type = models.CharField(_("event type"), max_length=64)
    detail = models.TextField(_("detail"), blank=True)

    class Meta:
        verbose_name = _("journey event")
        verbose_name_plural = _("journey events")
        ordering = ("created_at",)

    def __str__(self) -> str:
        return f"{self.journey_id} :: {self.event_type}"
