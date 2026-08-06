"""Journey engine: state machine, transitions, progress and next-step logic.

All journey mutations go through this module so that transitions are validated,
writes are transactional, and behaviour is audited. Views never mutate journey
state directly.
"""

from __future__ import annotations

from typing import Any

from django.db import transaction
from django.utils import timezone

from govmate.core.exceptions import GovMateError

from .models import CitizenJourney, JourneyEvent, JourneyStepProgress

RESOLVED = {JourneyStepProgress.Status.COMPLETED, JourneyStepProgress.Status.SKIPPED}
ACTIVE_STEP_STATUSES = {
    JourneyStepProgress.Status.PENDING,
    JourneyStepProgress.Status.IN_PROGRESS,
}

STEP_TRANSITIONS: dict[str, set[str]] = {
    JourneyStepProgress.Status.PENDING: {
        JourneyStepProgress.Status.IN_PROGRESS,
        JourneyStepProgress.Status.COMPLETED,
        JourneyStepProgress.Status.SKIPPED,
        JourneyStepProgress.Status.BLOCKED,
    },
    JourneyStepProgress.Status.IN_PROGRESS: {
        JourneyStepProgress.Status.COMPLETED,
        JourneyStepProgress.Status.SKIPPED,
        JourneyStepProgress.Status.BLOCKED,
    },
    JourneyStepProgress.Status.BLOCKED: {
        JourneyStepProgress.Status.IN_PROGRESS,
        JourneyStepProgress.Status.COMPLETED,
        JourneyStepProgress.Status.SKIPPED,
    },
    JourneyStepProgress.Status.COMPLETED: set(),
    JourneyStepProgress.Status.SKIPPED: set(),
}

JOURNEY_TRANSITIONS: dict[str, set[str]] = {
    CitizenJourney.Status.NOT_STARTED: {
        CitizenJourney.Status.IN_PROGRESS,
        CitizenJourney.Status.CANCELLED,
    },
    CitizenJourney.Status.IN_PROGRESS: {
        CitizenJourney.Status.BLOCKED,
        CitizenJourney.Status.COMPLETED,
        CitizenJourney.Status.CANCELLED,
    },
    CitizenJourney.Status.BLOCKED: {
        CitizenJourney.Status.IN_PROGRESS,
        CitizenJourney.Status.COMPLETED,
        CitizenJourney.Status.CANCELLED,
    },
    CitizenJourney.Status.COMPLETED: set(),
    CitizenJourney.Status.CANCELLED: set(),
}

_TERMINAL = {CitizenJourney.Status.COMPLETED, CitizenJourney.Status.CANCELLED}


def _audit(journey: CitizenJourney, event_type: str, detail: str = "") -> None:
    JourneyEvent.objects.create(journey=journey, event_type=event_type, detail=detail)


def _active_step_progress(journey: CitizenJourney) -> list[JourneyStepProgress]:
    return list(
        journey.steps.filter(service_step__is_active=True)
        .select_related("service_step")
        .order_by("service_step__position", "service_step__id")
    )


def _apply_journey_status(
    journey: CitizenJourney, target: str, event_type: str, *, save: bool = True
) -> None:
    if target == journey.status:
        # No-op transition (e.g. remaining in_progress while one step advances).
        return
    if target not in JOURNEY_TRANSITIONS.get(journey.status, set()):
        raise GovMateError(
            "INVALID_JOURNEY_TRANSITION",
            f"Journey cannot move from '{journey.status}' to '{target}'.",
            status_code=409,
        )
    journey.status = target
    if target == CitizenJourney.Status.COMPLETED:
        journey.completed_at = timezone.now()
    if save:
        journey.save(update_fields=["status", "completed_at"])
        _audit(journey, event_type)


