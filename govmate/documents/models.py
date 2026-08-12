"""Citizen document uploads tied to a journey's steps and required documents.

A JourneyDocument is a citizen-supplied file (stored in the Phase 4 storage
layer, never in CockroachDB) that supports a step of their journey. Citizens
can upload and submit; content administrators review and approve/reject.
"""

from __future__ import annotations

from django.conf import settings
from django.db import models
from django.utils.translation import gettext_lazy as _

from govmate.core.models import TimeStampedModel


class JourneyDocument(TimeStampedModel):
    class Status(models.TextChoices):
        UPLOADED = "uploaded", _("Uploaded")
        UNDER_REVIEW = "under_review", _("Under review")
        APPROVED = "approved", _("Approved")
        REJECTED = "rejected", _("Rejected")

    journey = models.ForeignKey(
        "journeys.CitizenJourney",
        verbose_name=_("journey"),
        related_name="documents",
        on_delete=models.PROTECT,
    )
    step = models.ForeignKey(
        "services.ServiceStep",
        verbose_name=_("service step"),
        related_name="documents",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
    )
    required_document = models.ForeignKey(
        "services.RequiredDocumentType",
        verbose_name=_("required document"),
        related_name="documents",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
    )
    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        verbose_name=_("owner"),
        related_name="documents",
        on_delete=models.PROTECT,
    )
    original_filename = models.CharField(_("original filename"), max_length=300)
    storage_key = models.CharField(_("storage key"), max_length=500)
    file_size_bytes = models.PositiveBigIntegerField(_("file size (bytes)"), default=0)
    content_type = models.CharField(_("content type"), max_length=200, blank=True)
    checksum = models.CharField(_("checksum"), max_length=64, blank=True)
    status = models.CharField(
        _("status"), max_length=16, choices=Status.choices, default=Status.UPLOADED
    )
    submitted_at = models.DateTimeField(_("submitted at"), null=True, blank=True)
    review_notes = models.TextField(_("review notes"), blank=True)
    reviewed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        verbose_name=_("reviewed by"),
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="reviewed_documents",
    )
    reviewed_at = models.DateTimeField(_("reviewed at"), null=True, blank=True)
    is_demo_data = models.BooleanField(
        _("demo data"),
        default=False,
        help_text=_("Clearly-labelled test content, not a real submission."),
    )

    class Meta:
        verbose_name = _("journey document")
        verbose_name_plural = _("journey documents")
        ordering = ("-created_at",)
        indexes = [
            models.Index(fields=["journey", "status"]),
            models.Index(fields=["owner", "status"]),
        ]

    def __str__(self) -> str:
        return f"{self.original_filename} :: {self.status}"
