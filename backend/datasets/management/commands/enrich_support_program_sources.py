"""Enrich missing eligibility text from identity-checked official K-Startup pages."""
from datetime import datetime, timezone, timedelta
import json
import re
from pathlib import Path

import requests
from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from datasets.models import SupportProgram
from datasets.services.program_sources import (
    ProgramSourceError, fetch_official_source, save_official_source, valid_source,
)


class Command(BaseCommand):
    help = "Fetch public official qualification sections; default audit only, --apply stores source metadata."

    def add_arguments(self, parser):
        parser.add_argument("--limit", type=int, default=200)
        parser.add_argument("--program-id", type=int, action="append", dest="program_ids")
        parser.add_argument("--apply", action="store_true")
        parser.add_argument("--refresh", action="store_true")
        parser.add_argument("--output")

    def handle(self, *args, **options):
        if not 1 <= options["limit"] <= 1000:
            raise CommandError("limit은 1~1000이어야 합니다.")
        queryset = SupportProgram.objects.filter(source_name="KSTARTUP").order_by("pk")
        if options["program_ids"]:
            ids = options["program_ids"]
            if any(value < 1 for value in ids):
                raise CommandError("공고 ID는 양의 정수여야 합니다.")
            queryset = queryset.filter(pk__in=ids)
            if queryset.count() != len(set(ids)):
                raise CommandError("일부 K-Startup 공고를 찾지 못했습니다.")
        total = queryset.count()
        now = datetime.now(timezone.utc)
        path = Path(options["output"]) if options["output"] else (
            Path(settings.BASE_DIR) / ".runtime" / "condition-reviews"
            / ("official-sources-" + now.strftime("%Y%m%d-%H%M%S-%f") + ".json")
        )
        if path.exists():
            raise CommandError("기존 보고서는 덮어쓰지 않습니다.")
        rows, failures = [], 0
        with requests.Session() as session:
            for program in queryset[:options["limit"]]:
                cached = program.source_payload.get("eligibility_source")
                try:
                    fresh = (valid_source(program, cached)
                             and timedelta(0) <= now - datetime.fromisoformat(cached["retrieved_at"]) < timedelta(hours=24))
                    if fresh and not options["refresh"]:
                        source, status = cached, "CACHED"
                    else:
                        source = fetch_official_source(program, session=session, retrieved_at=datetime.now(timezone.utc).isoformat())
                        if options["apply"]:
                            save_official_source(program.pk, source)
                        status = "SAVED" if options["apply"] else "AUDITED"
                    rows.append({"support_program_id": program.pk, "status": status, "source": source})
                    failures = 0
                except ProgramSourceError as exc:
                    rows.append({"support_program_id": program.pk, "status": "FAILED", "reason": str(exc)})
                    transient = str(exc) == "SOURCE_CONNECTION_FAILED" or bool(re.fullmatch(r"SOURCE_HTTP_(429|5[0-9][0-9])", str(exc)))
                    failures = failures + 1 if transient else 0
                if len(rows) % 10 == 0:
                    self.stdout.write(json.dumps({"processed": len(rows), "scope": total}, ensure_ascii=False))
                if failures >= 3:
                    break
        summary = {
            "total_scope": total, "processed": len(rows), "is_complete": len(rows) == total,
            "failed": sum(row["status"] == "FAILED" for row in rows),
            "saved": sum(row["status"] == "SAVED" for row in rows),
            "sources_found": sum("source" in row for row in rows),
            "exclusion_sections_found": sum(bool(row.get("source", {}).get("sections", {}).get("aply_excl_trgt_ctnt")) for row in rows),
            "apply": options["apply"], "stopped_after_failures": failures >= 3,
        }
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            with path.open("x", encoding="utf-8") as handle:
                json.dump({"summary": summary, "programs": rows}, handle, ensure_ascii=False, indent=2)
        except (OSError, ValueError):
            raise CommandError("원문 보완 검수 보고서를 저장하지 못했습니다.") from None
        self.stdout.write(json.dumps(summary, ensure_ascii=False))
        self.stdout.write("원문 검수: " + str(path.resolve()))
        self.stdout.write("대상/제외 원문 보완이며 자격 확정·첨부 전체 검토 완료가 아닙니다.")
