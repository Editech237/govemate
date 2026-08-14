"""Conversation, memory, run and citation models for the agent.

``Conversation`` / ``ConversationMessage`` store the chat transcript (with
``user``, ``assistant``, ``system`` and ``tool`` sender types).
``AgentRun`` records one grounded answer attempt with token/duration telemetry.
``AgentMemory`` is the persistent, user-scoped memory the agent can save and
recall. ``AnswerCitation`` is the first-class citation record produced by each
assistant turn, so sources can be listed and audited independently.
"""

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
        SYSTEM = "system", _("System")
        TOOL = "tool", _("Tool")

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


class AgentRun(TimeStampedModel):
    """One grounded agent turn, with usage and duration telemetry."""

    class Status(models.TextChoices):
        PENDING = "pending", _("Pending")
        PROCESSING = "processing", _("Processing")
        COMPLETED = "completed", _("Completed")
        FAILED = "failed", _("Failed")

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        verbose_name=_("user"),
        related_name="agent_runs",
        on_delete=models.CASCADE,
    )
    conversation = models.ForeignKey(
        Conversation,
        verbose_name=_("conversation"),
        related_name="runs",
        on_delete=models.CASCADE,
    )
    status = models.CharField(
        _("status"), max_length=16, choices=Status.choices, default=Status.PENDING
    )
    model_id = models.CharField(_("model id"), max_length=200, blank=True)
    started_at = models.DateTimeField(_("started at"), null=True, blank=True)
    completed_at = models.DateTimeField(_("completed at"), null=True, blank=True)
    prompt_tokens = models.PositiveIntegerField(_("prompt tokens"), default=0)
    completion_tokens = models.PositiveIntegerField(_("completion tokens"), default=0)
    total_tokens = models.PositiveIntegerField(_("total tokens"), default=0)
    duration_ms = models.PositiveIntegerField(_("duration (ms)"), default=0)
    error_code = models.CharField(_("error code"), max_length=64, blank=True)
    error_message = models.TextField(_("error message"), blank=True)
    tool_calls = models.JSONField(_("tool calls"), default=list, blank=True)

    class Meta:
        verbose_name = _("agent run")
        verbose_name_plural = _("agent runs")
        ordering = ("-created_at",)
        indexes = [models.Index(fields=["user", "status"])]

    def __str__(self) -> str:
        return f"{self.user_id} :: {self.status} :: {self.model_id or 'template'}"


class AgentMemory(TimeStampedModel):
    """Persistent, user-scoped memory the agent can save and recall.

    Memory is stored as key/value facts with a type and an optional expiry.
    Only active, unexpired memories are ever recalled.
    """

    class MemoryType(models.TextChoices):
        PREFERENCE = "preference", _("Preference")
        CONTEXT = "context", _("Life context")
        ELIGIBILITY = "eligibility", _("Eligibility fact")
        DOCUMENT = "document", _("Document fact")
        OTHER = "other", _("Other")

    class Source(models.TextChoices):
        EXPLICIT = "explicit", _("Explicitly stated")
        INFERRED = "inferred", _("Inferred by assistant")

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        verbose_name=_("user"),
        related_name="agent_memories",
        on_delete=models.CASCADE,
    )
    memory_type = models.CharField(
        _("memory type"), max_length=16, choices=MemoryType.choices, default=MemoryType.OTHER
    )
    key = models.CharField(_("key"), max_length=200)
    value = models.TextField(_("value"))
    source = models.CharField(
        _("source"), max_length=16, choices=Source.choices, default=Source.EXPLICIT
    )
    expires_at = models.DateTimeField(_("expires at"), null=True, blank=True)
    is_active = models.BooleanField(_("active"), default=True)

    class Meta:
        verbose_name = _("agent memory")
        verbose_name_plural = _("agent memories")
        ordering = ("-updated_at",)
        constraints = [
            models.UniqueConstraint(fields=["user", "key"], name="unique_memory_key_per_user")
        ]
        indexes = [models.Index(fields=["user", "memory_type"])]

    def __str__(self) -> str:
        return f"{self.user_id} :: {self.key}"

    @property
    def is_expired(self) -> bool:
        if self.expires_at is None:
            return False
        from django.utils import timezone

        return timezone.now() >= self.expires_at


class AnswerCitation(TimeStampedModel):
    """A first-class citation record produced by an assistant turn."""

    run = models.ForeignKey(
        AgentRun,
        verbose_name=_("agent run"),
        related_name="citations",
        on_delete=models.CASCADE,
    )
    position = models.PositiveIntegerField(_("position"))
    title = models.CharField(_("title"), max_length=300)
    official_source_url = models.URLField(_("official source URL"), blank=True)
    agency = models.CharField(_("agency"), max_length=200, blank=True)
    is_demo_data = models.BooleanField(_("demo data"), default=False)
    relevance = models.FloatField(_("relevance"), null=True, blank=True)
    chunk_id = models.PositiveBigIntegerField(_("chunk id"), null=True, blank=True)

    class Meta:
        verbose_name = _("answer citation")
        verbose_name_plural = _("answer citations")
        ordering = ("run", "position")
        constraints = [
            models.UniqueConstraint(fields=["run", "position"], name="unique_citation_per_run")
        ]

    def __str__(self) -> str:
        return f"run {self.run_id} :: [{self.position}] {self.title}"
