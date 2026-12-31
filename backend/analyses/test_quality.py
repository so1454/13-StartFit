from unittest.mock import patch

from django.test import SimpleTestCase

from datasets.management.commands.enrich_startups import extract, supported
from .services.market import market_queries, news_queries, select_news
from .services.recommender import matching_tags
from .services.report_language import clean_prose, fallback_summary, summary_text
from .services.report_language import present_risk, report_guidance


class RoadmapTests(SimpleTestCase):
    def test_advice_is_optional_and_bound_to_saved_task(self):
        from .services.report_builder import _roadmap
        tasks = [{"task_key": "a", "title": "고객 조사"}, {"task_key": "b", "title": "비용 검토"}]
        advice = {"method": "마감 전에 카페에 할인 메뉴를 게시해 보세요.",
                  "observe": "예약 뒤 실제로 수령한 메뉴를 기록하세요."}
        draft = {"roadmap_summary": [
            {"task_key": "unknown", **advice},
            {"task_key": "b", "phase": "내일", **advice, "observe": "매출 50%를 달성하세요."},
            {"task_key": "a", "phase": "1개월", "task": "대체 제목", **advice},
        ]}
        rows = _roadmap(tasks, draft, {})
        self.assertEqual([row["task"] for row in rows], ["고객 조사", "비용 검토"])
        self.assertEqual(rows[0]["ai_suggestion"], advice)
        self.assertEqual(rows[1], _roadmap(tasks, {}, {})[1])
        for invalid in (None, {}, "API 응답을 확인하세요.", "자격이 보장됩니다.", "기록하세요." * 30):
            draft["roadmap_summary"][-1]["method"] = invalid
            self.assertNotIn("ai_suggestion", _roadmap(tasks, draft, {})[0])

    def test_mentor_tips_and_program_task_skip_suggestion(self):
        from .services.report_builder import _roadmap
        tasks = [
            {"task_key": "core", "title": "고객 검증"},
            {"task_key": "prog", "title": "지원사업 살펴보기", "support_program_id": 7},
        ]
        tip = {
            "method": "앱 개발 전에 근처 카페 5곳과 오픈채팅으로 2주간 마감 할인 주문을 받아보세요.",
            "observe": "수수료 조건에도 사장님이 매일 재고를 올리는지 확인합니다.",
        }
        audit = {
            "method": "모집 공고를 읽어보세요.",
            "observe": "신청 관심 여부를 기록하세요.",
        }
        draft = {
            "roadmap_summary": [
                {"task_key": "core", "phase": "1~2주", **tip},
                {"task_key": "prog", "phase": "1개월", **tip},
            ]
        }
        rows = _roadmap(tasks, draft, {})
        self.assertEqual(rows[0]["ai_suggestion"], tip)
        self.assertEqual(rows[1]["phase"], "1개월")
        self.assertNotIn("ai_suggestion", rows[1])
        draft["roadmap_summary"][0] = {"task_key": "core", **audit}
        self.assertNotIn("ai_suggestion", _roadmap(tasks, draft, {})[0])


class MarketTests(SimpleTestCase):
    def test_specific_queries_are_stable(self):
        core = ["마감 할인", "카페", "서비스"]
        queries = market_queries(core, ["지역 상점", "할인 서비스", "카페 할인", "보험"])
        self.assertEqual(queries, ["카페 할인", "마감 할인", "카페"])
        self.assertEqual(market_queries(core, queries), queries)
        self.assertLessEqual(len(news_queries(queries)), 2)
        self.assertEqual(news_queries(market_queries([], ["앱", "AI"])), [])

    def test_news_filter_and_reindex_on_partial_failure(self):
        items = [
            ("선물세트 할인", "한식과 카페 등", "a"),
            ("동네 쇼핑몰 개장", "서점과 카페", "b"),
            ("카페 마감 할인 확대", "남은 재고", "c"),
            ("마감 할인 카페", "", "c#dup"),
            ("카페 마감 할인 확대", "", "d"),
            ("카페 할인 도입", "", ""),
        ]
        ok = {"status": "ok", "items": [
            {"source_ref": i, "title": t, "summary": s} for i, (t, s, _) in enumerate(items)
        ], "sources": {i: {"source_url": "https://test.com/" + u if u else ""}
                       for i, (_, _, u) in enumerate(items)}}
        result = select_news([{"status": "timeout"}, ok], ["카페 할인", "동네 카페", "마감 할인"])
        self.assertEqual([r["title"] for r in result["items"]], ["카페 마감 할인 확대"])
        self.assertEqual(result["sources"], {"news:naver-1": ok["sources"][2]})
        self.assertEqual(items[2][0], ok["items"][2]["title"])
        self.assertEqual(select_news([], [])["status"], "not_requested")
        self.assertEqual(select_news([{"status": "timeout"}], [])["status"], "timeout")


