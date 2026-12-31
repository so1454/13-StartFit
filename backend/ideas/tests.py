from types import SimpleNamespace
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.test import TestCase
from rest_framework.test import APIClient

from analyses.models import AnalysisReport, SimilarCompanyMatch
from datasets.models import StartupCompany
from ideas.models import IdeaVersion, StartupIdea

User = get_user_model()


def make_report(version, score, *, final=True):
    return AnalysisReport.objects.create(
        idea_version=version, overall_score=score,
        status="COMPLETED" if final else "TRACK_A_COMPLETED",
        track_b_status="COMPLETED" if final else "NOT_STARTED",
        track_a_handoff={
            "schema_version": "1.1",
            "idea": {
                "title": version.idea.title,
                "has_mvp": version.has_mvp,
                "has_funding_need": version.has_funding_need,
                "search_queries": {"patent_queries": [], "trend_queries": []},
            },
        },
    )


class IdeaCrudVersionCompareTests(TestCase):
    def test_risk_transitions_require_explicit_resolution(self):
        from ideas.services import _risk_changes
        for old, new, expected in [
            ("HIGH", "MEDIUM", "IMPROVED"), ("HIGH", "NEEDS_REVIEW", "NEEDS_REVIEW"),
            ("HIGH", None, "NEEDS_REVIEW"), ("HIGH", "NO_GAP_FOUND", "RESOLVED"),
            ("LOW", "LOW", "UNCHANGED"), ("MEDIUM", "HIGH", "WORSENED"),
            ("NEEDS_REVIEW", "NO_GAP_FOUND", "NEEDS_REVIEW"),
        ]:
            with self.subTest(old=old, new=new):
                rows = _risk_changes({"FUNDING_GAP": old}, {"FUNDING_GAP": new} if new else {})
                self.assertEqual(rows[0]["change"], expected)

    def setUp(self):
        cache.clear()
        self.client = APIClient()
        self.owner = User.objects.create_user(username="owner1", password="Password!123")
        self.other = User.objects.create_user(username="other1", password="Password!123")

    def test_draft_questions_are_private_validated_and_do_not_create_ideas(self):
        url = "/api/v1/ideas/draft-questions/"
        payload = {"solution_summary": "온라인 판매자의 문의를 분류하는 서비스"}
        self.assertEqual(self.client.post(url, payload, format="json").status_code, 401)
        self.client.force_authenticate(user=self.owner)
        with patch("ideas.services.chat_json") as chat:
            self.assertEqual(self.client.post(url, {"solution_summary": " "}, format="json").status_code, 400)
            chat.assert_not_called()
            question = "어떤 판매자부터 도울까요?"
            chat.return_value = {"target_customer": question, "core_technology": 42,
                                 "problem_statement": "https://example.com?", "has_mvp": "보유 중인가요?"}
            response = self.client.post(url, payload, format="json")
            self.assertEqual(response.json(), {"questions": {"target_customer": question}})
            self.assertNotIn(self.owner.username, chat.call_args.args[1])
            chat.return_value = None
            self.assertEqual(self.client.post(url, payload, format="json").json(), {"questions": {}})
        self.assertFalse(StartupIdea.objects.exists())

    def test_evidence_types_are_checked_before_analysis(self):
        self.client.force_authenticate(user=self.owner)
        data = {"title": "검증", "problem_statement": "문제", "solution_summary": "해결",
                "target_customer": "고객", "preparation_stage": "IDEA", "has_funding_need": False}
        for key, value in (("funding.expected_cost", -1), ("funding.available_budget", True),
                           ("technical_validation.tested", "no"), ("market_validation.price_is_core", 1),
                           ("market_validation.remaining_gap", "INVALID"), ("program_opt_in", "yes")):
            with self.subTest(key=key):
                data["supplemental_inputs"] = {"responses": {key: {"answer_status": "ANSWERED", "value": value}}}
                self.assertEqual(self.client.post("/api/v1/ideas/", data, format="json").status_code, 400)
        self.assertFalse(StartupIdea.objects.filter(user=self.owner).exists())

    def test_version_answer_history(self):
        self.client.force_authenticate(user=self.owner)
        data = {"problem_statement": "문제", "solution_summary": "해결", "target_customer": "고객",
                "preparation_stage": "IDEA", "has_funding_need": False}
        context = {"team_size": 2, "business_region": "광주", "founded_on": "2025-01-01"}
        answers = {"responses": {
            "has_funding_need": {"answer_status": "UNKNOWN", "selected_option": "COST_NOT_ESTIMATED", "value": None},
            "funding.available_budget": {"answer_status": "ANSWERED", "value": 0},
            "test": {"answer_status": "NONE", "value": None},
            "has_mvp": {"answer_status": "UNANSWERED", "value": None},
        }}
        created = self.client.post("/api/v1/ideas/", {
            **data, "title": "초안", "has_mvp": None, "has_funding_need": None, "applicant_context": context,
            "supplemental_inputs": answers,
        }, format="json")
        self.assertEqual(created.status_code, 201, created.content)
        url = f"/api/v1/ideas/{created.json()['id']}/"
        stage = self.owner.startup_stage
        self.owner.startup_stage = "GROWTH"
        self.owner.save()
        second = self.client.post(url + "versions/", {**data, "has_mvp": False,
            "supplemental_inputs": {"responses": {"funding.available_budget": {"answer_status": "UNKNOWN"}}},
        }, format="json")
        self.assertEqual(second.status_code, 201, second.content)
        self.assertIs(second.json()["has_mvp"], False)
        self.assertEqual(second.json()["applicant_context"]["startup_stage"], "GROWTH")
        self.assertEqual(second.json()["supplemental_inputs"]["responses"]["funding.available_budget"]["answer_status"], "UNKNOWN")
        old = self.client.get(url).json()["versions"][0]
        self.assertIsNone(old["has_mvp"])
        self.assertIsNone(old["has_funding_need"])
        self.assertEqual(old["applicant_context"], {**context, "startup_stage": stage})
        self.assertEqual(old["supplemental_inputs"], answers)
        self.assertEqual(self.client.patch(url, {"supplemental_inputs": {}}, format="json").status_code, 400)
        for invalid in [{"has_mvp": True, "supplemental_inputs": answers},
                        {"supplemental_inputs": {"responses": {"cost": {"answer_status": "INVALID"}}}},
                        {"applicant_context": {"team_size": 0}},
                        {"supplemental_inputs": {"responses": {"funding.estimated_cost": {
                            "answer_status": "ANSWERED", "value": -1,
                        }}}}]:
            response = self.client.post(url + "versions/", {**data, **invalid}, format="json")
            self.assertEqual(response.status_code, 400)

    def test_funding_requires_a_choice_and_preserves_unknown(self):
        self.client.force_authenticate(user=self.owner)
        url = "/api/v1/ideas/"
        data = {
            "title": "자금 질문", "problem_statement": "문제", "solution_summary": "해결",
            "target_customer": "고객", "preparation_stage": "IDEA",
        }
        for extra in ({}, {"has_funding_need": None}):
            response = self.client.post(url, {**data, **extra}, format="json")
            self.assertEqual(response.status_code, 400)
            self.assertIn("has_funding_need", response.json()["error"]["details"])
        for answer in (
            {"answer_status": "UNANSWERED"},
            {"answer_status": "NONE"},
            {"answer_status": "UNKNOWN"},
            {"answer_status": "ANSWERED", "value": False, "selected_option": "COST_NOT_ESTIMATED"},
        ):
            data["supplemental_inputs"] = {"responses": {"has_funding_need": answer}}
            response = self.client.post(url, data, format="json")
            self.assertEqual(response.status_code, 400)
            self.assertIn("has_funding_need", response.json()["error"]["details"])
        self.assertFalse(StartupIdea.objects.exists())
        choice = {"answer_status": "UNKNOWN", "selected_option": "COST_NOT_ESTIMATED", "value": None}
        data["supplemental_inputs"] = {"responses": {"has_funding_need": choice}}
        created = self.client.post(url, data, format="json")
        self.assertEqual(created.status_code, 201, created.content)
        version = created.json()["current_version"]
        self.assertIsNone(version["has_funding_need"])
        self.assertIsNone(version["has_mvp"])
        self.assertEqual(version["supplemental_inputs"]["responses"]["has_funding_need"], choice)
        versions = f"{url}{created.json()['id']}/versions/"
        data.pop("title")
        data["supplemental_inputs"]["responses"]["has_funding_need"] = {"answer_status": "UNANSWERED"}
        self.assertEqual(self.client.post(versions, data, format="json").status_code, 400)
        self.assertEqual(IdeaVersion.objects.count(), 1)

    def test_stage_mvp_conflicts_and_optional_mvp(self):
        self.client.force_authenticate(user=self.owner)
        data = {
            "problem_statement": "문제", "solution_summary": "해결",
            "target_customer": "고객", "has_funding_need": False,
        }
        idea = StartupIdea.objects.create(user=self.owner, title="기존")
        IdeaVersion.objects.create(idea=idea, version_no=1)
        url = f"/api/v1/ideas/{idea.pk}/versions/"
        for stage, mvp in (("IDEA", True), ("MVP", False)):
            body = {**data, "preparation_stage": stage, "has_mvp": mvp}
            response = self.client.post("/api/v1/ideas/", {**body, "title": "초안"}, format="json")
            self.assertEqual(response.status_code, 400)
            self.assertIn("has_mvp", response.json()["error"]["details"])
            body.pop("has_mvp")
            answer = {"answer_status": "ANSWERED", "value": True} if mvp else {"answer_status": "NONE"}
            body["supplemental_inputs"] = {"responses": {"has_mvp": answer}}
            response = self.client.post(url, body, format="json")
            self.assertEqual(response.status_code, 400)
            self.assertIn("has_mvp", response.json()["error"]["details"])
        self.assertEqual(idea.versions.count(), 1)
        for mvp in (None, True):
            response = self.client.post(url, {**data, "preparation_stage": "MVP", "has_mvp": mvp}, format="json")
            self.assertEqual(response.status_code, 201, response.content)
            self.assertIs(response.json()["has_mvp"], mvp)
            self.assertIs(response.json()["has_funding_need"], False)

    def test_stored_conflicts_block_ai_before_quota(self):
        self.client.force_authenticate(user=self.owner)
        idea = StartupIdea.objects.create(user=self.owner, title="이전 입력")
        version = IdeaVersion.objects.create(idea=idea, has_mvp=True, has_funding_need=True)
        with patch("rest_framework.throttling.ScopedRateThrottle.allow_request", return_value=False) as quota, \
                patch("analyses.views.run_idea_analysis") as analyze, \
                patch("analyses.views.structure_idea_version") as structure:
            for field in ("has_mvp", "has_funding_need"):
                if field == "has_funding_need":
                    version.has_mvp = None
                    version.has_funding_need = None
                    version.save()
                for action in ("structure", "analyze"):
                    body = {"force_refresh": True} if action == "analyze" else {}
                    response = self.client.post(f"/api/v1/ideas/{idea.pk}/{action}/", body, format="json")
                    self.assertEqual(response.status_code, 400)
                    self.assertIn(field, response.json()["error"]["details"])
            quota.assert_not_called()
            analyze.assert_not_called()
            structure.assert_not_called()

    def test_partial_failed_missing_and_zero_risks(self):
        self.client.force_authenticate(user=self.owner)
        idea = StartupIdea.objects.create(user=self.owner, title="test", latest_version_no=2)
        versions = [IdeaVersion.objects.create(idea=idea, version_no=i) for i in (1, 2)]
        reports = [make_report(v, 42, final=False) for v in versions]
        url = f"/api/v1/ideas/{idea.pk}/compare/"
        with patch("ideas.services.chat_json", return_value=None) as chat:
            for status in ("NOT_STARTED", "FAILED"):
                reports[1].track_b_status = status
                reports[1].save()
                result = self.client.get(url).json()
                self.assertFalse(result["comparison_available"])
                self.assertIsNone(result["target_version"]["high_risk_count"])
                self.assertIsNone(result["score_delta"])
            chat.assert_not_called()
            for report in reports:
                report.status = report.track_b_status = "COMPLETED"
                report.overall_score = None
                report.save()
            result = self.client.get(url).json()
            self.assertTrue(result["comparison_available"])
            self.assertIsNone(result["target_version"]["high_risk_count"])
            with patch.object(AnalysisReport, "risk_gaps", create=True) as relation:
                relation.all.return_value = []
                result = self.client.get(url).json()
                self.assertEqual(result["target_version"]["high_risk_count"], 0)
                self.assertIsNone(result["score_delta"])

    def test_idea_crud_ownership_and_versions(self):
        # Unauthenticated -> 401
        self.assertEqual(self.client.get("/api/v1/ideas/").status_code, 401)

        self.client.force_authenticate(user=self.owner)
        create_res = self.client.post(
            "/api/v1/ideas/",
            {
                "title": "AI 리뷰 분석 SaaS",
                "problem_statement": "셀러가 리뷰를 수작업으로 집계한다.",
                "solution_summary": "리뷰 감성분석과 CS 초안을 생성한다.",
                "target_customer": "국내 중소 이커머스 셀러",
                "core_technology": "LLM 기반 리뷰 분류",
                "revenue_model": "월간 구독",
                "preparation_stage": "IDEA",
                "has_funding_need": True,
                "has_mvp": False,
            },
            format="json",
        )
        self.assertEqual(create_res.status_code, 201)
        idea_id = create_res.json()["id"]
        self.assertEqual(create_res.json()["latest_version_no"], 1)
        self.assertEqual(create_res.json()["current_version"]["version_no"], 1)

        # List shows only owner's ideas
        list_res = self.client.get("/api/v1/ideas/")
        self.assertEqual(list_res.status_code, 200)
        self.assertEqual(len(list_res.json()), 1)

        # Other user cannot see in list and gets 403 on detail/patch/delete/version/compare
        self.client.force_authenticate(user=self.other)
        self.assertEqual(len(self.client.get("/api/v1/ideas/").json()), 0)
        self.assertEqual(self.client.get(f"/api/v1/ideas/{idea_id}/").status_code, 403)
        self.assertEqual(
            self.client.patch(f"/api/v1/ideas/{idea_id}/", {"title": "탈취"}, format="json").status_code,
            403,
        )
        self.assertEqual(self.client.delete(f"/api/v1/ideas/{idea_id}/").status_code, 403)

        # Owner cannot overwrite version body fields via PATCH -> must use POST /versions/
        self.client.force_authenticate(user=self.owner)
        reject_patch = self.client.patch(
            f"/api/v1/ideas/{idea_id}/",
            {"target_customer": "잘못된 직접 덮어쓰기"},
            format="json",
        )
        self.assertEqual(reject_patch.status_code, 400)

        # Owner updates title & creates v2
        patch_res = self.client.patch(
            f"/api/v1/ideas/{idea_id}/",
            {"title": "AI 리뷰·CS 자동화 SaaS"},
            format="json",
        )
        self.assertEqual(patch_res.status_code, 200)
        self.assertEqual(patch_res.json()["title"], "AI 리뷰·CS 자동화 SaaS")

        # Cannot compare with only 1 version -> 400
        self.assertEqual(self.client.get(f"/api/v1/ideas/{idea_id}/compare/").status_code, 400)

        v2_res = self.client.post(
            f"/api/v1/ideas/{idea_id}/versions/",
            {
                "problem_statement": "셀러가 리뷰와 CS 문의를 여러 채널에서 수작업 처리한다.",
                "solution_summary": "스마트스토어 연동 리뷰 분석 + CS 자동응답 프로토타입 제공",
                "target_customer": "국내 중소 이커머스 셀러",
                "core_technology": "RAG + 파인튜닝 리뷰 분류 모델",
                "revenue_model": "월간 구독",
                "preparation_stage": "PROTOTYPE",
                "has_funding_need": True,
                "has_mvp": True,
            },
            format="json",
        )
        self.assertEqual(v2_res.status_code, 201)
        self.assertEqual(v2_res.json()["version_no"], 2)

        detail_res = self.client.get(f"/api/v1/ideas/{idea_id}/")
        self.assertEqual(detail_res.status_code, 200)
        self.assertEqual(detail_res.json()["latest_version_no"], 2)
        self.assertEqual(len(detail_res.json()["versions"]), 2)

        # Compare AI-05 mocked and fallback
        v1 = IdeaVersion.objects.get(idea_id=idea_id, version_no=1)
        v2 = IdeaVersion.objects.get(idea_id=idea_id, version_no=2)
        make_report(v1, 62)
        make_report(v2, 78)

        with patch(
            "ideas.services.chat_json",
            return_value={
                "ai_diff_summary": "MVP 확보 및 RAG 기술 구체화로 점수가 16점 개선되었습니다.",
                "next_focus": "베타 셀러 5곳 유료 전환 테스트를 진행하세요.",
            },
        ):
            cmp_res = self.client.get(f"/api/v1/ideas/{idea_id}/compare/?base=1&target=2")
        self.assertEqual(cmp_res.status_code, 200)
        cmp_body = cmp_res.json()
        self.assertTrue(cmp_body["comparison_available"])
        self.assertFalse(cmp_body["is_fallback"])
        self.assertEqual(cmp_body["score_delta"], 16)
        self.assertIn("high_risk_count", cmp_body["base_version"])
        self.assertIn("high_risk_count", cmp_body["target_version"])
        self.assertEqual(cmp_body["resolved_risks"], [])
        self.assertEqual(cmp_body["remaining_risks"], [])
        self.assertIn("MVP 확보", cmp_body["ai_diff_summary"])
        changed_names = {item["field"] for item in cmp_body["changed_fields"]}
        self.assertIn("has_mvp", changed_names)
        self.assertIn("preparation_stage", changed_names)

        # Fallback compare when GMS unavailable
        with patch("ideas.services.chat_json", return_value=None):
            cmp_fb = self.client.get(f"/api/v1/ideas/{idea_id}/compare/")
        self.assertEqual(cmp_fb.status_code, 200)
        self.assertTrue(cmp_fb.json()["is_fallback"])
        self.assertEqual(cmp_fb.json()["score_delta"], 16)

        # Invalid compare queries -> 400 / 404
        self.assertEqual(self.client.get(f"/api/v1/ideas/{idea_id}/compare/?base=1&target=1").status_code, 400)
        self.assertEqual(self.client.get(f"/api/v1/ideas/{idea_id}/compare/?base=1&target=99").status_code, 404)

        # Delete idea -> 204
        self.assertEqual(self.client.delete(f"/api/v1/ideas/{idea_id}/").status_code, 204)
        self.assertFalse(StartupIdea.objects.filter(pk=idea_id).exists())

    def test_compare_without_both_reports_only_returns_input_changes(self):
        self.client.force_authenticate(user=self.owner)
        idea = StartupIdea.objects.create(user=self.owner, title="테스트", latest_version_no=2)
        v1 = IdeaVersion.objects.create(idea=idea, version_no=1, solution_summary="초안")
        IdeaVersion.objects.create(idea=idea, version_no=2, solution_summary="수정안")
        url = f"/api/v1/ideas/{idea.pk}/compare/"
        with patch("ideas.services.chat_json") as chat, patch(
            "rest_framework.throttling.ScopedRateThrottle.allow_request", return_value=False
        ), patch("ideas.services._extract_high_risks", return_value=["FUNDING_GAP"]):
            empty = self.client.get(url).json()
            self.assertFalse(empty["comparison_available"])
            self.assertIn("v1, v2", empty["next_focus"])
            report = make_report(v1, 62)
            company = StartupCompany.objects.create(
                source_name="YC_OSS", external_id="demo", company_name="Demo"
            )
            SimilarCompanyMatch.objects.create(
                report=report, company=company, rank_order=1, similarity_score=0.9
            )
            for base, target in [(1, 2), (2, 1)]:
                response = self.client.get(url, {"base": base, "target": target})
                self.assertEqual(response.status_code, 200)
                body = response.json()
                self.assertFalse(body["comparison_available"])
                self.assertEqual(body["changed_fields"][0]["field"], "solution_summary")
                self.assertIsNone(body["score_delta"])
                missing = body["target_version" if target == 2 else "base_version"]
                self.assertIsNone(missing["high_risk_count"])
                self.assertIsNone(missing["similar_company_count"])
                self.assertIn("v2", body["next_focus"])
                for key in ("added_companies", "removed_companies", "resolved_risks", "remaining_risks"):
                    self.assertEqual(body[key], [])
            chat.assert_not_called()

    def test_compare_tracks_risks_by_risk_type_even_when_titles_change(self):
        from ideas.services import compare_idea_versions

        idea = StartupIdea.objects.create(user=self.owner, title="리스크 비교 아이디어", latest_version_no=2)
        v1 = IdeaVersion.objects.create(
            idea=idea,
            version_no=1,
            problem_statement="문제1",
            solution_summary="솔루션1",
            target_customer="고객1",
        )
        v2 = IdeaVersion.objects.create(
            idea=idea,
            version_no=2,
            problem_statement="문제1",
            solution_summary="솔루션2",
            target_customer="고객1",
            has_mvp=True,
        )
        r1 = make_report(v1, 60)
        r2 = make_report(v2, 80)

        r2.track_b_result = {"risk_assessments": [
            {"risk_type": "TECH_VALIDATION_GAP", "status": "NO_GAP_FOUND"}
        ]}
        r2.save(update_fields=["track_b_result"])
        v1_risks = [
            SimpleNamespace(pk=1, risk_type="FUNDING_GAP", severity="HIGH", title="초기 자금 부족"),
            SimpleNamespace(pk=2, risk_type="TECH_VALIDATION_GAP", severity="HIGH", title="MVP 미검증"),
            SimpleNamespace(pk=3, risk_type="MARKET_VALIDATION_GAP", severity="LOW", title="시장 검증 보완"),
        ]
        v2_risks = [
            SimpleNamespace(pk=4, risk_type="FUNDING_GAP", severity="HIGH", title="사업 운영 자금 부족"),
        ]

        class _FakeRel:
            def __init__(self, items):
                self._items = items

            def all(self):
                return self._items

        def fake_risk_gaps(report_self):
            return _FakeRel(v1_risks if report_self.pk == r1.pk else v2_risks)

        with patch.object(AnalysisReport, "risk_gaps", property(fake_risk_gaps), create=True), patch(
            "ideas.services.chat_json", return_value=None
        ):
            cmp_data = compare_idea_versions(idea, v1, v2, use_ai=False)

        self.assertEqual(cmp_data["base_version"]["high_risk_count"], 2)
        self.assertEqual(cmp_data["target_version"]["high_risk_count"], 1)
        self.assertEqual(cmp_data["resolved_risks"], ["TECH_VALIDATION_GAP"])
        self.assertEqual(cmp_data["remaining_risks"], ["FUNDING_GAP"])
        for status, severity, expected in [
            ("CONFIRMED_GAP", "MEDIUM", "IMPROVED"), ("NEEDS_REVIEW", None, "NEEDS_REVIEW"),
        ]:
            r2.track_b_result = {"risk_assessments": [
                {"risk_type": "TECH_VALIDATION_GAP", "status": status, "severity": severity}
            ]}
            r2.save(update_fields=["track_b_result"])
            with patch.object(AnalysisReport, "risk_gaps", property(fake_risk_gaps), create=True):
                result = compare_idea_versions(idea, v1, v2, use_ai=False)
            self.assertEqual(result["resolved_risks"], [])
            self.assertEqual({r["risk_type"]: r["change"] for r in result["risk_changes"]}["TECH_VALIDATION_GAP"], expected)
