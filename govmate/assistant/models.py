"""Conversation models for the grounded caseworker assistant."""

from django.conf import settings
from django.db import models
from django.utils.translation import gettext_lazy as _

from govmate.core.models import TimeStampedModel


class Conversation(TimeStampedModel):
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        verbose_name=_("user"),
        related_name="conversations",
        on_delete=models.CASCADE,
    )
    journey = models.ForeignKey(
        "journeys.CitizenJourney",
        verbose_name=_("journey"),
        related_name="conversations",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        help_text=_("Optional journey the conversation is anchored to."),
    )
    title = models.CharField(_("title"), max_length=200, blank=True)
    language = models.CharField(
        _("language"), max_length=2, default=settings.GOVMATE_DEFAULT_LANGUAGE
    )

    class Meta:
        verbose_name = _("conversation")
        verbose_name_plural = _("conversations")
        ordering = ("-updated_at",)

    def __str__(self) -> str:
        return self.title or f"Conversation {self.pk}"


class ConversationMessage(TimeStampedModel):
    class Role(models.TextChoices):
        USER = "user", _("User")
        ASSISTANT = "assistant", _("Assistant")

    conversation = models.ForeignKey(
        Conversation,
        verbose_name=_("conversation"),
        related_name="messages",
        on_delete=models.CASCADE,
    )
    role = models.CharField(_("role"), max_length=16, choices=Role.choices)
    content = models.TextField(_("content"))
    citations = models.JSONField(_("citations"), default=list, blank=True)
    metadata = models.JSONField(_("metadata"), default=dict, blank=True)

    class Meta:
        verbose_name = _("conversation message")
        verbose_name_plural = _("conversation messages")
        ordering = ("created_at",)

    def __str__(self) -> str:
        return f"{self.conversation_id} :: {self.role} :: {self.content[:40]}"