class CompanyTests(SimpleTestCase):
    @patch("datasets.management.commands.enrich_startups.chat_json")
    def test_excerpts_are_checked_per_company(self, chat):
        chat.return_value = {"1": ["점주", "비용", "재고 추적", "구독"], "2": ["없는 값"]}
        self.assertEqual(extract({"1": "점주 재고 추적", "2": "비용 구독"}),
                         {"1": ["점주", None, "재고 추적", None]})
        self.assertFalse(supported("structured_bm", "인증", "인증"))
        self.assertTrue(supported("structured_bm", "구독", "유료 구독"))
        self.assertFalse(supported("structured_customer", "anyone", "anyone"))

    def test_subsector_and_explicit_customer_tags(self):
        tags = {"Commerce"}
        target = matching_tags(tags, "카페 재고", "B2B")
        self.assertEqual(target, matching_tags(tags, "B2B coffee inventory"))
        self.assertEqual(target & matching_tags(tags, "gift cards"), tags)
        self.assertEqual(tags, {"Commerce"})


class ReportTests(SimpleTestCase):
    def test_narrative(self):
        for text in ("Track B가 실패", "TF-IDF로 검색", "GMS 오류", "company:123"):
            self.assertFalse(clean_prose(text, {}))
        self.assertEqual(clean_prose("고객 검증 필요", {}), "고객 검증 필요")

    def test_display_keeps_internal_facts(self):
        row = dict(risk_type="COMPETITION_OVERLAP", evidence_fact="ACTIVE", metrics={"n_active": 0})
        self.assertIn("조사 범위", present_risk(row)["evidence_fact"])
        self.assertEqual(row["evidence_fact"], "ACTIVE")

    def test_scope_and_program_guidance_do_not_reorder(self):
        b = {"program_recommendations": [5, 2], "risk_assessments": [
            {"risk_type": "FUNDING_GAP", "status": "NEEDS_REVIEW"}]}
        scores = dict(market=50, differentiation=75, tech_readiness=50,
                      business_model=50, execution_readiness=None)
        notes = " ".join(report_guidance({"idea": {"has_mvp": False},
                         "company_search_summary": {"count": 0}}, b, scores))
        for phrase in ("차별성이 입증", "업종", "자격", "비용"):
            self.assertIn(phrase, notes)
        self.assertEqual(b["program_recommendations"], [5, 2])
        self.assertEqual(scores["differentiation"], 75)


    def test_summary_requires_three_distinct_sentences_and_an_action(self):
        valid = ("점주가 재고를 올려야 주민이 빵을 예약할 수 있습니다. "
                 "주민이 실제로 수령하는지는 아직 확인하지 않았습니다. "
                 "할인 상품을 등록하고 수령한 건을 기록하세요.")
        self.assertEqual(summary_text(valid, {}), valid)
        for invalid in (valid.split(". ")[0], valid.replace("점주가", "귀하의 점주가"),
                        valid.replace("기록하세요.", "기록하는 것이 중요합니다."),
                        valid.replace("주민이", "주민 100명이"), valid.replace("빵", "Track B")):
            with self.subTest(invalid=invalid):
                self.assertEqual(summary_text(invalid, {}), "")

    def test_unsupported_claims_and_generic_interpretations_are_omitted(self):
        for text in ("경쟁사가 없습니다.", "매출이 20% 올랐습니다.", "직접적인 시장 수요 검증이 필요하다.",
                     "귀하의 솔루션입니다.", "추가 테스트가 필요합니다.", "문제없이 작동할 수 있다.", None):
            self.assertEqual(clean_prose(text, {}), "")
        self.assertEqual(clean_prose("B2B 거래", {"target_customer": "B2B 고객"}), "B2B 거래")

    def test_fallback_uses_confirmed_evidence_and_no_unsupported_program(self):
        rows = [
            {"risk_type": "FUNDING_GAP", "status": "NEEDS_REVIEW", "evidence_fact": "비용 미확인"},
            {"risk_type": "TECH_VALIDATION_GAP", "status": "CONFIRMED_GAP", "evidence_fact": "필수 시험이 남았습니다."},
        ]
        self.assertIn("필수 시험이 남았습니다.", fallback_summary(rows))
        self.assertIn("기록하세요", fallback_summary(rows))
        self.assertIn("예산", fallback_summary(rows[:1]))
        self.assertNotIn("부족", fallback_summary(rows[:1]))
        self.assertNotIn("0건", fallback_summary([]))


