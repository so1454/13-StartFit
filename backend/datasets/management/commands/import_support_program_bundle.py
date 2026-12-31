from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import DatabaseError

from datasets.services.program_bundle import import_program_export, read_program_export
from datasets.services.program_importer import ProgramImportError


class Command(BaseCommand):
    help = "Restore public K-Startup notices and existing vectors without external API calls."

    def add_arguments(self, parser):
        parser.add_argument("bundle", nargs="?", type=Path,
                            default=settings.BASE_DIR.parent / "data/processed/support_programs/programs.json")
        parser.add_argument("--dry-run", action="store_true", help="검증·변경 건수만 확인하고 DB에 저장하지 않음")

    def handle(self, *args, **options):
        try:
            programs = read_program_export(options["bundle"])
            result = import_program_export(programs, dry_run=options["dry_run"])
        except ProgramImportError as exc:
            raise CommandError(str(exc)) from None
        except DatabaseError:
            raise CommandError("DB 적재에 실패해 이번 번들 변경을 취소했습니다.") from None
        prefix = "[미리 확인] " if options["dry_run"] else ""
        self.stdout.write(self.style.SUCCESS(
            f"{prefix}신규 {result.created}건 / 변경 {result.updated}건 / 동일 {result.unchanged}건 / "
            f"오래된 원문 유지 {result.stale}건 / 기존 벡터 복원 {result.embeddings_restored}건"
        ))
        self.stdout.write("계정·아이디어·보고서는 변경하지 않으며 새 임베딩 API를 호출하지 않습니다.")
