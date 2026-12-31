import uuid
from functools import partial
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.test import TestCase
from rest_framework.test import APIClient

from analyses.services.orchestrator import run_idea_analysis
from .models import IdeaDraft, IdeaVersion
from .revisions import Conflict, save_derived


class DraftTests(TestCase):
    root = "/api/v1/ideas/drafts/"

    def setUp(self):
        cache.clear()
        self.client = APIClient()
        self.user = get_user_model().objects.create_user(username="owner", startup_stage="EARLY")
        self.client.force_authenticate(self.user)
        self.key = str(uuid.uuid4())
        self.url = self.root + self.key + "/"
        self.body = {"id": self.key, "title": "테스트", "inputs": {
            "solution_summary": "분류", "problem_statement": "문의", "target_customer": "가게",
            "preparation_stage": "IDEA", "has_funding_need": False,
        }, "conversation": {"summary": "정리", "messages": [{"role": "user", "content": "원문"}]}}

    def create(self):
        result = self.client.post(self.root, self.body, format="json")
        self.assertEqual(result.status_code, 201, result.data)

    def submit(self):
        self.create()
        result = self.client.post(self.url + "submit/", {"revision": 1}, format="json")
        self.assertEqual(result.status_code, 201, result.data)
        self.idea = "/api/v1/ideas/%s/" % result.data["idea_id"]
        self.edit = self.idea + "versions/1/"

    def test_private_and_idempotent(self):
        self.create()
        again = self.client.post(self.root, {**self.body, "title": "다른 값"}, format="json")
        self.assertEqual(again.status_code, 200)
        self.assertEqual(again.data["title"], "테스트")
        self.assertEqual(set(self.client.get(self.root).data["results"][0]),
                         {"id", "title", "revision", "updated_at"})
        self.client.force_authenticate(get_user_model().objects.create_user(username="other"))
        self.assertEqual(self.client.get(self.root).data["count"], 0)
        self.assertEqual(self.client.get(self.url).status_code, 403)
        self.assertEqual(self.client.post(self.url+"submit/", {"revision": 1}).status_code, 403)
        self.assertEqual(self.client.delete(self.url+"?revision=1").status_code, 403)
        self.client.force_authenticate(None)
        self.assertEqual(self.client.get(self.root).status_code, 401)

    def test_conflicts_and_failed_submit(self):
        self.create()
        body = {"revision": 1, "inputs": {"solution_summary": "수정"}}
        self.assertEqual(self.client.patch(self.url, body, format="json").data["revision"], 2)
        stale = self.client.patch(self.url, body, format="json")
        self.assertEqual(stale.status_code, 409)
        self.assertEqual(stale.data["error"]["details"]["current_revision"], 2)
        self.assertEqual(self.client.delete(self.url+"?revision=1").status_code, 409)
        self.assertEqual(self.client.post(self.url+"submit/", {"revision": 2}, format="json").status_code, 400)
        self.assertTrue(IdeaDraft.objects.exists())
        self.assertEqual(self.client.delete(self.url+"?revision=2").status_code, 204)
        self.assertEqual(self.client.patch(self.url, body, format="json").status_code, 404)

    def test_transfer_and_replay(self):
        self.submit()
        self.assertFalse(IdeaDraft.objects.exists())
        retry = self.client.post(self.url+"submit/", {"revision": 1}, format="json")
        self.assertEqual(retry.status_code, 200)
        self.assertEqual(IdeaVersion.objects.count(), 1)
        self.assertEqual(self.client.post(self.root, self.body, format="json").status_code, 409)
        version = self.client.get(self.idea).data["versions"][0]
        self.assertEqual(version["conversation"], self.body["conversation"])
        self.assertEqual(version["applicant_context"]["startup_stage"], "EARLY")
        self.assertNotIn("conversation", self.client.get("/api/v1/ideas/").data[0]["current_version"])

    def test_edit_only_before_execution(self):
        self.submit()
        v = IdeaVersion.objects.get()
        result = self.client.patch(self.edit, {"revision": 1, "target_customer": "새 고객"}, format="json")
        self.assertEqual(result.status_code, 200, result.data)
        self.assertEqual(result.data["revision"], 2)
        with self.assertRaises(Conflict):
            save_derived(v, ["structured_keywords"])
        for action in ("structure/", "analyze/"):
            self.assertEqual(self.client.post(self.idea+action, {"revision": 1}).status_code, 409)
        v.refresh_from_db()
        self.assertIsNone(v.analysis_started_at)
        with patch("analyses.views.run_idea_analysis", side_effect=RuntimeError("failed")):
            with self.assertRaises(RuntimeError):
                self.client.post(self.idea+"analyze/", {"revision": 2})
        locked = self.client.patch(self.edit, {"revision": 2, "target_customer": "다른 고객"}, format="json")
        self.assertEqual(locked.status_code, 409)
        self.assertEqual(locked.data["error"]["code"], "ANALYSIS_STARTED")
        self.assertEqual(self.client.delete(self.idea).status_code, 204)

    def test_only_explicit_values_and_no_contact_in_prompt(self):
        with patch("ideas.services.chat_json") as chat:
            chat.return_value = {"inputs": {"target_customer": "판매자", "revenue_model": "구독",
                                            "title": "도우미", "email": "fake"}, "summary": "안내",
                                 "questions": {"target_customer": "이 도우미가 필요한 판매자는 누구인가요?"},
                                 "examples": {"title": "판매자 도우미",
                                              "target_customer": "연락처: test@example.org",
                                              "core_technology": "자동화된 테스트 시스템",
                                              "revenue_model": "월 구독료를 내요",
                                              "unexpected": "가짜 항목"}}
            response = self.client.post("/api/v1/ideas/draft-questions/", {
                "solution_summary": "판매자 도우미 010-1234-5678 test@example.org", "extract": True
            }, format="json")
            self.assertEqual(response.data["inputs"], {"target_customer": "판매자"})
            self.assertEqual(response.data["examples"], {"title": "판매자 도우미"})
            self.assertEqual(response.data["questions"]["target_customer"], "이 도우미가 필요한 판매자는 누구인가요?")
            self.assertNotIn("010-1234-5678", chat.call_args.args[1])
            self.assertNotIn("test@example.org", chat.call_args.args[1])

    def test_description_is_not_automatically_used_as_idea_name(self):
        text = "결정을 대신 내려주는 서비스"
        with patch("ideas.services.chat_json", return_value={
            "inputs": {"title": text}, "questions": {"target_customer": "이 서비스 이름을 무엇으로 정할까요?"},
        }):
            response = self.client.post("/api/v1/ideas/draft-questions/", {
                "solution_summary": text, "extract": True,
            }, format="json")
        self.assertEqual(response.status_code, 200)
        self.assertNotIn("title", response.data["inputs"])
        self.assertNotIn("target_customer", response.data["questions"])

    def test_explicitly_named_service_can_reuse_its_name(self):
        for text in ["서비스 이름은 장바구니 도우미예요. 구매할 물건을 정리해요.",
                     "장바구니 도우미라는 앱으로 구매할 물건을 정리해요."]:
            with patch("ideas.services.chat_json", return_value={"inputs": {"title": "장바구니 도우미"}}):
                response = self.client.post("/api/v1/ideas/draft-questions/", {
                    "solution_summary": text, "extract": True,
                }, format="json")
            self.assertEqual(response.data["inputs"]["title"], "장바구니 도우미")

    def test_title_rejects_stale_edit_and_versions_are_private(self):
        self.submit()
        result = self.client.patch(self.idea, {"revision": 1, "title": "제목 변경"}, format="json")
        self.assertEqual(result.data["versions"][0]["revision"], 2)
        old = self.client.patch(self.edit, {"revision": 1, "solution_summary": "덮어쓰기"}, format="json")
        self.assertEqual(old.status_code, 409)
        self.client.force_authenticate(get_user_model().objects.create_user(username="other"))
        self.assertEqual(self.client.patch(self.edit, {"revision": 2, "has_mvp": False}, format="json").status_code, 403)
        self.assertEqual(self.client.get(self.idea).status_code, 403)
        self.assertEqual(self.client.post(self.url+"submit/", {"revision": 1}, format="json").status_code, 404)

    def test_offline_analysis_locks_body_and_keeps_private_messages_out_of_handoff(self):
        self.submit()
        params = {"version_no": 1, "revision": 1}
        with patch("analyses.services.structurer.chat_json", return_value=None):
            structure = self.client.post(self.idea+"structure/", params, format="json")
        self.assertEqual(structure.status_code, 200)
        offline = partial(run_idea_analysis, use_live_embedding=False,
                          use_external_apis=False, use_ai_comparison=False)
        with patch("analyses.views.run_idea_analysis", side_effect=offline), patch("analyses.services.report_builder.chat_json", return_value=None):
            analysis = self.client.post(self.idea+"analyze/", params, format="json")
        self.assertEqual(analysis.status_code, 201, analysis.data)
        self.assertEqual(analysis.data["status"], "COMPLETED")
        version = IdeaVersion.objects.get()
        self.assertNotIn("원문", str(version.reports.get().track_a_handoff))
        self.assertIsNotNone(version.analysis_started_at)
        latest = self.client.get(self.idea).data["versions"][0]
        self.assertEqual(latest["last_analysis_status"], "COMPLETED")
        self.assertEqual(latest["latest_report_id"], analysis.data["report_id"])
