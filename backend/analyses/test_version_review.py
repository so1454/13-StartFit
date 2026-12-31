from django.contrib.auth import get_user_model
from django.test import TestCase
from rest_framework.test import APIClient

from analyses.models import AnalysisReport
from analyses.services.version_review import (
    MAX_VISIBLE_VERSIONS,
    build_cumulative_version_review,
    build_version_review,
    find_previous_completed_report,
    resolve_version_review,
)
from ideas.models import IdeaVersion, StartupIdea

User = get_user_model()


def _create_report(
    idea,
    version_no,
    *,
    scores=None,
    overall=None,
    responses=None,
    idea_overrides=None,
    status=AnalysisReport.Status.COMPLETED,
    track_b_status=AnalysisReport.TrackBStatus.COMPLETED,
    risk_assessments=None,
    market_tech_analysis=None,
    create_version=True,
):
    overrides = idea_overrides or {}
    if create_version:
        version = IdeaVersion.objects.create(
            idea=idea,
            version_no=version_no,
            problem_statement=overrides.get("problem_statement", "예약과 재고 확인이 번거롭습니다."),
            solution_summary=overrides.get("solution_summary", "실시간 마감 할인 알림을 제공합니다."),
            target_customer=overrides.get("target_customer", "동네 카페와 인근 주민"),
            core_technology=overrides.get("core_technology", "위치 기반 알림"),
            revenue_model=overrides.get("revenue_model", "주문당 수수료"),
            preparation_stage=overrides.get("preparation_stage", "PROTOTYPE"),
            has_mvp=overrides.get("has_mvp", False),
            has_funding_need=overrides.get("has_funding_need", True),
            supplemental_inputs={"responses": responses or {}},
        )
    else:
        version = IdeaVersion.objects.get(idea=idea, version_no=version_no)

    idea_snapshot = {
        "title": idea.title,
        "problem_statement": overrides.get("problem_statement", version.problem_statement),
        "solution_summary": overrides.get("solution_summary", version.solution_summary),
        "target_customer": overrides.get("target_customer", version.target_customer),
        "core_technology": overrides.get("core_technology", version.core_technology),
        "revenue_model": overrides.get("revenue_model", version.revenue_model),
        "preparation_stage": overrides.get("preparation_stage", version.preparation_stage),
        "has_mvp": overrides.get("has_mvp", version.has_mvp),
        "has_funding_need": overrides.get("has_funding_need", version.has_funding_need),
    }

    return AnalysisReport.objects.create(
        idea_version=version,
        status=status,
        track_b_status=track_b_status,
        overall_score=overall,
        score_breakdown=scores if scores is not None else {},
        market_tech_analysis=market_tech_analysis or {},
        track_a_handoff={"idea": idea_snapshot, "sources": {}},
        track_b_result={
            "input_snapshot": {"responses": responses or {}},
            "risk_assessments": risk_assessments or [],
        },
    )


class VersionReviewServiceTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(username="vr_user", password="password123!")
        self.idea = StartupIdea.objects.create(user=self.user, title="마감 할인 서비스", latest_version_no=1)
        self.client = APIClient()
        self.client.force_authenticate(user=self.user)

    def test_v1_has_no_version_review(self):
        r1 = _create_report(
            self.idea,
            1,
            scores={
                "market": 50,
                "differentiation": 50,
                "tech_readiness": 50,
                "business_model": 50,
                "execution_readiness": 75,
            },
            overall=55,
        )
        self.assertIsNone(find_previous_completed_report(r1))
        self.assertIsNone(resolve_version_review(r1))

        res = self.client.get(f"/api/v1/reports/{r1.pk}/")
        self.assertEqual(res.status_code, 200)
        self.assertIsNone(res.data["version_review"])

    def test_v1_to_v2_matches_weighted_deltas_and_input_changes(self):
        r1 = _create_report(
            self.idea,
            1,
            scores={
                "market": 50,
                "differentiation": 50,
                "tech_readiness": 50,
                "business_model": 50,
                "execution_readiness": 75,
            },
            overall=55,
            idea_overrides={"has_mvp": False},
            responses={
                "has_mvp": {"answer_status": "ANSWERED", "value": False},
                "technical_validation.tested": {"answer_status": "ANSWERED", "value": True},
                "technical_validation.remaining_gap": {"answer_status": "ANSWERED", "value": "CORE_UNTESTED"},
                "market_validation.price_is_core": {"answer_status": "ANSWERED", "value": True},
                "market_validation.price_validated": {"answer_status": "ANSWERED", "value": False},
            },
            risk_assessments=[{"risk_type": "FUNDING_GAP", "status": "NO_GAP_FOUND", "metrics": {}}],
        )
        r2 = _create_report(
            self.idea,
            2,
            scores={
                "market": 50,
                "differentiation": 50,
                "tech_readiness": 75,
                "business_model": 50,
                "execution_readiness": 100,
            },
            overall=64,
            idea_overrides={"has_mvp": True},
            responses={
                "has_mvp": {"answer_status": "ANSWERED", "value": True},
                "technical_validation.tested": {"answer_status": "ANSWERED", "value": True},
                "technical_validation.remaining_gap": {"answer_status": "ANSWERED", "value": "LIMITED_CHECKS"},
                "market_validation.price_is_core": {"answer_status": "ANSWERED", "value": True},
                "market_validation.price_validated": {"answer_status": "ANSWERED", "value": False},
            },
            risk_assessments=[{"risk_type": "FUNDING_GAP", "status": "NO_GAP_FOUND", "metrics": {}}],
        )

        review = build_version_review(r2, r1)
        self.assertEqual(review["prev_version_no"], 1)
        self.assertEqual(review["curr_version_no"], 2)
        self.assertEqual(review["overall"]["prev_score"], 55)
        self.assertEqual(review["overall"]["curr_score"], 64)
        self.assertEqual(review["overall"]["score_delta"], 9)
        self.assertEqual(review["overall"]["weighted_delta"], 8.75)
        self.assertEqual(review["overall"]["status"], "UP")
        self.assertEqual(len(review["versions"]), 2)
        self.assertIn("55점에서 64점", review["headline"])

        # Top 2 contributors by abs(weighted_delta): execution_readiness (+5.0) & tech_readiness (+3.75)
        self.assertEqual([c["key"] for c in review["contributions"]], ["execution_readiness", "tech_readiness"])
        self.assertEqual(review["contributions"][0]["weighted_delta"], 5)
        self.assertEqual(review["contributions"][1]["weighted_delta"], 3.75)
        self.assertEqual(review["other_changed_count"], 0)

        # Changed inputs + unchanged unverified price_validation
        by_key = {row["key"]: row for row in review["input_changes"]}
        self.assertEqual(by_key["has_mvp"]["before"], "미보유")
        self.assertEqual(by_key["has_mvp"]["after"], "시제품 보유")
        self.assertEqual(by_key["has_mvp"]["values"], ["미보유", "시제품 보유"])
        self.assertTrue(by_key["has_mvp"]["changed"])
        self.assertEqual(by_key["technical_validation"]["before"], "필수 시험 필요")
        self.assertEqual(by_key["technical_validation"]["after"], "기본 시험 완료, 제한적 점검만 남음")
        self.assertTrue(by_key["technical_validation"]["changed"])
        self.assertEqual(by_key["price_validation"]["before"], "미검증")
        self.assertEqual(by_key["price_validation"]["after"], "미검증")
        self.assertFalse(by_key["price_validation"]["changed"])

        self.assertIn("가격 반응", review["unchanged_note"]["body"])

        # Detail API computes fallback for legacy saved v2 report
        res = self.client.get(f"/api/v1/reports/{r2.pk}/")
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.data["version_review"]["overall"]["weighted_delta"], 8.75)

    def test_v1_v2_v3_cumulative_trajectory(self):
        _create_report(
            self.idea,
            1,
            scores={"market": 50, "differentiation": 50, "tech_readiness": 50, "business_model": 50, "execution_readiness": 50},
            overall=50,
            idea_overrides={"has_mvp": False},
            responses={"has_mvp": {"answer_status": "ANSWERED", "value": False}},
        )
        r2 = _create_report(
            self.idea,
            2,
            scores={"market": 50, "differentiation": 50, "tech_readiness": 75, "business_model": 50, "execution_readiness": 75},
            overall=59,
            idea_overrides={"has_mvp": True},
            responses={"has_mvp": {"answer_status": "ANSWERED", "value": True}},
        )
        r2.market_tech_analysis = {"version_review": build_cumulative_version_review(r2)}
        r2.save(update_fields=["market_tech_analysis"])

        r3 = _create_report(
            self.idea,
            3,
            scores={"market": 75, "differentiation": 50, "tech_readiness": 75, "business_model": 100, "execution_readiness": 75},
            overall=73,
            idea_overrides={"has_mvp": True},
            responses={
                "has_mvp": {"answer_status": "ANSWERED", "value": True},
                "market_validation.price_is_core": {"answer_status": "ANSWERED", "value": True},
                "market_validation.price_validated": {"answer_status": "ANSWERED", "value": True},
            },
        )
        review = build_cumulative_version_review(r3)
        self.assertEqual([v["version_no"] for v in review["versions"]], [1, 2, 3])
        self.assertEqual(review["total_version_count"], 3)
        self.assertEqual(review["omitted_count"], 0)
        self.assertEqual(review["prev_version_no"], 1)
        self.assertEqual(review["immediate_prev_version_no"], 2)
        self.assertEqual(review["curr_version_no"], 3)
        # Cumulative v1 -> v3
        self.assertEqual(review["overall"]["prev_score"], 50)
        self.assertEqual(review["overall"]["curr_score"], 73)
        self.assertEqual(review["overall"]["score_delta"], 23)
        self.assertEqual(review["overall"]["immediate_score_delta"], 14)
        self.assertEqual(review["overall"]["weighted_delta"], 22.5)
        self.assertIn("v1에서 v3까지", review["headline"])
        self.assertIn("v1 → v2 → v3", review["subcopy"])

        tech_row = next(r for r in review["scores"] if r["key"] == "tech_readiness")
        self.assertEqual(tech_row["points"], [
            {"version_no": 1, "score": 50},
            {"version_no": 2, "score": 75},
            {"version_no": 3, "score": 75},
        ])
        mvp_row = next(r for r in review["input_changes"] if r["key"] == "has_mvp")
        self.assertEqual(mvp_row["values"], ["미보유", "시제품 보유", "시제품 보유"])

    def test_five_versions_omit_oldest_and_compute_visible_cumulative(self):
        base_scores = [
            (50, 50, 50, 50, 50, 50),
            (50, 50, 75, 50, 50, 54),
            (75, 50, 75, 50, 50, 60),
            (75, 50, 75, 100, 50, 68),
            (75, 50, 75, 100, 100, 78),
        ]
        last_report = None
        for idx, (m, d, t, bm, ex, ov) in enumerate(base_scores, start=1):
            rep = _create_report(
                self.idea,
                idx,
                scores={
                    "market": m,
                    "differentiation": d,
                    "tech_readiness": t,
                    "business_model": bm,
                    "execution_readiness": ex,
                },
                overall=ov,
            )
            vr = build_cumulative_version_review(rep)
            if vr:
                rep.market_tech_analysis = {"version_review": vr}
                rep.save(update_fields=["market_tech_analysis"])
            last_report = rep

        review = resolve_version_review(last_report)
        self.assertEqual(MAX_VISIBLE_VERSIONS, 4)
        self.assertEqual(review["total_version_count"], 5)
        self.assertEqual(review["omitted_count"], 1)
        self.assertEqual(review["omitted_version_nos"], [1])
        self.assertEqual([v["version_no"] for v in review["versions"]], [2, 3, 4, 5])
        self.assertEqual(len(review["history"]), 5)
        # Cumulative delta matches visible window v2 (54) -> v5 (78)
        self.assertEqual(review["overall"]["prev_score"], 54)
        self.assertEqual(review["overall"]["curr_score"], 78)
        self.assertEqual(review["overall"]["score_delta"], 24)
        self.assertEqual(review["overall"]["immediate_score_delta"], 10)
        self.assertEqual(review["overall"]["weighted_delta"], 23.75)
        self.assertIn("앞 1개 버전(v1)을 생략", review["subcopy"])

    def test_deleted_v1_preserved_across_v2_refresh_and_v3(self):
        r1 = _create_report(
            self.idea,
            1,
            scores={"market": 50, "differentiation": 50, "tech_readiness": 50, "business_model": 50, "execution_readiness": 50},
            overall=50,
            idea_overrides={"has_mvp": False},
            responses={"has_mvp": {"answer_status": "ANSWERED", "value": False}},
        )
        r2 = _create_report(
            self.idea,
            2,
            scores={"market": 50, "differentiation": 50, "tech_readiness": 75, "business_model": 50, "execution_readiness": 75},
            overall=59,
            idea_overrides={"has_mvp": True},
            responses={"has_mvp": {"answer_status": "ANSWERED", "value": True}},
        )
        r2.market_tech_analysis = {"version_review": build_cumulative_version_review(r2)}
        r2.save(update_fields=["market_tech_analysis"])

        # Delete v1 completely
        r1.idea_version.delete()

        # Existing v2 still shows v1 -> v2
        self.assertEqual([v["version_no"] for v in resolve_version_review(r2)["versions"]], [1, 2])

        # Force-refresh v2 still retains v1 from prior v2 report's history
        r2_refresh = _create_report(
            self.idea,
            2,
            scores={"market": 50, "differentiation": 75, "tech_readiness": 75, "business_model": 50, "execution_readiness": 75},
            overall=65,
            idea_overrides={"has_mvp": True},
            responses={"has_mvp": {"answer_status": "ANSWERED", "value": True}},
            create_version=False,
        )
        r2_refresh_vr = build_cumulative_version_review(r2_refresh)
        self.assertEqual([v["version_no"] for v in r2_refresh_vr["versions"]], [1, 2])
        self.assertEqual(r2_refresh_vr["overall"]["prev_score"], 50)
        self.assertEqual(r2_refresh_vr["overall"]["curr_score"], 65)
        r2_refresh.market_tech_analysis = {"version_review": r2_refresh_vr}
        r2_refresh.save(update_fields=["market_tech_analysis"])

        # New v3 merges v2_refresh's history -> v1 -> v2 -> v3
        r3 = _create_report(
            self.idea,
            3,
            scores={"market": 75, "differentiation": 75, "tech_readiness": 75, "business_model": 50, "execution_readiness": 75},
            overall=71,
            idea_overrides={"has_mvp": True},
            responses={"has_mvp": {"answer_status": "ANSWERED", "value": True}},
        )
        r3_vr = build_cumulative_version_review(r3)
        self.assertEqual([v["version_no"] for v in r3_vr["versions"]], [1, 2, 3])
        self.assertEqual(r3_vr["overall"]["prev_score"], 50)
        self.assertEqual(r3_vr["overall"]["curr_score"], 71)
        self.assertEqual(r3_vr["overall"]["immediate_prev_score"], 65)

    def test_skipped_or_deleted_intermediate_version_compares_last_completed(self):
        _create_report(
            self.idea,
            1,
            scores={"market": 50, "differentiation": 50, "tech_readiness": 50, "business_model": 50, "execution_readiness": 50},
            overall=50,
        )
        _create_report(
            self.idea,
            2,
            scores={},
            overall=None,
            status=AnalysisReport.Status.FAILED,
            track_b_status=AnalysisReport.TrackBStatus.FAILED,
        )
        r3 = _create_report(
            self.idea,
            3,
            scores={"market": 75, "differentiation": 50, "tech_readiness": 50, "business_model": 50, "execution_readiness": 50},
            overall=56,
        )
        review = resolve_version_review(r3)
        self.assertEqual([v["version_no"] for v in review["versions"]], [1, 3])

    def test_deleted_v1_leaving_only_v2_without_snapshot_returns_none(self):
        r2 = _create_report(
            self.idea,
            2,
            scores={"market": 50, "differentiation": 50, "tech_readiness": 50, "business_model": 50, "execution_readiness": 50},
            overall=50,
        )
        self.assertIsNone(resolve_version_review(r2))

    def test_pending_scores_across_three_versions_never_treated_as_zero(self):
        _create_report(
            self.idea,
            1,
            scores={"market": None, "differentiation": 50, "tech_readiness": None, "business_model": 50, "execution_readiness": 50},
            overall=None,
        )
        _create_report(
            self.idea,
            2,
            scores={"market": None, "differentiation": 50, "tech_readiness": 75, "business_model": 50, "execution_readiness": 50},
            overall=None,
        )
        r3 = _create_report(
            self.idea,
            3,
            scores={"market": 50, "differentiation": 50, "tech_readiness": 75, "business_model": 50, "execution_readiness": 50},
            overall=54,
        )
        review = build_cumulative_version_review(r3)
        self.assertEqual(review["overall"]["status"], "NEWLY_SCORED")
        self.assertIsNone(review["overall"]["weighted_delta"])
        self.assertIsNone(review["overall"]["score_delta"])
        market_row = next(row for row in review["scores"] if row["key"] == "market")
        self.assertEqual(market_row["status"], "NEWLY_SCORED")
        self.assertEqual(market_row["points"], [
            {"version_no": 1, "score": None},
            {"version_no": 2, "score": None},
            {"version_no": 3, "score": 50},
        ])
        self.assertIsNone(market_row["delta"])
        self.assertIn("처음 산출", review["headline"])
