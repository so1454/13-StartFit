"""SCRUM-24: 수집·정제 산출물을 생성한다. DB 적재·임베딩은 후속 작업."""
from datetime import date
import json
import os
from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone

from datasets.services.kstartup_client import KStartupClient, KStartupError
from datasets.services.kstartup_normalizer import normalize_records


class Command(BaseCommand):
    help = "Collect and normalize K-Startup v02 announcements into a local JSON snapshot (no DB writes)."

    def add_arguments(self, parser):
        parser.add_argument("--input", type=Path, help="기존 API JSON의 data 배열 또는 원본 레코드 배열로 오프라인 정제")
        parser.add_argument("--output", type=Path, help="새 JSON 파일 경로. 기존 파일을 덮어쓰지 않습니다.")
        parser.add_argument("--per-page", type=int, default=100)
        parser.add_argument("--max-pages", type=int, default=10)
        parser.add_argument("--recruiting", choices=("Y", "N"), default="Y")
        parser.add_argument("--as-of", help="모집 기간을 점검할 기준일 YYYY-MM-DD. 기본값은 한국 시간 오늘")

    def handle(self, *args, **options):
        collected = timezone.localtime()
        try:
            as_of = date.fromisoformat(options["as_of"]) if options["as_of"] else collected.date()
        except ValueError:
            raise CommandError("--as-of는 YYYY-MM-DD 날짜여야 합니다.") from None
        target = options["output"] or (
            settings.BASE_DIR / ".runtime" / "kstartup"
            / f"announcements-{collected.strftime('%Y%m%d-%H%M%S-%f')}.json"
        )
        if target.exists():
            raise CommandError("출력 파일이 이미 존재합니다. 새 경로를 지정해주세요.")
        input_path = options["input"]
        if input_path:
            try:
                payload = json.loads(input_path.read_text(encoding="utf-8-sig"))
            except (OSError, UnicodeError, ValueError):
                raise CommandError("입력 파일을 UTF-8 JSON으로 읽을 수 없습니다.") from None
            records = payload.get("data") if isinstance(payload, dict) else payload
            if not isinstance(records, list):
                raise CommandError("입력 JSON은 공고 배열 또는 data 배열을 포함해야 합니다.")
            collection = {
                "mode": "offline", "pages_fetched": None,
                "expected_count": None, "raw_count": len(records),
                # 오프라인 파일의 완전성/최신성을 수집 성공으로 추정하지 않는다.
                "is_complete": None, "count_stable": None, "recruiting_filter": None,
            }
        else:
            client = None
            try:
                client = KStartupClient()
                records, collection = client.collect(
                    per_page=options["per_page"], max_pages=options["max_pages"],
                    recruiting=options["recruiting"],
                )
                collection["mode"] = "live"
            except KStartupError as exc:
                raise CommandError(str(exc)) from None
            finally:
                if client is not None:
                    client.close()
        bundle = normalize_records(records, collected.isoformat(timespec="seconds"), as_of, collection)
        text = json.dumps(bundle, ensure_ascii=False, indent=2, allow_nan=False) + "\n"
        from urllib.parse import unquote
        key = os.getenv("DATA_GO_KR_API_KEY", "").strip()
        if key and any(secret in text for secret in {key, unquote(key)}):
            raise CommandError("인증정보가 포함된 출력은 저장하지 않습니다.")
        try:
            target.parent.mkdir(parents=True, exist_ok=True)
            # x 모드는 동시에 수집해도 기존 스냅샷을 덮어쓰지 않는다.
            with target.open("x", encoding="utf-8", newline="\n") as stream:
                try:
                    stream.write(text)
                except BaseException:
                    stream.close()
                    target.unlink(missing_ok=True)
                    raise
        except FileExistsError:
            raise CommandError("출력 파일이 이미 존재합니다. 새 경로를 지정해주세요.") from None
        except OSError:
            raise CommandError("수집 결과를 파일에 저장하지 못했습니다. 출력 경로와 권한을 확인해주세요.") from None
        counts = bundle["counts"]
        self.stdout.write(self.style.SUCCESS(
            f"수신 {counts['received']}건 / 정제 {counts['normalized']}건 / "
            f"제외 {counts['rejected']}건 / 중복 {counts['duplicates']}건 / "
            f"추가 확인 {counts['needs_review']}건"
        ))
        if collection["mode"] == "live" and not collection["is_complete"]:
            self.stdout.write(self.style.WARNING("부분 수집입니다. max-pages 제한 또는 수집 중 건수 변경을 확인해주세요."))
        if counts["rejected"]:
            self.stdout.write(self.style.WARNING("제외 사유는 결과의 rejected 배열을 확인해주세요."))
        self.stdout.write(f"JSON: {target}")
