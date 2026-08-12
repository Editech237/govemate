"""Seed clearly-labelled DEMO knowledge sources.

Content is explicitly marked ``is_demo_data=True`` and carries a visible
``[DEMO]`` prefix; it is NOT official government information. A content
administrator must replace it with content traced to an approved source.

Usage:  python manage.py seed_demo_knowledge
"""

from django.core.management.base import BaseCommand
from govmate.knowledge.ingestion import ingest_source, review_source
from govmate.knowledge.models import KnowledgeSource
from govmate.services.models import GovernmentService

DEMO_PREFIX = "[DEMO]"
DEMO_NOTE = (
    "[DEMO placeholder] Replace with content verified against an approved "
    "government source before use with citizens."
)


def _source_data():
    return [
        {
            "service_slug": "passport-application",
            "title": "Passport application procedure guide",
            "content": "\n\n".join(
                [
                    "Applying for a passport: overview. " + DEMO_NOTE,
                    "You will need the required documents listed in the service "
                    "steps, a completed application form, and to attend an "
                    "appointment at the issuing office. This paragraph describes "
                    "the overall structure of the procedure.",
                    "Required documents typically include an application form, "
                    "photo identification, and recent passport photographs. The "
                    "exact list is confirmed by the issuing authority.",
                    "Submission and processing. After you submit the application "
                    "you may be asked to pay a fee and wait for processing before "
                    "collecting the passport. Processing times vary. " + DEMO_NOTE,
                ]
            ),
        },
        {
            "service_slug": "birth-certificate",
            "title": "Birth certificate request guide",
            "content": "\n\n".join(
                [
                    "Requesting a birth certificate: overview. " + DEMO_NOTE,
                    "The request is made at the civil-status registry office "
                    "covering the place of birth. A request letter and proof of "
                    "identity are typically required.",
                    "Processing and collection. Once the request is filed and any "
                    "fee is paid, the certificate is prepared and can be collected "
                    "at the office. Timing is set by the records office. " + DEMO_NOTE,
                ]
            ),
        },
        {
            "service_slug": "business-registration",
            "title": "Business registration guide",
            "content": "\n\n".join(
                [
                    "Registering a business: overview. " + DEMO_NOTE,
                    "You prepare the planned business details, gather the required "
                    "documents including a registration form and proof of identity, "
                    "and submit the registration request.",
                    "After submission and payment of the applicable fee, the "
                    "registration office confirms the registration and issues the "
                    "confirmation documents. " + DEMO_NOTE,
                ]
            ),
        },
    ]


class Command(BaseCommand):
    help = "Seed demo knowledge sources linked to demo services and approve them."

    def handle(self, *args, **options) -> None:
        for data in _source_data():
            service = GovernmentService.objects.filter(
                slug=data["service_slug"], is_demo_data=True
            ).first()
            if service is None:
                self.stdout.write(
                    self.style.WARNING(f"skip {data['service_slug']}: run seed_demo_services first")
                )
                continue

            agency = service.agency
            source, created = KnowledgeSource.objects.get_or_create(
                agency=agency,
                service=service,
                title=DEMO_PREFIX + " " + data["title"],
                defaults={
                    "source_type": KnowledgeSource.SourceType.PLAIN_TEXT,
                    "content_text": data["content"],
                    "language": "en",
                    "country": service.country,
                    "is_demo_data": True,
                },
            )

            if created:
                ingest_source(source.id)
            review_source(source.id, approved=True, verified_by=None)
            source.refresh_from_db()
            self.stdout.write(
                self.style.SUCCESS(
                    f"knowledge {source.title}: {source.chunks.count()} chunks approved"
                )
            )

        self.stdout.write(self.style.WARNING("Demo knowledge is NOT official government content."))
