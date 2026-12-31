from pathlib import Path

from django.core.management.base import BaseCommand, CommandError
from django.db import DatabaseError

from datasets.services.program_importer import (
    ProgramImportError, import_programs, read_program_bundle,
)


class Command(BaseCommand):
    help = "Import a normalized K-Startup snapshot without deleting historical notices."

    def add_arguments(self, parser):
        parser.add_argument("bundle", type=Path, help="collect_support_programs가 만든 JSON 파일")
        parser.add_argument("--dry-run", action="store_true", help="형식·변경 건수만 확인하고 DB에 저장하지 않음")

    def handle(self, *args, **options):
        try:
            prepared, partial = read_program_bundle(options["bundle"])
            result = import_programs(prepared, partial=partial, dry_run=options["dry_run"])
        except ProgramImportError as exc:
            raise CommandError(str(exc)) from None
        except DatabaseError:
            raise CommandError('DB 적재에 실패해 이번 변경을 취소했습니다. DB 상태를 확인해주세요.') from None
        prefix = "[미리 확인] " if options["dry_run"] else ""
        self.stdout.write(self.style.SUCCESS(
            f"{prefix}신규 {result.created}건 / 변경 {result.updated}건 / "
            f"동일 {result.unchanged}건 / 오래된 스냅샷 제외 {result.stale}건 / "
            f"재생성 필요 임베딩 {result.embeddings_invalidated}건"
        ))
        if result.partial:
            self.stdout.write(self.style.WARNING("부분·오프라인 수집입니다. 포함된 공고만 반영하며 누락된 공고는 삭제·마감 처리하지 않습니다."))
