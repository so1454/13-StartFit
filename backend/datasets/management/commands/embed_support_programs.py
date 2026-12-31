import os

from django.core.management.base import BaseCommand, CommandError
from django.db import DatabaseError
from django.utils import timezone

from datasets.models import SupportProgram
from datasets.services.program_embeddings import ProgramEmbeddingError, embed_programs
from datasets.services.program_status import active_condition


class Command(BaseCommand):
    help = "Generate missing/changed 512-dim program embeddings with the shared GMS client."

    def add_arguments(self, parser):
        parser.add_argument("program_ids", nargs="*", type=int, help="선택 공고 DB ID. 생략하면 저장된 공고 대상")
        parser.add_argument("--limit", type=int, default=20, help="한 번에 시도할 최대 공고 수, 기본 20")
        parser.add_argument("--force", action="store_true", help="유효한 기존 벡터도 재생성")
        parser.add_argument("--dry-run", action="store_true", help="호출/저장 없이 대상 건수만 확인")
        parser.add_argument("--active-only", action="store_true", help="접수 중 공고만 처리")

    def handle(self, *args, **options):
        if not options["dry_run"] and not os.getenv("GMS_API_KEY", "").strip():
            raise CommandError("GMS_API_KEY가 없습니다. 서버 환경변수 설정 후 실행해주세요.")
        ids = options["program_ids"]
        if any(value < 1 for value in ids):
            raise CommandError("공고 ID는 1 이상 정수여야 합니다.")
        queryset = SupportProgram.objects.all()
        if ids:
            queryset = queryset.filter(pk__in=ids)
            if queryset.count() != len(set(ids)):
                raise CommandError("일부 공고 ID를 찾을 수 없습니다.")
        if options["active_only"]:
            queryset = queryset.filter(active_condition(timezone.localdate()))

        def progress(attempts, result):
            if attempts % 10 == 0:
                self.stdout.write(f"처리 {attempts}건 / 생성 {result.generated} / 실패 {result.failed}")
                self.stdout.flush()

        try:
            result = embed_programs(
                queryset, limit=options["limit"], force=options["force"],
                dry_run=options["dry_run"], on_progress=progress,
            )
        except ProgramEmbeddingError as exc:
            raise CommandError(str(exc)) from None
        except DatabaseError:
            raise CommandError("임베딩 저장에 실패했습니다. DB 상태를 확인하고 다시 실행해주세요.") from None
        self.stdout.write(self.style.SUCCESS(
            f"생성 {result.generated}건 / 기존 유효 {result.skipped}건 / "
            f"실패 {result.failed}건 / 처리 중 원문 변경 {result.stale}건 / "
            f"미리 확인 {result.planned}건"
        ))
        if result.limit_reached:
            self.stdout.write("처리 한도에 도달했습니다. 같은 명령을 다시 실행하면 남은 대상부터 처리합니다.")
        if result.stopped_after_failures:
            self.stdout.write("연속 3건 실패로 추가 호출을 중단했습니다.")
        if result.failed:
            raise CommandError("일부 임베딩 생성에 실패했습니다. 원문은 보존됐으며 재실행할 수 있습니다.")
