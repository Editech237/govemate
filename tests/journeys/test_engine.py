"""Journey engine unit tests: transitions, progress, next-step, audit."""

import pytest
from govmate.core.exceptions import GovMateError
from govmate.journeys.models import CitizenJourney, JourneyEvent, JourneyStepProgress
from govmate.journeys.services import (
    cancel_journey,
    create_journey,
    update_step_status,
)

pytestmark = pytest.mark.django_db


def _service_with_steps(service_factory, n_steps=3, mandatory=(True, True, True)):
    from govmate.services.models import ServiceStep

    service = service_factory()
    for i in range(1, n_steps + 1):
        ServiceStep.objects.create(
            service=service,
            position=i,
            title=f"Step {i}",
            is_mandatory=mandatory[i - 1],
        )
    return service


def test_create_journey_starts_and_creates_pending_steps(citizen, service_factory):
    service = _service_with_steps(service_factory)
    journey = create_journey(citizen, service)
    assert journey.status == CitizenJourney.Status.IN_PROGRESS
    assert journey.progress_percentage == 0
    assert journey.current_step.position == 1
    assert journey.steps.count() == 3
    assert set(journey.steps.values_list("status", flat=True)) == {"pending"}
    assert journey.started_at is not None


def test_create_journey_requires_active_steps(citizen, service_factory):
    service = service_factory()
    with pytest.raises(GovMateError) as exc:
        create_journey(citizen, service)
    assert exc.value.code == "SERVICE_HAS_NO_STEPS"


def test_completing_all_steps_completes_journey(citizen, service_factory):
    service = _service_with_steps(service_factory, n_steps=3)
    journey = create_journey(citizen, service)
    for progress in journey.steps.order_by("service_step__position"):
        update_step_status(journey, progress.service_step, JourneyStepProgress.Status.COMPLETED)
    journey.refresh_from_db()
    assert journey.status == CitizenJourney.Status.COMPLETED
    assert journey.progress_percentage == 100
    assert journey.current_step is None
    assert journey.completed_at is not None


def test_blocking_step_blocks_journey(citizen, service_factory):
    service = _service_with_steps(service_factory, n_steps=2)
    journey = create_journey(citizen, service)
    first = journey.steps.order_by("service_step__position").first().service_step
    journey = update_step_status(journey, first, JourneyStepProgress.Status.BLOCKED)
    assert journey.status == CitizenJourney.Status.BLOCKED


def test_unblock_restores_in_progress(citizen, service_factory):
    service = _service_with_steps(service_factory, n_steps=2)
    journey = create_journey(citizen, service)
    first = journey.steps.order_by("service_step__position").first().service_step
    update_step_status(journey, first, JourneyStepProgress.Status.BLOCKED)
    journey = update_step_status(journey, first, JourneyStepProgress.Status.IN_PROGRESS)
    assert journey.status == CitizenJourney.Status.IN_PROGRESS


def test_skip_optional_step_allowed_and_counts(citizen, service_factory):
    service = _service_with_steps(service_factory, n_steps=2, mandatory=(True, False))
    journey = create_journey(citizen, service)
    optional = journey.steps.filter(service_step__is_mandatory=False).first().service_step
    journey = update_step_status(journey, optional, JourneyStepProgress.Status.SKIPPED)
    assert journey.progress_percentage == 50
    assert journey.status == CitizenJourney.Status.IN_PROGRESS


def test_skip_mandatory_step_rejected(citizen, service_factory):
    service = _service_with_steps(service_factory, n_steps=2)
    journey = create_journey(citizen, service)
    first = journey.steps.order_by("service_step__position").first().service_step
    with pytest.raises(GovMateError) as exc:
        update_step_status(journey, first, JourneyStepProgress.Status.SKIPPED)
    assert exc.value.code == "CANNOT_SKIP_MANDATORY_STEP"


def test_invalid_step_transition_rejected(citizen, service_factory):
    service = _service_with_steps(service_factory, n_steps=2)
    journey = create_journey(citizen, service)
    step = journey.steps.order_by("service_step__position").first().service_step
    update_step_status(journey, step, JourneyStepProgress.Status.COMPLETED)
    with pytest.raises(GovMateError) as exc:
        update_step_status(journey, step, JourneyStepProgress.Status.IN_PROGRESS)
    assert exc.value.code == "INVALID_STEP_TRANSITION"


def test_progress_percentage_partial(citizen, service_factory):
    service = _service_with_steps(service_factory, n_steps=3)
    journey = create_journey(citizen, service)
    first = journey.steps.order_by("service_step__position").first().service_step
    journey = update_step_status(journey, first, JourneyStepProgress.Status.COMPLETED)
    assert journey.progress_percentage == 33  # round(1/3 * 100)


def test_next_step_advances(citizen, service_factory):
    service = _service_with_steps(service_factory, n_steps=3)
    journey = create_journey(citizen, service)
    first = journey.steps.order_by("service_step__position").first().service_step
    journey = update_step_status(journey, first, JourneyStepProgress.Status.COMPLETED)
    assert journey.current_step.position == 2


def test_update_rejected_after_cancel(citizen, service_factory):
    service = _service_with_steps(service_factory, n_steps=1)
    journey = create_journey(citizen, service)
    cancel_journey(journey)
    step = journey.steps.first().service_step
    with pytest.raises(GovMateError) as exc:
        update_step_status(journey, step, JourneyStepProgress.Status.COMPLETED)
    assert exc.value.code == "JOURNEY_CLOSED"


def test_audit_events_recorded(citizen, service_factory):
    service = _service_with_steps(service_factory, n_steps=1)
    journey = create_journey(citizen, service)
    update_step_status(
        journey, journey.steps.first().service_step, JourneyStepProgress.Status.COMPLETED
    )
    event_types = list(journey.events.values_list("event_type", flat=True))
    assert "journey.created" in event_types
    assert "journey.started" in event_types
    assert "step.completed" in event_types
    assert "journey.completed" in event_types
    assert JourneyEvent.objects.count() >= 4
