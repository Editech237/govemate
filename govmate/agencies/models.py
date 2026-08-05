"""GovernmentAgency - the organisation responsible for one or more services."""

from django.db import models
from django.utils.text import slugify
from django.utils.translation import gettext_lazy as _

from govmate.core.models import TimeStampedModel


class GovernmentAgency(TimeStampedModel):
    name = models.CharField(_("name"), max_length=200, unique=True)
    slug = models.SlugField(_("slug"), max_length=220, unique=True, blank=True)
    country = models.CharField(_("country"), max_length=2, default="CM")
    description = models.TextField(_("description"), blank=True)
    official_website = models.URLField(_("official website"), blank=True)
    is_active = models.BooleanField(_("active"), default=True)
    is_demo_data = models.BooleanField(
        _("demo data"),
        default=False,
        help_text=_("Mark records created for the demo rather than from an approved source."),
    )

    class Meta:
        verbose_name = _("government agency")
        verbose_name_plural = _("government agencies")
        ordering = ("name",)

    def save(self, *args, **kwargs) -> None:
        if not self.slug:
            self.slug = slugify(self.name)
        super().save(*args, **kwargs)

    def __str__(self) -> str:
        return self.name
