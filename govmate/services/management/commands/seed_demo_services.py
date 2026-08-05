"""Seed clearly-labelled DEMO government services.

No official facts are invented: every service/agency is marked
``is_demo_data=True`` and step/document content is neutral placeholder text that
a content administrator must replace with content traced to an approved source.

Usage:  python manage.py seed_demo_services
"""

from django.core.management.base import BaseCommand

from govmate.agencies.models import GovernmentAgency
from govmate.services.models import (
    Category,
    GovernmentService,
    RequiredDocumentType,
    ServiceStep,
)

DEMO = " (DEMO)"
DEMO_NOTE = (
    "[DEMO placeholder] Replace with content verified against an approved "
    "government source before use with citizens."
)


def _service_data():
    return [
        {
            "category": ("identity", "Identity documents", "Documents d'identité"),
            "agency": (
                "Consular Affairs Division",
                "Demo placeholder for the authority issuing passports.",
            ),
            "service": {
                "slug": "passport-application",
                "name": "Passport application",
                "short_description": "How to apply for a new passport.",
                "full_description": ("Structure of a passport application procedure. " + DEMO_NOTE),
                "eligibility_summary": "Eligibility is determined by the issuing authority.",
                "estimated_processing_time_text": "Processing time not confirmed for demo.",
            },
            "steps": [
                ("Gather required documents", "Collect the documents listed below.", True),
                ("Complete the application form", "Follow the form instructions.", True),
                ("Submit your application", "Submit at the designated office or channel.", True),
                ("Pay the applicable fee", "Fees are not confirmed for demo data.", True),
                ("Collect your passport", "Return to collect once ready.", True),
            ],
            "documents": [
                ("Application form", "The completed application form.", "pdf,jpg,png"),
                ("Photo identification", "A valid form of photo identification.", "pdf,jpg,png"),
                ("Passport photographs", "Recent passport-sized photographs.", "jpg,png"),
            ],
        },
        {
            "category": ("civil-status", "Civil status", "État civil"),
            "agency": (
                "Civil Status Records Office",
                "Demo placeholder for civil-status records administration.",
            ),
            "service": {
                "slug": "birth-certificate",
                "name": "Birth certificate procedure",
                "short_description": "How to request a birth certificate.",
                "full_description": ("Structure of a birth-certificate procedure. " + DEMO_NOTE),
                "eligibility_summary": "Eligibility is determined by the records office.",
                "estimated_processing_time_text": "Processing time not confirmed for demo.",
            },
            "steps": [
                ("Gather required documents", "Collect the documents listed below.", True),
                ("Locate the registry office", "Find the relevant civil-status office.", True),
                ("Request the certificate", "Make the request as instructed.", True),
                ("Pay the applicable fee", "Fees are not confirmed for demo data.", True),
                ("Collect the certificate", "Return to collect once ready.", True),
            ],
            "documents": [
                ("Request letter", "A written request for the certificate.", "pdf,jpg,png"),
                ("Proof of identity", "Valid identity of the requester.", "pdf,jpg,png"),
            ],
        },
        {
            "category": ("business", "Business registration", "Registre du commerce"),
            "agency": (
                "Business Registration Office",
                "Demo placeholder for business-registration administration.",
            ),
            "service": {
                "slug": "business-registration",
                "name": "Business registration",
                "short_description": "How to register a business.",
                "full_description": (
                    "Structure of a business-registration procedure. " + DEMO_NOTE
                ),
                "eligibility_summary": "Eligibility is determined by the registration office.",
                "estimated_processing_time_text": "Processing time not confirmed for demo.",
            },
            "steps": [
                ("Prepare business details", "Prepare the planned business information.", True),
                ("Gather required documents", "Collect the documents listed below.", True),
                ("Submit the registration", "Submit the registration request.", True),
                ("Pay the applicable fee", "Fees are not confirmed for demo data.", True),
                ("Receive registration documents", "Collect the confirmation documents.", True),
            ],
            "documents": [
                ("Registration form", "The completed registration form.", "pdf,jpg,png"),
                ("Proof of identity", "Valid identity of the applicant.", "pdf,jpg,png"),
            ],
        },
    ]


class Command(BaseCommand):
    help = "Seed demo categories, agencies, services, steps and required documents."

    def handle(self, *args, **options) -> None:
        for data in _service_data():
            cat_slug, cat_name, cat_fr = data["category"]
            category, _ = Category.objects.get_or_create(
                slug=cat_slug, defaults={"name": cat_name, "name_fr": cat_fr}
            )

            agency_name, agency_desc = data["agency"]
            agency, _ = GovernmentAgency.objects.get_or_create(
                name=agency_name + DEMO,
                defaults={
                    "slug": agency_name.lower().replace(" ", "-") + "-demo",
                    "description": agency_desc + " " + DEMO_NOTE,
                    "is_demo_data": True,
                },
            )

            svc = data["service"]
            service, created = GovernmentService.objects.get_or_create(
                slug=svc["slug"],
                defaults={
                    "name": svc["name"] + DEMO,
                    "category": category,
                    "agency": agency,
                    "short_description": svc["short_description"],
                    "full_description": svc["full_description"],
                    "eligibility_summary": svc["eligibility_summary"],
                    "estimated_processing_time_text": svc["estimated_processing_time_text"],
                    "is_demo_data": True,
                },
            )

            for index, (title, instructions, mandatory) in enumerate(data["steps"], start=1):
                ServiceStep.objects.get_or_create(
                    service=service,
                    position=index,
                    defaults={
                        "title": title,
                        "instructions": instructions + " " + DEMO_NOTE,
                        "is_mandatory": mandatory,
                    },
                )

            for doc_name, doc_desc, file_types in data["documents"]:
                RequiredDocumentType.objects.get_or_create(
                    service=service,
                    name=doc_name,
                    defaults={
                        "description": doc_desc,
                        "accepted_file_types": file_types,
                    },
                )

            self.stdout.write(
                self.style.SUCCESS(f"service {svc['slug']}: {'created' if created else 'exists'}")
            )

        self.stdout.write(self.style.WARNING("Demo data is NOT official government content."))
