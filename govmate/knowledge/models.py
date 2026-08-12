"""Knowledge source and chunk models.

KnowledgeSource is an administrator-registered, reviewable source of trusted
government information. KnowledgeChunk holds the embedded, retrievable content
of an approved source. Only approved, active chunks are ever returned to
citizens.
"""

from django.conf import settings
from django.db import models
from django.utils.translation import gettext_lazy as _

from govmate.core.models import TimeStampedModel

from .fields import VectorField, VectorIndex


class KnowledgeSource(TimeStampedModel):
    class SourceType(models.TextChoices):
        PDF_DOCUMENT = "pdf_document", _("PDF document")
        WEB_PAGE = "web_page", _("Official web page")
        PLAIN_TEXT = "plain_text", _("Plain text")

    class VerificationStatus(models.TextChoices):
        PENDING = "pending", _("Pending")
        UNDER_REVIEW = "under_review", _("Under review")
        APPROVED = "approved", _("Approved")
        REJECTED = "rejected", _("Rejected")
        INACTIVE = "inactive", _("Inactive")

    agency = models.ForeignKey(
        "agencies.GovernmentAgency",
        verbose_name=_("agency"),
        related_name="knowledge_sources",
        on_delete=models.PROTECT,
    )
    service = models.ForeignKey(
        "services.GovernmentService",
        verbose_name=_("service"),
        related_name="knowledge_sources",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
    )
    title = models.CharField(_("title"), max_length=300)
    source_type = models.CharField(
        _("source type"), max_length=16, choices=SourceType.choices, default=SourceType.PLAIN_TEXT
    )
    official_source_url = models.URLField(_("official source URL"), blank=True)
    content_text = models.TextField(
        _("content text"),
        blank=True,
        help_text=_("Paste text directly instead of uploading a file or URL."),
    )
    s3_object_key = models.CharField(_("S3 object key"), max_length=500, blank=True)
    language = models.CharField(
        _("language"), max_length=2, default=settings.GOVMATE_DEFAULT_LANGUAGE
    )
    country = models.CharField(_("country"), max_length=2, default=settings.GOVMATE_COUNTRY)
    publication_date = models.DateField(_("publication date"), null=True, blank=True)
    effective_date = models.DateField(_("effective date"), null=True, blank=True)
    expiration_date = models.DateField(_("expiration date"), null=True, blank=True)
    verification_status = models.CharField(
        _("verification status"),
        max_length=16,
        choices=VerificationStatus.choices,
        default=VerificationStatus.PENDING,
    )
    version = models.PositiveIntegerField(_("version"), default=1)
    checksum = models.CharField(_("checksum"), max_length=64, blank=True)
    is_active = models.BooleanField(
        _("active"),
        default=True,
        help_text=_("Set false to retire an outdated source."),
    )
    is_demo_data = models.BooleanField(
        _("demo data"),
        default=False,
        help_text=_("Clearly-labelled test content, not official government information."),
    )
    uploaded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        verbose_name=_("uploaded by"),
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="uploaded_sources",
    )
    verified_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        verbose_name=_("verified by"),
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="verified_sources",
    )
    last_verified_at = models.DateTimeField(_("last verified at"), null=True, blank=True)
    ingestion_errors = models.TextField(_("ingestion errors"), blank=True)

    class Meta:
        verbose_name = _("knowledge source")
        verbose_name_plural = _("knowledge sources")
        ordering = ("-updated_at",)

    def __str__(self) -> str:
        return self.title


class KnowledgeChunk(TimeStampedModel):
    knowledge_source = models.ForeignKey(
        KnowledgeSource,
        verbose_name=_("knowledge source"),
        related_name="chunks",
        on_delete=models.CASCADE,
    )
    content = models.TextField(_("content"))
    section_title = models.CharField(_("section title"), max_length=300, blank=True)
    page_number = models.PositiveIntegerField(_("page number"), null=True, blank=True)
    chunk_position = models.PositiveIntegerField(_("chunk position"))
    metadata = models.JSONField(_("metadata"), default=dict, blank=True)
    embedding = VectorField(dim=settings.GOVMATE_EMBEDDING_DIM, null=True, blank=True)
    language = models.CharField(
        _("language"), max_length=2, default=settings.GOVMATE_DEFAULT_LANGUAGE
    )
    is_active = models.BooleanField(_("active"), default=True)

    class Meta:
        verbose_name = _("knowledge chunk")
        verbose_name_plural = _("knowledge chunks")
        ordering = ("knowledge_source", "chunk_position")
        indexes = [
            VectorIndex(fields=["embedding"], name="knowledge_chunk_embedding_idx"),
        ]

    def __str__(self) -> str:
        return f"{self.knowledge_source_id} :: chunk {self.chunk_position}"
