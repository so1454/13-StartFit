"""Read saved public eligibility text; produce an auditable local report, not DB writes."""
from collections import Counter
from datetime import datetime, timezone
import json
from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from analyses.track_b.contracts import RiskInputError
from analyses.track_b.condition_reader import PARSER_VERSION, read_program_conditions
from analyses.track_b.program_data import program_snapshot
from datasets.models import SupportProgram


class Command(BaseCommand):
    help = "Extract literal eligibility conditions with source evidence; no AI/network or DB updates."

    def add_arguments(self, parser):
        parser.add_argument("--limit", type=int, default=200)
        parser.add_argument("--program-id", type=int, action="append", dest="program_ids")
        parser.add_argument("--output")

    def handle(self, *args, **options):
        limit = options["limit"]
        if type(limit) is not int or not 1 <= limit <= 1000:
            raise CommandError("limit은 1~1000 사이 정수여야 합니다.")
        queryset = SupportProgram.objects.order_by("source_name", "external_id")
        if options["program_ids"]:
            ids = options["program_ids"]
            if any(value < 1 for value in ids):
                raise CommandError("공고 ID는 양의 정수여야 합니다.")
            queryset = queryset.filter(pk__in=ids)
            if queryset.count() != len(set(ids)):
                raise CommandError("일부 공고 ID를 찾을 수 없습니다.")
        total = queryset.count()
        rows = []
        try:
            for model in queryset[:limit]:
                snapshot = program_snapshot(model)
                parsed = read_program_conditions(snapshot)
                rows.append({
                    **parsed, "source_name": model.source_name, "external_id": model.external_id,
                    "source_url": model.detail_url, "collected_at": model.collected_at.isoformat(),
                })
        except RiskInputError as exc:
            raise CommandError(str(exc)) from None
        counts = Counter(row["review"]["status"] for row in rows)
        summary = {
            "total_scope": total, "processed": len(rows), "is_complete": len(rows) == total,
            "complete": counts["COMPLETE"], "partial": counts["PARTIAL"],
            "conditions": sum(len(row["review"]["conditions"]) for row in rows),
            "candidate_mentions": sum(len(row["candidate_mentions"]) for row in rows),
            "unresolved": sum(len(row["unresolved"]) for row in rows),
        }
        path = Path(options["output"]) if options["output"] else (
            Path(settings.BASE_DIR) / ".runtime" / "condition-reviews"
            / ("review-" + datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S-%f") + ".json")
        )
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            with path.open("x", encoding="utf-8") as handle:
                json.dump({"parser_version": PARSER_VERSION, "summary": summary, "programs": rows},
                          handle, ensure_ascii=False, indent=2, allow_nan=False)
        except FileExistsError:
            raise CommandError("기존 판독 결과는 덮어쓰지 않습니다. 새 출력 경로를 사용해주세요.") from None
        except (OSError, ValueError):
            raise CommandError("공고 조건 판독 보고서를 저장하지 못했습니다.") from None
        self.stdout.write(json.dumps(summary, ensure_ascii=False))
        self.stdout.write("판독 결과: " + str(path.resolve()))
        self.stdout.write("제공된 원문 범위의 판독 결과이며 자격 확정·DB 갱신·최종 통합 검증이 아닙니다.")
