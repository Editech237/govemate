"""Run a full guided demo: seed data, create users, start journeys and ask.

Usage:  python manage.py demo

Seeds demo services and knowledge, creates an admin and a citizen, starts a
passport journey, and runs several grounded agent turns (including memory
save/recall and a journey-status question) so the whole pipeline can be seen
end-to-end without AWS.
"""

from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.core.management.base import BaseCommand

from govmate.assistant.models import Conversation
from govmate.assistant.services import ask_question
from govmate.journeys.services import create_journey
from govmate.services.models import GovernmentService

DEMO_PASSWORD = "GovMate-Demo-Pass-2026!"


class Command(BaseCommand):
    help = "Seed demo data and run a guided GovMate agent demo."

    def handle(self, *args, **options) -> None:
        User = get_user_model()

        call_command("seed_demo_services")
        call_command("seed_demo_knowledge")

        admin, created = User.objects.get_or_create(
            email="admin@example.com",
            defaults={"role": "admin", "is_staff": True},
        )
        if created:
            admin.set_password(DEMO_PASSWORD)
            admin.save()
        citizen, created = User.objects.get_or_create(
            email="demo@example.com",
            defaults={"role": "citizen", "preferred_language": "en"},
        )
        if created:
            citizen.set_password(DEMO_PASSWORD)
            citizen.save()

        service = GovernmentService.objects.filter(
            slug="passport-application", is_active=True
        ).first()
        if service is None:
            self.stdout.write(self.style.ERROR("No passport-application service found."))
            return

        journey = create_journey(citizen, service)
        conversation = Conversation.objects.create(user=citizen, language="en", title="Demo")

        self.stdout.write(
            self.style.SUCCESS(f"Journey {journey.id} started for passport application.")
        )

        turns = [
            "What documents do I need for a passport?",
            "Remember my region is Centre",
            "What do you know about me?",
            "What should I do next on my journey?",
        ]
        for question in turns:
            message = ask_question(citizen, conversation, question)
            self.stdout.write("")
            self.stdout.write(self.style.MIGRATE_HEADING(f"Q: {question}"))
            self.stdout.write(message.content)

        run = conversation.runs.first()
        self.stdout.write("")
        if run is not None:
            self.stdout.write(
                self.style.SUCCESS(
                    f"Demo complete. Latest run: {run.status} "
                    f"({run.total_tokens} tokens, {run.duration_ms} ms)."
                )
            )
        else:
            self.stdout.write(self.style.SUCCESS("Demo complete. No runs were recorded."))
        self.stdout.write(
            self.style.WARNING(
                "Demo content is clearly-labelled placeholder data, not official government advice."
            )
        )