def _recompute(journey: CitizenJourney) -> None:
    """Recompute progress, next step and journey status after a step change."""
    steps = _active_step_progress(journey)
    total = len(steps)
    resolved = sum(1 for s in steps if s.status in RESOLVED)
    journey.progress_percentage = round(resolved / total * 100) if total else 0

    next_step = next((s for s in steps if s.status in ACTIVE_STEP_STATUSES), None)
    journey.current_step = next_step.service_step if next_step else None

    if total and resolved == total:
        target: str = CitizenJourney.Status.COMPLETED
    elif any(s.status == JourneyStepProgress.Status.BLOCKED for s in steps):
        target = CitizenJourney.Status.BLOCKED
    elif journey.status in _TERMINAL:
        target = journey.status
    else:
        target = CitizenJourney.Status.IN_PROGRESS

    event = None
    if (
        target == CitizenJourney.Status.COMPLETED
        and journey.status != CitizenJourney.Status.COMPLETED
    ):
        event = "journey.completed"
    elif (
        target == CitizenJourney.Status.BLOCKED and journey.status != CitizenJourney.Status.BLOCKED
    ):
        event = "journey.blocked"
    elif (
        target == CitizenJourney.Status.IN_PROGRESS
        and journey.status == CitizenJourney.Status.BLOCKED
    ):
        event = "journey.unblocked"

    _apply_journey_status(journey, target, event or "journey.progress", save=False)
    journey.save(
        update_fields=[
            "status",
            "progress_percentage",
            "current_step",
            "completed_at",
            "updated_at",
        ]
    )
    if event:
        _audit(journey, event)


@transaction.atomic
def create_journey(user: Any, service: Any) -> CitizenJourney:
    """Create a journey with step-progress records and start it."""
    service_steps = list(service.steps.filter(is_active=True).order_by("position", "id"))
    if not service_steps:
        raise GovMateError(
            "SERVICE_HAS_NO_STEPS",
            "This service has no active steps yet.",
            status_code=409,
        )

    journey = CitizenJourney(user=user, service=service)
    journey.save()
    JourneyStepProgress.objects.bulk_create(
        [JourneyStepProgress(journey=journey, service_step=step) for step in service_steps]
    )
    _apply_journey_status(
        journey,
        CitizenJourney.Status.IN_PROGRESS,
        "journey.started",
        save=False,
    )
    journey.started_at = timezone.now()
    journey.current_step = service_steps[0]
    journey.save(update_fields=["status", "started_at", "current_step", "updated_at"])
    _audit(journey, "journey.created")
    _audit(journey, "journey.started")
    return journey


@transaction.atomic
def update_step_status(
    journey: CitizenJourney,
    service_step: Any,
    new_status: str,
    citizen_notes: str = "",
) -> CitizenJourney:
    """Validate and apply a step transition, then recompute the journey."""
    journey = CitizenJourney.objects.select_for_update().get(pk=journey.pk)
    if journey.status in _TERMINAL:
        raise GovMateError(
            "JOURNEY_CLOSED",
            f"This journey is {journey.status} and can no longer be updated.",
            status_code=409,
        )

    progress = JourneyStepProgress.objects.select_for_update().get(
        journey=journey, service_step=service_step
    )
    allowed = STEP_TRANSITIONS[progress.status]
    if new_status not in allowed:
        raise GovMateError(
            "INVALID_STEP_TRANSITION",
            f"Step cannot move from '{progress.status}' to '{new_status}'.",
            status_code=409,
        )
    if new_status == JourneyStepProgress.Status.SKIPPED and service_step.is_mandatory:
        raise GovMateError(
            "CANNOT_SKIP_MANDATORY_STEP",
            "Mandatory steps cannot be skipped.",
            status_code=409,
        )

    progress.status = new_status
    if citizen_notes:
        progress.citizen_notes = citizen_notes
    if new_status == JourneyStepProgress.Status.COMPLETED:
        progress.completed_at = timezone.now()
    progress.save(
        update_fields=[
            "status",
            "citizen_notes",
            "completed_at",
            "updated_at",
        ]
    )
    _audit(journey, f"step.{new_status}", detail=f"step={service_step.id}")

    _recompute(journey)
    return journey


@transaction.atomic
def cancel_journey(journey: CitizenJourney) -> CitizenJourney:
    journey = CitizenJourney.objects.select_for_update().get(pk=journey.pk)
    _apply_journey_status(journey, CitizenJourney.Status.CANCELLED, "journey.cancelled")
    return journey