class PositioningAndFidelityTests(SimpleTestCase):
    def test_positioning_bounds_and_archetypes(self):
        from .services.positioning import compute_positioning

        high = compute_positioning(
            None,
            {"market": 90, "differentiation": 90, "tech_readiness": 90, "business_model": 90, "execution_readiness": 90},
            [],
        )
        self.assertGreaterEqual(high["x"], 0.4)
        self.assertLessEqual(high["x"], 4.7)
        self.assertGreaterEqual(high["y"], 0.4)
        self.assertLessEqual(high["y"], 4.7)
        self.assertEqual(high["archetype"], "사업화 도약형")
        low = compute_positioning(
            None,
            {"market": 20, "differentiation": 20, "tech_readiness": 20, "business_model": 20, "execution_readiness": 20},
            [{"similarity_score": 0.9}],
        )
        self.assertEqual(low["archetype"], "기초 다지기형")

    def test_answer_fidelity_scores_five_parts(self):
        from .services.positioning import compute_answer_fidelity

        empty = compute_answer_fidelity({}, {})
        self.assertEqual(empty["score"], 0)
        self.assertTrue(empty["low_confidence"])
        self.assertEqual(len(empty["parts"]), 5)

        rich = compute_answer_fidelity(
            {
                "solution_summary": "동네 카페 마감 직전 남는 디저트와 음료를 실시간 할인 예약으로 연결하는 방문 픽업 플랫폼입니다.",
                "target_customer": "동네 카페 사장님과 20~30대 직장인",
                "problem_statement": "마감 직전 폐기되는 디저트를 단골 외 소비자에게 알릴 수단이 부족합니다.",
                "core_technology": "위치 기반 마감 재고 실시간 알림 및 픽업 예약",
                "revenue_model": "거래 수수료 10%",
                "has_mvp": True,
            },
            {
                "funding.step": {"answer_status": "ANSWERED", "value": "초기 개발"},
                "funding.period": {"answer_status": "ANSWERED", "value": "6개월"},
                "funding.expected_cost": {"answer_status": "ANSWERED", "value": 1000},
                "funding.available_budget": {"answer_status": "ANSWERED", "value": 1000},
                "market_validation.validated": {"answer_status": "ANSWERED", "value": True},
                "market_validation.method": {"answer_status": "ANSWERED", "value": "인터뷰"},
                "market_validation.result": {"answer_status": "ANSWERED", "value": "확인"},
                "technical_validation.tested": {"answer_status": "ANSWERED", "value": True},
                "technical_validation.result": {"answer_status": "ANSWERED", "value": "완료"},
            },
        )
        self.assertGreater(rich["score"], 60)
        self.assertFalse(rich["low_confidence"])

    def test_sanitize_map_rejects_internal_terms(self):
        from .services.report_builder import _sanitize_map

        cleaned = _sanitize_map(
            {
                "market": "실제 결제 의향을 먼저 확인해 보세요.",
                "landscape": "Track B API 오류가 있었습니다.",
                "programs": "모집 조건을 원문에서 확인하세요.",
            },
            ("market", "landscape", "risks", "programs"),
            {},
        )
        self.assertIn("market", cleaned)
        self.assertNotIn("landscape", cleaned)
        self.assertIn("programs", cleaned)
