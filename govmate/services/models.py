"""Government service domain models.

Category, GovernmentService, ServiceStep and RequiredDocumentType are the
normalized backbone every citizen journey and knowledge chunk is anchored to.
"""

from django.conf import settings
from django.db import models
from django.utils.text import slugify
from django.utils.translation import gettext_lazy as _

from govmate.core.models import TimeStampedModel


class Category(TimeStampedModel):
    """Service category (e.g. identity documents, civil status, business)."""

    slug = models.SlugField(_("slug"), max_length=64, unique=True)
    name = models.CharField(_("name (EN)"), max_length=100)
    name_fr = models.CharField(_("name (FR)"), max_length=100, blank=True)
    position = models.PositiveIntegerField(_("position"), default=0)
    is_active = models.BooleanField(_("active"), default=True)

    class Meta:
        verbose_name = _("service category")
        verbose_name_plural = _("service categories")
        ordering = ("position", "name")

    def save(self, *args, **kwargs) -> None:
        if not self.slug:
            self.slug = slugify(self.name)
        super().save(*args, **kwargs)

    def __str__(self) -> str:
        return self.name


class GovernmentService(TimeStampedModel):
    agency = models.ForeignKey(
        "agencies.GovernmentAgency",
        verbose_name=_("agency"),
        related_name="services",
        on_delete=models.PROTECT,
    )
    category = models.ForeignKey(
        Category,
        verbose_name=_("category"),
        related_name="services",
        on_delete=models.PROTECT,
    )
    name = models.CharField(_("name"), max_length=200)
    slug = models.SlugField(_("slug"), max_length=220, unique=True, blank=True)
    country = models.CharField(_("country"), max_length=2, default=settings.GOVMATE_COUNTRY)
    short_description = models.CharField(_("short description"), max_length=300, blank=True)
    full_description = models.TextField(_("full description"), blank=True)
    eligibility_summary = models.TextField(_("eligibility summary"), blank=True)
    estimated_processing_time_text = models.CharField(
        _("estimated processing time text"), max_length=200, blank=True
    )
    official_service_url = models.URLField(_("official service URL"), blank=True)
    is_active = models.BooleanField(_("active"), default=True)
    is_demo_data = models.BooleanField(
        _("demo data"),
        default=False,
        help_text=_("Mark records created for the demo rather than from an approved source."),
    )
    version = models.PositiveIntegerField(_("version"), default=1)
    last_verified_at = models.DateTimeField(_("last verified at"), null=True, blank=True)
    verified_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        verbose_name=_("verified by"),
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="verified_services",
    )

    class Meta:
        verbose_name = _("government service")
        verbose_name_plural = _("government services")
        ordering = ("name",)
        indexes = [models.Index(fields=["country", "is_active"])]

    def save(self, *args, **kwargs) -> None:
        if not self.slug:
            self.slug = slugify(self.name)
        super().save(*args, **kwargs)

    def __str__(self) -> str:
        return self.name

    @property
    def active_steps(self):
        return self.steps.filter(is_active=True).order_by("position", "id")


class ServiceStep(TimeStampedModel):
    service = models.ForeignKey(
        GovernmentService,
        verbose_name=_("service"),
        related_name="steps",
        on_delete=models.CASCADE,
    )
    position = models.PositiveIntegerField(_("position"))
    title = models.CharField(_("title"), max_length=200)
    instructions = models.TextField(_("instructions"), blank=True)
    completion_guidance = models.TextField(_("completion guidance"), blank=True)
    is_mandatory = models.BooleanField(_("mandatory"), default=True)
    is_active = models.BooleanField(_("active"), default=True)

    class Meta:
        verbose_name = _("service step")
        verbose_name_plural = _("service steps")
        ordering = ("position", "id")
        constraints = [
            models.UniqueConstraint(
                fields=["service", "position"], name="unique_step_position_per_service"
            )
        ]

    def __str__(self) -> str:
        return f"{self.position}. {self.title}"


class RequiredDocumentType(TimeStampedModel):
    service = models.ForeignKey(
        GovernmentService,
        verbose_name=_("service"),
        related_name="required_documents",
        on_delete=models.CASCADE,
    )
    service_step = models.ForeignKey(
        ServiceStep,
        verbose_name=_("service step"),
        related_name="required_documents",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
    )
    name = models.CharField(_("name"), max_length=200)
    description = models.TextField(_("description"), blank=True)
    is_mandatory = models.BooleanField(_("mandatory"), default=True)
    accepted_file_types = models.CharField(
        _("accepted file types"),
        max_length=200,
        blank=True,
        help_text=_("Comma-separated extensions, e.g. pdf,jpg,png."),
    )
    validation_notes = models.TextField(_("validation notes"), blank=True)

    class Meta:
        verbose_name = _("required document type")
        verbose_name_plural = _("required document types")
        ordering = ("-is_mandatory", "name")

    def __str__(self) -> str:
        return self.name
