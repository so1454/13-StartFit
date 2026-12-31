from collections import defaultdict
from pathlib import Path
from zipfile import BadZipFile

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from datasets.embeddings import COMPANY_AXIS_FIELDS, read_startup_bundle, store_embedding_artifact
from datasets.models import StartupCompany


class Command(BaseCommand):
    help = "Import a StartFit startup fixture and its matching NumPy embeddings from a directory or ZIP file."

    def add_arguments(self, parser):
        parser.add_argument(
            "bundle",
            nargs="?",
            type=Path,
            default=None,
            help="Path to the startup and embedding directory or ZIP bundle (defaults to settings.STARTUP_BUNDLE_PATH)",
        )

    def handle(self, *args, **options):
        bundle_path = options["bundle"] or settings.STARTUP_BUNDLE_PATH
        try:
            companies, artifact, data = read_startup_bundle(bundle_path)
            store_embedding_artifact(artifact, data)
        except (BadZipFile, KeyError, OSError, TypeError, ValidationError, ValueError) as exc:
            raise CommandError(str(exc)) from exc

        groups = defaultdict(list)
        for company in companies:
            conditional_fields = [field for field in COMPANY_AXIS_FIELDS if getattr(company, field)]
            if company.operating_status != StartupCompany.OperatingStatus.UNKNOWN:
                conditional_fields.append("operating_status")
            if company.industry_tags:
                conditional_fields.append("industry_tags")
            if company.summary_ko:
                conditional_fields.append("summary_ko")
            if company.country:
                conditional_fields.append("country")
            groups[tuple(conditional_fields)].append(company)

        with transaction.atomic():
            for conditional_fields, group in groups.items():
                StartupCompany.objects.bulk_create(
                    group,
                    batch_size=200,
                    update_conflicts=True,
                    unique_fields=["source_name", "external_id"],
                    update_fields=[
                        "company_name",
                        "one_liner",
                        "description",
                        "homepage_url",
                        "source_url",
                        "embedding_index",
                        "embedding_artifact",
                        *conditional_fields,
                    ],
                )

        self.stdout.write(self.style.SUCCESS(f"Imported {len(companies)} startups ({artifact[:12]})."))
