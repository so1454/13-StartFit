"""인증 E2E 전용 서버. 마이그레이션과 요청은 같은 임시 DB를 사용한다."""
import os
import secrets
import tempfile
import time
from unittest.mock import patch
import sys
from pathlib import Path
from wsgiref.simple_server import make_server

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "backend"))
database = tempfile.TemporaryDirectory()
test_db = str(Path(database.name) / "e2e.sqlite3")
os.environ.update(
    DJANGO_SETTINGS_MODULE="startfit.settings",
    GMS_API_KEY="",
    DJANGO_SQLITE_PATH=test_db,
    DJANGO_SECRET_KEY=secrets.token_urlsafe(48),
    DJANGO_ALLOWED_HOSTS="127.0.0.1",
)

from django.core.management import call_command
from django.core.wsgi import get_wsgi_application
from django.conf import settings

if __name__ == "__main__":
    application = get_wsgi_application()
    if settings.DATABASES["default"]["NAME"] != test_db:
        raise RuntimeError("Expected an isolated temporary database")
    call_command("migrate", interactive=False, verbosity=0)
    from datetime import timedelta
    from django.utils import timezone
    from datasets.models import StartupCompany, CompanySignal, SupportProgram

    today = timezone.localdate()
    SupportProgram.objects.create(
        source_name="KSTARTUP", external_id="e2e-program", title="판매자 문의 분류 서비스 개발 지원",
        detail_url="https://example.org/program", program_category="RND", target_stage="EARLY",
        apply_start_date=today - timedelta(days=5), apply_end_date=today + timedelta(days=20),
        source_payload={"raw": {"aply_trgt_ctnt": "사업장 소재지: 광주광역시"},
                        "normalization": {"description": "판매자 반복 문의 분류 서비스 개발",
                                          "period_valid": True, "recruiting_flag": "Y"}},
    )

    company = StartupCompany.objects.create(
        source_name="KDB_NEXTROUND", external_id="e2e-company", company_name="문의 도우미",
        description="반복 문의 분류 서비스 판매자", structured_customer="판매자",
        structured_problem="반복 문의", one_liner="분류 서비스", operating_status="ACTIVE",
        homepage_url="https://example.org/home", source_url="https://example.org/company",
    )
    CompanySignal.objects.create(
        company=company, signal_type="NAVER_NEWS", source_name="검증용 자료",
        source_url="https://example.org/news", title="고객 응대 도구 출시", summary="판매자 대상 분류 서비스 공개",
    )
    with make_server("127.0.0.1", 45800, application) as server:
        def offline_evidence(version):
            # Leave time to navigate while exercising the real worker and DB without external calls.
            time.sleep(4)
            return None

        def interview_fixture(system, user, **kwargs):
            import json
            payload = json.loads(user)
            value = payload["utterance"]
            if payload["field"] == "solution_summary":
                if value == "화장품에 대한 유해약품을 알려주는 앱":
                    question = "이 앱의 주요 기능이나 타겟 고객에 대해 설명해 주실 수 있나요?"
                    return {"intent": "ANSWER", "reply": question,
                            "candidate": {"value": "주요 기능 설명", "quote": question, "confirmation": False}}
                return {"intent": "ANSWER", "reply": "", "candidate": None}
            if payload["field"] == "title" and value == "이름은 장바구니 도우미로 할게요":
                return {"intent": "ANSWER", "reply": "이 이름으로 정리할까요?", "candidate": {
                    "value": "장바구니 도우미", "quote": value, "confirmation": True}}
            if payload["field"] == "problem_statement" and value.startswith("장문 검토 사례"):
                return {"intent": "CLARIFY", "reply": "불편했던 상황을 조금만 더 알려주세요.", "candidate": None}
            if payload["field"] == "funding.step" and value == "지금 별도로 진행할 준비 계획은 전혀 세우지 않았어요.":
                return {"intent": "ANSWER", "reply": "", "candidate": {
                    "value": "없음", "quote": value, "confirmation": True, "answer_status": "ANSWERED"}}
            if value == "모르겠어요":
                return {"intent": "UNCERTAIN", "reply": "어느 부분이 아직 정해지지 않았나요?", "candidate": None}
            return {"intent": "ANSWER", "reply": "", "candidate": {"value": value, "quote": value, "confirmation": False}}

        def draft_questions_fixture(system, user, **kwargs):
            import json
            description = json.loads(user)["idea"]
            if description == "구매할 물건을 정리하는 앱":
                # Deliberately wrong extraction: a description is not a chosen name.
                return {"inputs": {"title": description},
                        "questions": {"target_customer": "이 서비스 이름을 무엇으로 정할까요?"}}
            if description == "서비스 이름은 장바구니 도우미예요. 구매할 물건을 정리하는 앱이에요.":
                return {"inputs": {"title": "장바구니 도우미"}, "questions": {}}
            return None

        with patch("analyses.services.orchestrator.fetch_external_evidence", offline_evidence), patch("ideas.interview.chat_json", interview_fixture), patch("ideas.services.chat_json", draft_questions_fixture):
            server.serve_forever()
