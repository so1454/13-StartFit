import json
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import jsonschema
import numpy as np
from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.test import TestCase, override_settings
from rest_framework.test import APIClient
from rest_framework.throttling import ScopedRateThrottle

from analyses.models import AnalysisReport, SimilarCompanyMatch
from analyses.services.handoff import build_track_a_handoff
from analyses.services.orchestrator import run_idea_analysis
from analyses.services.recommender import (
    _build_discontinuation_reason,
    infer_canonical_tags,
    recommend_similar_companies,
)
from analyses.services.structurer import _infer_customer_type, structure_idea_version
from datasets.embeddings import _EMBEDDING_MATRIX_CACHE, store_embedding_artifact
from datasets.models import CompanySignal, PatentRecord, StartupCompany
from ideas.models import IdeaVersion, StartupIdea

User = get_user_model()
SCHEMA_PATH = Path(__file__).resolve().parents[2] / "docs" / "source" / "track-a-handoff.schema.json"


def _collect_source_refs(obj):
    refs = set()
    if isinstance(obj, dict):
        for key, value in obj.items():
            if key == "sources":
                continue
            if key == "source_ref" and isinstance(value, str):
                refs.add(value)
            elif key == "source_refs" and isinstance(value, list):
                refs.update(item for item in value if isinstance(item, str))
            else:
                refs.update(_collect_source_refs(value))
    elif isinstance(obj, list):
        for item in obj:
            refs.update(_collect_source_refs(item))
    return refs


def _unit_vector(dim_weights):
    vec = np.zeros(512, dtype=np.float32)
    for idx, val in dim_weights.items():
        vec[idx] = val
    norm = np.linalg.norm(vec)
    if norm > 0:
        vec = vec / norm
    return vec


class TrackARecommendationTests(TestCase):
    def setUp(self):
        self.ai04 = patch("analyses.services.report_builder.chat_json", return_value=None)
        self.ai04.start()
        self.addCleanup(self.ai04.stop)
        cache.clear()
        _EMBEDDING_MATRIX_CACHE.clear()
        self.temp_dir = TemporaryDirectory()
        self.addCleanup(self.temp_dir.cleanup)
        self.embeddings_dir = Path(self.temp_dir.name) / "embeddings"
        override = override_settings(EMBEDDINGS_DIR=self.embeddings_dir)
        override.enable()
        self.addCleanup(override.disable)

        self.owner = User.objects.create_user(username="founder1", password="Password!123")
        self.other = User.objects.create_user(username="founder2", password="Password!123")

        self.idea = StartupIdea.objects.create(
            user=self.owner,
            title="중소 이커머스 셀러용 AI 리뷰·CS 자동 분석 SaaS",
            latest_version_no=1,
        )
        self.version = IdeaVersion.objects.create(
            idea=self.idea,
            version_no=1,
            problem_statement="쇼핑몰 운영자가 여러 채널의 리뷰와 반복 고객문의를 수작업으로 처리한다.",
            solution_summary="LLM 기반 리뷰 감성분석과 고객문의 자동응답 초안을 제공하는 B2B SaaS",
            target_customer="국내 중소 이커머스 셀러",
            core_technology="LLM 기반 고객문의 분류 및 리뷰 감성분석",
            revenue_model="월간 구독",
            preparation_stage=IdeaVersion.PreparationStage.IDEA,
            has_funding_need=True,
            has_mvp=False,
            structured_keywords={
                "core_keywords": ["리뷰 분석", "고객문의 자동화", "이커머스"],
                "industry_tags": ["AI/ML", "SaaS/Cloud", "Commerce/Platform"],
                "target_customer_type": "B2B",
                "revenue_model": "SUBSCRIPTION",
            },
            search_queries={
                "patent_queries": ["리뷰 감성분석", "고객문의 자동응답"],
                "trend_queries": ["AI CS 자동화", "이커머스 SaaS"],
            },
            missing_fields=[
                {"field": "core_technology", "question": "응답 정확도 검증 기준이 무엇인가요?"}
            ],
        )

        # Create 7 companies across YC/KDB & ACTIVE/INACTIVE/CLOSED/ACQUIRED
        specs = [
            ("YC_OSS", "101", "Yuma AI", "ACTIVE", ["AI", "E-commerce", "SaaS"], "Customer support automation for ecommerce merchants", "ecommerce merchants", "support tickets", "LLM support automation", "subscription", {0: 1.0, 1: 0.4}),
            ("YC_OSS", "102", "Zendesk Lite", "ACTIVE", ["SaaS", "B2B"], "AI customer service ticketing and review analytics platform", "online stores", None, "NLP ticket classifier", None, {0: 0.9, 1: 0.35}),
            ("KDB_NEXTROUND", "103", "리뷰메이트", "UNKNOWN", [], "이커머스 쇼핑몰 셀러를 위한 AI 리뷰 분석 및 고객문의 자동응답 솔루션", "중소 쇼핑몰 셀러", "리뷰 수작업 집계", "리뷰 감성분석 LLM", "월간 구독", {0: 0.85, 1: 0.3}),
            ("YC_OSS", "104", "OldCart CS", "INACTIVE", ["E-commerce", "SaaS"], "Automated customer support chatbot for online sellers", "ecommerce sellers", "repetitive support", "chatbot nlp", None, {0: 0.72, 1: 0.25}),
            ("YC_OSS", "105", "AcqShop AI", "ACQUIRED", ["AI", "Commerce/Platform"], "AI shopping review analytics for retail sellers", "retail sellers", None, "sentiment analysis", None, {0: 0.78, 1: 0.2}),
            ("YC_OSS", "106", "ReplyFlow", "ACTIVE", ["AI", "SaaS"], "AI email reply assistant for ecommerce support", "ecommerce teams", None, "LLM reply engine", None, {0: 0.82, 1: 0.28}),
            ("KDB_NEXTROUND", "107", "메디케어바이오", "UNKNOWN", [], "병원 환자용 원격 진료 예약 및 건강검진 관리 플랫폼", "병원 환자", "진료 대기", "예약 엔진", "수수료", {2: 1.0}),
        ]

        vectors = np.stack([_unit_vector(s[10]) for s in specs]).astype(np.float16)
        source_ids = np.array(
            [f"{'YC' if s[0] == 'YC_OSS' else 'KDB'}:{s[1]}" for s in specs]
        )
        buf = BytesIO()
        np.savez_compressed(buf, embeddings=vectors, source_ids=source_ids)
        artifact_bytes = buf.getvalue()
        from hashlib import sha256

        artifact_hash = sha256(artifact_bytes).hexdigest()
        store_embedding_artifact(artifact_hash, artifact_bytes)

        self.companies = []
        for idx, spec in enumerate(specs):
            src_name, ext_id, name, status_val, tags, desc, sc, sp, st, sb, _ = spec
            comp = StartupCompany.objects.create(
                source_name=src_name,
                external_id=ext_id,
                company_name=name,
                one_liner=desc[:120],
                description=desc,
                operating_status=status_val,
                industry_tags=tags,
                structured_customer=sc,
                structured_problem=sp,
                structured_tech=st,
                structured_bm=sb,
                embedding_index=idx,
                embedding_artifact=artifact_hash,
                source_url="https://example.com/startup/" + ext_id,
            )
            self.companies.append(comp)

        CompanySignal.objects.create(
            company=self.companies[3],  # OldCart CS (INACTIVE)
            signal_type=CompanySignal.Kind.NAVER_NEWS,
            title="OldCart CS 서비스 종료 안내",
            summary="유료 전환 부진으로 서비스 운영을 종료했다고 밝혔다.",
            source_name="NAVER_NEWS",
            source_url="https://example.com/news/oldcart-closed",
        )

        self.idea_vec = _unit_vector({0: 1.0, 1: 0.4}).tolist()
        self.schema = json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))
        self.validator = jsonschema.Draft202012Validator(
            self.schema, format_checker=jsonschema.FormatChecker()
        )

    def test_nullable_handoff_preserves_snapshot_and_legacy_schema(self):
        self.version.has_mvp = self.version.has_funding_need = None
        self.version.applicant_context = {
            "startup_stage": "GROWTH", "business_region": "서울",
            "team_size": 3, "founded_on": "2025-12-01",
        }
        result = recommend_similar_companies(self.version, idea_embedding=None)
        payload = build_track_a_handoff(self.version, result, idea_embedding=None)
        self.assertEqual(payload["schema_version"], "1.1")
        self.assertEqual(payload["applicant_context"], self.version.applicant_context)
        self.assertNotIn("supplemental_inputs", payload)
        self.validator.validate(payload)
        for key in ("has_mvp", "has_funding_need"):
            self.assertIsNone(payload["idea"][key])
        payload["schema_version"] = "1.0"
        self.assertFalse(self.validator.is_valid(payload))
        payload["idea"]["has_mvp"] = False
        self.assertFalse(self.validator.is_valid(payload))
        legacy = json.loads(SCHEMA_PATH.with_name("track-a-handoff.example.json").read_text(encoding="utf8"))
        self.validator.validate(legacy)

    def test_reference_examples_never_enter_competition_inputs(self):
        from analyses.services.report_builder import finalize_report
        from analyses.services.recommender import recommend_similar_companies as rank
        def strict_search(*args, **kwargs):
            return rank(*args, candidate_threshold=1.0, **kwargs)
        with patch("analyses.services.orchestrator.recommend_similar_companies", side_effect=strict_search):
            report, _ = run_idea_analysis(self.version, use_live_embedding=False,
                                          use_external_apis=False, use_ai_comparison=False)
        examples = report.market_tech_analysis["related_examples"]
        self.assertTrue(examples)
        self.assertLessEqual(len(examples), 3)
        self.assertNotIn("메디케어바이오", [item["name"] for item in examples])
        self.assertEqual(report.track_a_handoff["similar_companies"], [])
        self.assertEqual(report.track_a_handoff["company_search_summary"]["eligible_count"], 0)
        self.assertFalse(report.similar_companies.exists())
        final = finalize_report(report, requester_id=self.owner.pk)
        self.assertEqual(final.market_tech_analysis["related_examples"], examples)

    def test_hybrid_scoring_balanced_top5_and_schema_validation(self):
        result = recommend_similar_companies(
            self.version,
            idea_embedding=self.idea_vec,
            candidate_threshold=0.35,
        )
        self.assertEqual(result.scoring_mode, "hybrid")
        self.assertEqual(result.scored_count, 7)
        self.assertEqual(len(result.matches), 5)
        self.assertEqual([m.rank_order for m in result.matches], [1, 2, 3, 4, 5])

        names = {m.company.company_name for m in result.matches}
        self.assertIn("리뷰메이트", names)  # domestic KDB included
        self.assertIn("OldCart CS", names)  # discontinued case included
        self.assertNotIn("메디케어바이오", names)

        # Verify axis_scores preserves null when company lacks BM/problem
        zendesk = next(m for m in result.matches if m.company.company_name == "Zendesk Lite")
        self.assertIsNone(zendesk.axis_scores["problem"])
        self.assertIsNone(zendesk.axis_scores["business_model"])
        self.assertIsNotNone(zendesk.axis_scores["technology"])
        self.assertIsNotNone(zendesk.score_breakdown["embedding"])

        # Verify discontinued company carries documented signal ref
        oldcart = next(m for m in result.matches if m.company.company_name == "OldCart CS")
        self.assertEqual(oldcart.discontinuation_reason["status"], "documented")

        handoff = build_track_a_handoff(self.version, result, idea_embedding=self.idea_vec)
        errors = sorted(self.validator.iter_errors(handoff), key=lambda e: list(e.path))
        self.assertEqual(errors, [], f"Schema errors: {[e.message for e in errors]}")
        refs = _collect_source_refs(handoff)
        self.assertTrue(refs.issubset(set(handoff["sources"].keys())))

    def test_tfidf_fallback_bilingual_matching_and_schema_validation(self):
        result = recommend_similar_companies(
            self.version,
            idea_embedding=None,
            candidate_threshold=0.35,
        )
        self.assertEqual(result.scoring_mode, "tfidf_fallback")
        self.assertEqual(len(result.matches), min(5, result.eligible_count))
        self.assertTrue(all(c.similarity_score >= 0.35 for c in result.matches))
        self.assertIsNone(result.matches[0].score_breakdown["embedding"])
        top_names = [m.company.company_name for m in result.matches]
        self.assertIn("리뷰메이트", top_names)
        self.assertNotIn("메디케어바이오", top_names)

        handoff = build_track_a_handoff(self.version, result, idea_embedding=None)
        errors = sorted(self.validator.iter_errors(handoff), key=lambda e: list(e.path))
        self.assertEqual(errors, [], f"Fallback schema errors: {[e.message for e in errors]}")
        refs = _collect_source_refs(handoff)
        self.assertTrue(refs.issubset(set(handoff["sources"].keys())))

    def test_analyze_and_report_api_endpoints_caching_and_permissions(self):
        client = APIClient()

        # Unauthenticated -> 401
        res_unauth = client.post(f"/api/v1/ideas/{self.idea.pk}/analyze/", {}, format="json")
        self.assertEqual(res_unauth.status_code, 401)

        # Other user -> 403 on analyze & reports list
        client.force_authenticate(user=self.other)
        self.assertEqual(
            client.post(f"/api/v1/ideas/{self.idea.pk}/analyze/", {}, format="json").status_code,
            403,
        )
        self.assertEqual(client.get(f"/api/v1/ideas/{self.idea.pk}/reports/").status_code, 403)

        # Owner analyze (mock GMS embedding, external APIs, and AI-03 for deterministic offline test)
        client.force_authenticate(user=self.owner)
        with patch(
            "analyses.services.orchestrator.get_text_embedding",
            return_value=self.idea_vec,
        ) as mock_embed, patch(
            "analyses.services.orchestrator.fetch_external_evidence",
            return_value={
                "external_api_status": {
                    "naver_trend": "not_requested",
                    "naver_news": "not_requested",
                    "kipris": "not_requested",
                },
                "trend_snapshot": None,
                "market_news": [],
                "patent_search": {"queries": [], "total_unique_matches": None, "items": []},
                "sources": {},
            },
        ), patch(
            "analyses.services.orchestrator.enrich_company_comparisons",
            return_value="partial",
        ):
            res_create = client.post(
                f"/api/v1/ideas/{self.idea.pk}/analyze/",
                {"version_no": 1, "force_refresh": False},
                format="json",
            )
            self.assertEqual(res_create.status_code, 201)
            body = res_create.json()
            self.assertFalse(body["cached"])
            self.assertEqual(body["status"], "COMPLETED")
            self.assertEqual(body["track_b_status"], "COMPLETED")
            self.assertTrue(body["is_fallback"])  # AI-04 offline
            self.assertEqual(body["company_scoring_mode"], "hybrid")
            self.assertEqual(body["similar_company_count"], 5)
            report_id = body["report_id"]
            self.assertEqual(mock_embed.call_count, 1)

            # Second call with force_refresh=false -> 200 cached=true, no new embedding call
            res_cached = client.post(
                f"/api/v1/ideas/{self.idea.pk}/analyze/",
                {"version_no": 1, "force_refresh": False},
                format="json",
            )
            self.assertEqual(res_cached.status_code, 200)
            self.assertTrue(res_cached.json()["cached"])
            self.assertEqual(res_cached.json()["status"], "COMPLETED")
            self.assertEqual(res_cached.json()["report_id"], report_id)
            self.assertEqual(mock_embed.call_count, 1)

            # force_refresh=true -> 201 new report
            res_refresh = client.post(
                f"/api/v1/ideas/{self.idea.pk}/analyze/",
                {"force_refresh": True},
                format="json",
            )
            self.assertEqual(res_refresh.status_code, 201)
            self.assertFalse(res_refresh.json()["cached"])
            self.assertNotEqual(res_refresh.json()["report_id"], report_id)

        # Owner retrieval endpoints
        res_list = client.get(f"/api/v1/ideas/{self.idea.pk}/reports/")
        self.assertEqual(res_list.status_code, 200)
        self.assertEqual(len(res_list.json()), 2)

        res_detail = client.get(f"/api/v1/reports/{report_id}/")
        self.assertEqual(res_detail.status_code, 200)
        detail_json = res_detail.json()
        self.assertEqual(len(detail_json["similar_companies"]), 5)
        self.assertEqual(
            sorted(self.validator.iter_errors(detail_json["track_a_handoff"])), []
        )

        res_companies = client.get(f"/api/v1/reports/{report_id}/companies/")
        self.assertEqual(res_companies.status_code, 200)
        ranks = [item["rank_order"] for item in res_companies.json()]
        self.assertEqual(ranks, [1, 2, 3, 4, 5])

        # Other user -> 403 on report detail & companies
        client.force_authenticate(user=self.other)
        self.assertEqual(client.get(f"/api/v1/reports/{report_id}/").status_code, 403)
        self.assertEqual(client.get(f"/api/v1/reports/{report_id}/companies/").status_code, 403)

        # Nonexistent idea / version / report -> 404
        client.force_authenticate(user=self.owner)
        self.assertEqual(client.post("/api/v1/ideas/999999/analyze/", {}, format="json").status_code, 404)
        self.assertEqual(
            client.post(f"/api/v1/ideas/{self.idea.pk}/analyze/", {"version_no": 99}, format="json").status_code,
            404,
        )
        self.assertEqual(client.get("/api/v1/reports/999999/").status_code, 404)
        self.assertEqual(AnalysisReport.objects.count(), 2)
        self.assertEqual(SimilarCompanyMatch.objects.filter(report_id=report_id).count(), 5)

    def test_idea_structure_endpoint_ai01_and_fallback(self):
        client = APIClient()
        self.assertEqual(client.post(f"/api/v1/ideas/{self.idea.pk}/structure/", {}, format="json").status_code, 401)

        client.force_authenticate(user=self.other)
        self.assertEqual(client.post(f"/api/v1/ideas/{self.idea.pk}/structure/", {}, format="json").status_code, 403)

        client.force_authenticate(user=self.owner)
        self.assertEqual(client.post("/api/v1/ideas/999999/structure/", {}, format="json").status_code, 404)

        mock_ai01 = {
            "structured_keywords": {
                "core_keywords": ["리뷰 감성분석", "CS 자동화", "B2B SaaS"],
                "industry_tags": ["AI/ML", "SaaS/Cloud", "INVALID_TAG"],
                "target_customer_type": "B2B",
                "revenue_model": "SUBSCRIPTION",
            },
            "search_queries": {
                "patent_queries": ["리뷰 감성분석", "고객문의 자동응답"],
                "trend_queries": ["AI CS 자동화", "이커머스 SaaS"],
            },
            "missing_fields": [
                {"field": "core_technology", "question": "정확도 평가 지표를 입력해 주세요."}
            ],
        }
        with patch("analyses.services.structurer.chat_json", return_value=mock_ai01):
            res_ai = client.post(f"/api/v1/ideas/{self.idea.pk}/structure/", {}, format="json")
        self.assertEqual(res_ai.status_code, 200)
        body = res_ai.json()
        self.assertFalse(body["is_fallback"])
        self.assertEqual(body["structured_keywords"]["industry_tags"], ["AI/ML", "SaaS/Cloud"])
        self.version.refresh_from_db()
        self.assertEqual(self.version.search_queries["patent_queries"], ["리뷰 감성분석", "고객문의 자동응답"])

        with patch("analyses.services.structurer.chat_json", return_value=None):
            res_fb = client.post(f"/api/v1/ideas/{self.idea.pk}/structure/", {}, format="json")
        self.assertEqual(res_fb.status_code, 200)
        self.assertTrue(res_fb.json()["is_fallback"])
        self.assertTrue(len(res_fb.json()["search_queries"]["patent_queries"]) >= 1)

    def test_full_pipeline_external_evidence_ai03_fact_immutability_and_failures(self):
        patent = PatentRecord.objects.create(
            application_no="1020240001111",
            title="리뷰 감성분석 자동화 장치",
            abstract="이커머스 리뷰 분석 기술",
            ipc_code="G06Q",
            applicant_name="(주)테스트특허",
            legal_status="공개",
        )
        ext_ok = {
            "external_api_status": {"naver_trend": "ok", "naver_news": "ok", "kipris": "ok"},
            "trend_snapshot": {
                "source": "NAVER_DATALAB",
                "source_ref": "trend:naver-datalab",
                "note": "절대 검색량이 아닌 기간 내 최댓값=100 기준 상대 검색 관심도 지수",
                "keywords": ["AI CS 자동화", "이커머스 SaaS"],
                "start_date": "2026-10-01",
                "end_date": "2026-12-17",
                "time_unit": "month",
                "series": [{"period": "2026-10-01", "ratio": 75.0}, {"period": "2026-11-01", "ratio": 100.0}],
            },
            "market_news": [
                {
                    "source_ref": "news:naver-1",
                    "title": "이커머스 AI CS 솔루션 도입 확대",
                    "summary": "중소 쇼핑몰 중심 자동응답 활용 증가",
                    "published_at": "2026-12-15",
                }
            ],
            "patent_search": {
                "queries": [{"keyword": "리뷰 감성분석", "status": "ok", "match_count": 1}],
                "total_unique_matches": 1,
                "items": [
                    {
                        "patent_id": patent.pk,
                        "source_ref": f"patent:{patent.pk}",
                        "application_no": patent.application_no,
                        "title": patent.title,
                        "abstract": patent.abstract,
                        "ipc_code": patent.ipc_code,
                        "applicant_name": patent.applicant_name,
                        "application_date": None,
                        "legal_status": patent.legal_status,
                        "matched_queries": ["리뷰 감성분석"],
                    }
                ],
            },
            "sources": {
                "trend:naver-datalab": {
                    "source_name": "NAVER_DATALAB",
                    "source_url": "https://api.ncloud-docs.com/docs/naver-api-hub-search-trend",
                    "collected_at": "2026-12-17T10:00:00+09:00",
                },
                "news:naver-1": {
                    "source_name": "NAVER_NEWS",
                    "source_url": "https://news.example.com/1",
                    "collected_at": "2026-12-17T10:00:00+09:00",
                },
                f"patent:{patent.pk}": {
                    "source_name": "KIPRIS_PLUS",
                    "source_url": None,
                    "collected_at": "2026-12-17T10:00:00+09:00",
                },
            },
        }
        ai03_payload = {
            "matches": [
                {
                    "company_id": comp.pk,
                    "recommendation_reason": f"AI-03 비교 요약: {comp.company_name}",
                    "comparison_json": {
                        "commonalities": ["이커머스 고객지원 자동화"],
                        "differences": ["리뷰·CS 통합 범위 차이"],
                        "differentiation_factors": ["정확도 검증 기준"],
                    },
                    "hypothesis_json": {
                        "reference_strategy": "초기 셀러 온보딩 단순화",
                        "validation_hypotheses": ["유료 구독 전환율 검증 필요"],
                    },
                }
                for comp in self.companies
            ]
        }

        with patch("analyses.services.orchestrator.get_text_embedding", return_value=self.idea_vec), patch(
            "analyses.services.orchestrator.fetch_external_evidence", return_value=ext_ok
        ), patch("analyses.services.comparator.chat_json", return_value=ai03_payload) as comparison:
            report, cached = run_idea_analysis(self.version, force_refresh=True)

        from analyses.services.ai_client import ANALYSIS_MODEL
        self.assertEqual(comparison.call_args.kwargs["model"], ANALYSIS_MODEL)
        self.assertFalse(cached)
        handoff = report.track_a_handoff
        errors = sorted(self.validator.iter_errors(handoff), key=lambda e: list(e.path))
        self.assertEqual(errors, [], f"Full pipeline schema errors: {[e.message for e in errors]}")
        self.assertEqual(handoff["processing_status"]["company_comparison"], "ok")
        self.assertEqual(handoff["external_api_status"], {"naver_trend": "ok", "naver_news": "ok", "kipris": "ok"})
        self.assertTrue(_collect_source_refs(handoff).issubset(set(handoff["sources"].keys())))
        # Fact immutability: OldCart CS remains INACTIVE with original signal-backed discontinuation_reason
        oldcart_entry = next(c for c in handoff["similar_companies"] if c["name"] == "OldCart CS")
        self.assertEqual(oldcart_entry["operating_status"], "INACTIVE")
        self.assertEqual(oldcart_entry["discontinuation_reason"]["status"], "documented")
        self.assertEqual(oldcart_entry["comparison_json"]["commonalities"], ["이커머스 고객지원 자동화"])

        # Partial failure / KIPRIS timeout + NAVER ok must still validate cleanly
        ext_timeout = {
            "external_api_status": {"naver_trend": "ok", "naver_news": "timeout", "kipris": "timeout"},
            "trend_snapshot": ext_ok["trend_snapshot"],
            "market_news": [],
            "patent_search": {
                "queries": [{"keyword": "리뷰 감성분석", "status": "timeout", "match_count": None}],
                "total_unique_matches": None,
                "items": [],
            },
            "sources": {"trend:naver-datalab": ext_ok["sources"]["trend:naver-datalab"]},
        }
        with patch("analyses.services.orchestrator.get_text_embedding", return_value=self.idea_vec), patch(
            "analyses.services.orchestrator.fetch_external_evidence", return_value=ext_timeout
        ), patch("analyses.services.comparator.chat_json", return_value=None):
            report2, _ = run_idea_analysis(self.version, force_refresh=True)

        handoff2 = report2.track_a_handoff
        errors2 = sorted(self.validator.iter_errors(handoff2), key=lambda e: list(e.path))
        self.assertEqual(errors2, [], f"Timeout pipeline schema errors: {[e.message for e in errors2]}")
        self.assertEqual(handoff2["external_api_status"], {"naver_trend": "ok", "naver_news": "timeout", "kipris": "timeout"})
        self.assertIsNone(handoff2["patent_search"]["total_unique_matches"])
        self.assertEqual(handoff2["patent_search"]["items"], [])

    def test_word_boundary_tag_inference_prevents_substring_misclassification(self):
        self.assertEqual(infer_canonical_tags(["retail"]), {"Commerce/Platform"})
        self.assertEqual(infer_canonical_tags(["analytics"]), {"Data/Analytics"})
        self.assertEqual(
            infer_canonical_tags([], "Predictive AI analytics for e-commerce retail"),
            {"AI/ML", "Data/Analytics", "Commerce/Platform"},
        )

    def test_ai01_invalid_nested_types_and_b2b2c_fallback_do_not_crash(self):
        self.assertEqual(_infer_customer_type("B2B2C 플랫폼"), "B2B2C")
        malformed_ai01 = {
            "structured_keywords": {
                "core_keywords": [{"bad": "dict"}, "이커머스 리뷰"],
                "industry_tags": "AI/ML",
                "target_customer_type": ["B2B"],
                "revenue_model": {"type": "SUBSCRIPTION"},
            },
            "search_queries": {
                "patent_queries": "not-a-list",
                "trend_queries": [True, "쇼핑몰"],
            },
            "missing_fields": "none",
        }
        with patch("analyses.services.structurer.chat_json", return_value=malformed_ai01):
            result = structure_idea_version(self.version)
        self.assertFalse(result["is_fallback"])
        self.assertIn(result["structured_keywords"]["target_customer_type"], {"B2B", "B2C", "B2B2C", "B2G", "UNKNOWN"})
        self.assertIn("이커머스 리뷰", result["structured_keywords"]["core_keywords"])

    def test_restructure_clears_embedding_and_force_refresh_recomputes_it(self):
        stale_vec = _unit_vector({2: 1.0}).tolist()
        self.version.embedding_vector = stale_vec
        self.version.save(update_fields=["embedding_vector"])

        changed_ai01 = {
            "structured_keywords": {
                "core_keywords": ["새로운 키워드", "자동 응답"],
                "industry_tags": ["AI/ML", "SaaS/Cloud"],
                "target_customer_type": "B2B",
                "revenue_model": "SUBSCRIPTION",
            },
            "search_queries": {
                "patent_queries": ["자동 응답"],
                "trend_queries": ["SaaS"],
            },
            "missing_fields": [],
        }
        with patch("analyses.services.structurer.chat_json", return_value=changed_ai01):
            structure_idea_version(self.version)
        self.version.refresh_from_db()
        self.assertIsNone(self.version.embedding_vector)

        # Now populate an embedding and confirm force_refresh=True still calls get_text_embedding
        self.version.embedding_vector = stale_vec
        self.version.save(update_fields=["embedding_vector"])
        with patch("analyses.services.orchestrator.get_text_embedding", return_value=self.idea_vec) as mock_embed:
            run_idea_analysis(
                self.version,
                force_refresh=True,
                use_external_apis=False,
                use_ai_comparison=False,
            )
        self.assertEqual(mock_embed.call_count, 1)
        self.version.refresh_from_db()
        self.assertEqual(self.version.embedding_vector, self.idea_vec)

    def test_discontinuation_reason_and_status_verified_at_require_proper_signals(self):
        closed_company = StartupCompany.objects.create(
            source_name=StartupCompany.Source.KDB_NEXTROUND,
            external_id="999",
            company_name="테스트커머스B",
            description="이커머스 SaaS 플랫폼",
            operating_status=StartupCompany.OperatingStatus.CLOSED,
            source_url="https://example.com/999",
        )
        funding_news = CompanySignal.objects.create(
            company=closed_company,
            signal_type=CompanySignal.Kind.NAVER_NEWS,
            title="테스트커머스B 시리즈A 유치",
            summary="2022년 30억원 투자 유치 소식",
            source_name="NAVER_NEWS",
            source_url="https://news.example.com/funding",
        )
        reason_unverified = _build_discontinuation_reason(closed_company, [funding_news])
        self.assertEqual(reason_unverified["status"], "unverified")

        result = recommend_similar_companies(self.version, idea_embedding=None, candidate_threshold=0.0)
        cand = next((m for m in result.matches if m.company.pk == closed_company.pk), None)
        if cand is not None:
            handoff = build_track_a_handoff(
                self.version,
                RecommendationResult_stub := type(result)(
                    scoring_mode=result.scoring_mode,
                    scored_count=result.scored_count,
                    eligible_count=result.eligible_count,
                    matches=[cand],
                ),
            )
            _ = RecommendationResult_stub
            entry = handoff["similar_companies"][0]
            self.assertIsNone(entry["status_verified_at"])

        nts_sig = CompanySignal.objects.create(
            company=closed_company,
            signal_type=CompanySignal.Kind.NTS_STATUS,
            title="국세청 사업자 상태 조회",
            summary="폐업자(폐업일: 2025-11-01)로 확인됨",
            source_name="NTS_STATUS",
            raw_payload={"b_stt_cd": "03"},
        )
        reason_doc = _build_discontinuation_reason(closed_company, [funding_news, nts_sig])
        self.assertEqual(reason_doc["status"], "documented")
        self.assertEqual(reason_doc["evidence_type"], "public_filing")

    def test_structure_version_validation_and_ai_throttle(self):
        client = APIClient()
        client.force_authenticate(user=self.owner)
        for bad_version in (True, 1.7, 0, "abc"):
            res = client.post(
                f"/api/v1/ideas/{self.idea.pk}/structure/",
                {"version_no": bad_version},
                format="json",
            )
            self.assertEqual(res.status_code, 400, f"Expected 400 for {bad_version!r}, got {res.status_code}")

        with patch.dict(ScopedRateThrottle.THROTTLE_RATES, {"ai_analysis": "2/hour"}), patch(
            "analyses.services.structurer.chat_json", return_value=None
        ):
            cache.clear()
            self.assertEqual(client.post(f"/api/v1/ideas/{self.idea.pk}/structure/", {}, format="json").status_code, 200)
            self.assertEqual(client.post(f"/api/v1/ideas/{self.idea.pk}/structure/", {}, format="json").status_code, 200)
            throttled = client.post(f"/api/v1/ideas/{self.idea.pk}/structure/", {}, format="json")
            self.assertEqual(throttled.status_code, 429)

    def test_restructure_invalidates_cached_report_even_without_force_refresh(self):
        client = APIClient()
        client.force_authenticate(user=self.owner)
        ext_stub = {
            "external_api_status": {"naver_trend": "not_requested", "naver_news": "not_requested", "kipris": "not_requested"},
            "trend_snapshot": None,
            "market_news": [],
            "patent_search": {"queries": [], "total_unique_matches": None, "items": []},
            "sources": {},
        }
        with patch("analyses.services.orchestrator.get_text_embedding", return_value=self.idea_vec), patch(
            "analyses.services.orchestrator.fetch_external_evidence", return_value=ext_stub
        ), patch("analyses.services.orchestrator.enrich_company_comparisons", return_value="partial"):
            r1 = client.post(f"/api/v1/ideas/{self.idea.pk}/analyze/", {}, format="json")
            self.assertEqual(r1.status_code, 201)
            r1_id = r1.json()["report_id"]

            # Re-hit without changes -> cached=True
            r1_cached = client.post(f"/api/v1/ideas/{self.idea.pk}/analyze/", {}, format="json")
            self.assertEqual(r1_cached.status_code, 200)
            self.assertTrue(r1_cached.json()["cached"])
            self.assertEqual(r1_cached.json()["report_id"], r1_id)

            # Re-structure keywords -> regular analyze (force_refresh=false) must create new report
            new_ai01 = {
                "structured_keywords": {
                    "core_keywords": ["신규 핀테크", "결제 자동화"],
                    "industry_tags": ["FinTech", "SaaS/Cloud"],
                    "target_customer_type": "B2B",
                    "revenue_model": "TRANSACTION",
                },
                "search_queries": {"patent_queries": ["결제 자동화"], "trend_queries": ["핀테크"]},
                "missing_fields": [],
            }
            with patch("analyses.services.structurer.chat_json", return_value=new_ai01):
                structure_idea_version(self.version)

            r2 = client.post(f"/api/v1/ideas/{self.idea.pk}/analyze/", {"force_refresh": False}, format="json")
            self.assertEqual(r2.status_code, 201)
            self.assertFalse(r2.json()["cached"])
            self.assertNotEqual(r2.json()["report_id"], r1_id)
            self.assertEqual(AnalysisReport.objects.filter(idea_version=self.version).count(), 2)

    def test_analyze_cache_hit_and_invalid_400_do_not_consume_throttle_quota(self):
        client = APIClient()
        client.force_authenticate(user=self.owner)
        ext_stub = {
            "external_api_status": {"naver_trend": "not_requested", "naver_news": "not_requested", "kipris": "not_requested"},
            "trend_snapshot": None,
            "market_news": [],
            "patent_search": {"queries": [], "total_unique_matches": None, "items": []},
            "sources": {},
        }
        with patch.dict(ScopedRateThrottle.THROTTLE_RATES, {"ai_analysis": "1/hour"}), patch(
            "analyses.services.orchestrator.get_text_embedding", return_value=self.idea_vec
        ), patch("analyses.services.orchestrator.fetch_external_evidence", return_value=ext_stub), patch(
            "analyses.services.orchestrator.enrich_company_comparisons", return_value="partial"
        ):
            cache.clear()
            # Invalid 400 calls must NOT consume quota
            for _ in range(3):
                self.assertEqual(
                    client.post(f"/api/v1/ideas/{self.idea.pk}/structure/", {"version_no": True}, format="json").status_code,
                    400,
                )
            # First real analyze succeeds (consumes the 1/hour slot)
            first = client.post(f"/api/v1/ideas/{self.idea.pk}/analyze/", {}, format="json")
            self.assertEqual(first.status_code, 201)

            # Cached 200 hits must NOT trigger 429 even with quota 1/hour exhausted
            for _ in range(3):
                cached_res = client.post(f"/api/v1/ideas/{self.idea.pk}/analyze/", {}, format="json")
                self.assertEqual(cached_res.status_code, 200)
                self.assertTrue(cached_res.json()["cached"])

            # Next fresh force_refresh call hits 429
            throttled = client.post(f"/api/v1/ideas/{self.idea.pk}/analyze/", {"force_refresh": True}, format="json")
            self.assertEqual(throttled.status_code, 429)

    def test_rename_rebuilds_analysis_and_preserves_report_history(self):
        client = APIClient()
        client.force_authenticate(user=self.owner)
        url = f"/api/v1/ideas/{self.idea.pk}/"
        old_title = self.idea.title
        self.version.embedding_vector = self.idea_vec
        self.version.save(update_fields=["embedding_vector"])
        options = dict(use_live_embedding=False, use_external_apis=False, use_ai_comparison=False)
        first, _ = run_idea_analysis(self.version, **options)
        self.assertEqual(client.patch(url, {"title": old_title}, format="json").status_code, 200)
        self.version.refresh_from_db()
        self.assertTrue(run_idea_analysis(self.version, **options)[1])
        extra = IdeaVersion.objects.create(
            idea=self.idea, version_no=2, structured_keywords={"core_keywords": ["old"]},
            embedding_vector=self.idea_vec,
        )
        self.assertEqual(client.patch(url, {"title": "새 제목"}, format="json").status_code, 200)
        for version in (self.version, extra):
            version.refresh_from_db()
            self.assertIsNone(version.embedding_vector)
            self.assertEqual(version.structured_keywords, {})
            self.assertEqual(version.search_queries, {})
            self.assertEqual(version.missing_fields, [])
        old = client.get(f"/api/v1/reports/{first.pk}/").json()
        self.assertEqual(old["idea_title"], old_title)
        self.assertEqual(old["track_a_handoff"]["idea"]["title"], old_title)
        second, cached = run_idea_analysis(self.version, **options)
        self.assertFalse(cached)
        self.assertNotEqual(first.pk, second.pk)
        self.assertEqual(second.track_a_handoff["idea"]["title"], "새 제목")
        self.assertTrue(run_idea_analysis(self.version, **options)[1])

    def test_closure_denials_and_prevention_are_not_evidence(self):
        company = StartupCompany(operating_status="INACTIVE")
        for summary in (
            "회사는 서비스 종료 계획이 없다고 밝혔다.",
            "파산 예방을 위한 컨설팅 사업을 시작했다.",
            "폐업했다는 소문을 부인했다.",
            "The company has not shut down.",
        ):
            with self.subTest(summary=summary):
                signal = CompanySignal(signal_type="NAVER_NEWS", title="기업 소식", summary=summary)
                self.assertEqual(_build_discontinuation_reason(company, [signal])["status"], "unverified")

    def test_closure_prevention_news_is_not_misclassified_as_documented_closure(self):
        closed_company = StartupCompany.objects.create(
            source_name=StartupCompany.Source.KDB_NEXTROUND,
            external_id="998",
            company_name="세이퍼테크",
            description="소상공인 매장 리스크 모니터링 SaaS",
            operating_status=StartupCompany.OperatingStatus.CLOSED,
            source_url="https://example.com/998",
        )
        prevention_news = CompanySignal.objects.create(
            company=closed_company,
            signal_type=CompanySignal.Kind.NAVER_NEWS,
            title="세이퍼테크, 소상공인 폐업 예방 솔루션 투자 유치",
            summary="소상공인 폐업 예방 솔루션 고도화를 위해 시드 투자를 유치했다.",
            source_name="NAVER_NEWS",
            source_url="https://news.example.com/998",
        )
        res = _build_discontinuation_reason(closed_company, [prevention_news])
        self.assertEqual(res["status"], "unverified")


    def _offline_report(self):
        return run_idea_analysis(
            self.version, use_live_embedding=False, use_external_apis=False, use_ai_comparison=False,
        )[0]

    def test_pipeline_retries_same_snapshot_and_protects_completed_results(self):
        original = self._offline_report()
        client = APIClient()
        client.force_authenticate(user=self.owner)
        url = f"/api/v1/ideas/{self.idea.pk}/analyze/"
        with patch("analyses.track_b.storage.calculate_saved_report", side_effect=RuntimeError("private")):
            failure = client.post(url, {}, format="json")
        self.assertEqual(failure.status_code, 503, failure.data)
        self.assertNotIn("private", str(failure.data))
        original.refresh_from_db()
        self.assertEqual((original.status, original.track_b_status), ("TRACK_A_COMPLETED", "FAILED"))
        with patch("analyses.services.orchestrator.fetch_external_evidence") as fetch:
            response = client.post(url, {}, format="json")
            fetch.assert_not_called()
        self.assertEqual(response.status_code, 201, response.data)
        self.assertEqual(response.data["report_id"], original.pk)
        self.assertEqual(response.data["status"], "COMPLETED")
        self.assertEqual(self.version.reports.count(), 1)
        published = client.get(f"/api/v1/reports/{original.pk}/track-b/").data["result"]
        self.assertEqual(published["component_status"]["final_report"], "COMPLETED")
        self.assertEqual(published["source_report"]["status"], "COMPLETED")
        detail = client.get(f"/api/v1/reports/{original.pk}/")
        self.assertTrue(detail.data["result_is_current"])
        self.assertEqual(len(detail.data["risk_assessments"]), 5)
        self.assertIsNone(detail.data["overall_score"])
        self.assertEqual(detail.data["track_a_handoff"], original.track_a_handoff)
        self.assertEqual(detail.data["market_tech_analysis"]["ai04_status"], "fallback")
        self.assertEqual(client.post(url, {}, format="json").status_code, 200)
        self.assertEqual(client.post(f"/api/v1/reports/{original.pk}/track-b/",
                                     {"force_refresh": True}, format="json").status_code, 409)

    def test_pipeline_rejects_stale_snapshot_after_ai_and_resumes(self):
        from analyses.services.report_builder import finalize_report
        from analyses.track_b.storage import TrackBConflict, store_saved_report
        original = self._offline_report()

        def recompute(*args, **kwargs):
            store_saved_report(original.pk, requester_id=self.owner.pk, force_refresh=True,
                               programs_requested=True)
            return None

        with patch("analyses.services.report_builder.chat_json", side_effect=recompute):
            with self.assertRaises(TrackBConflict):
                finalize_report(original, requester_id=self.owner.pk)
        original.refresh_from_db()
        self.assertEqual(original.status, "TRACK_A_COMPLETED")
        self.assertEqual(original.track_b_status, "COMPLETED")
        final = finalize_report(original, requester_id=self.owner.pk)
        self.assertEqual(final.status, "COMPLETED")
        self.assertEqual(final.pk, original.pk)

    def test_highlights_require_a_unique_phrase_in_the_matching_summary(self):
        from analyses.services.report_builder import _summary_highlights

        phrase = "다음 분석에도 돈을 내는지"
        text = f"읽고 만족하는 데서 그치지 않고 {phrase} 확인하세요."
        summaries = {"market": text, "risks": text + text}
        self.assertEqual(_summary_highlights({"market": phrase, "risks": phrase}, summaries),
                         {"market": phrase})
        for value in (None, [], {"market": []}, {"market": "분석에도 돈"},
                      {"market": "다음 구매를 하는지"}, {"market": "확인하세요."}):
            self.assertEqual(_summary_highlights(value, summaries), {})

    def test_ai04_uses_only_server_sources_and_task_titles(self):
        from analyses.services.ai_client import REPORT_MODEL
        from analyses.services.report_builder import finalize_report
        original = self._offline_report()

        def draft(system, raw, **kwargs):
            payload = json.loads(raw)
            self.assertNotIn("applicant_context", raw)
            self.assertNotIn("idea_embedding", raw)
            self.assertEqual(kwargs["model"], REPORT_MODEL)
            ref = next(iter(payload["VERIFIED_FACT"]))
            return {"executive_summary": "판매자가 반복 문의에 쓰는 시간이 관건입니다. 고객 반응은 아직 확인되지 않았습니다. 판매자에게 가장 최근에 받은 문의를 물어보세요.", "overall_score": 100,
                    "highlights": {"executive_summary": "반복 문의에 쓰는 시간이 관건입니다", "market": "허위", "other": "허위"},
                    "score_breakdown": {"market": 100},
                    "verified_facts": [{"source_ref": "program:999999", "text": "허위"}],
                    "evaluation_rationale": [
                        {"criterion": "market", "source_ref": "program:999999", "impact": "긍정"},
                        {"criterion": "differentiation", "source_ref": ref, "fact": "허위", "impact": "중립"}],
                    "risk_interpretations": [{"risk_type": "INVALID", "hypothesis_detail": "허위"}],
                    "roadmap_summary": [{"task_key": "unknown", "task": "허위", "phase": "1개월"}]}

        with patch("analyses.services.report_builder.chat_json", side_effect=draft):
            final = finalize_report(original, requester_id=self.owner.pk)
        self.assertEqual(final.ai_model_used.split("+").count(REPORT_MODEL), 1)
        self.assertEqual(final.market_tech_analysis["highlights"], {
            "executive_summary": "반복 문의에 쓰는 시간이 관건입니다",
        })
        self.assertEqual(final.executive_summary, "판매자가 반복 문의에 쓰는 시간이 관건입니다. 고객 반응은 아직 확인되지 않았습니다. 판매자에게 가장 최근에 받은 문의를 물어보세요.")
        self.assertIsNone(final.overall_score)
        self.assertNotIn("허위", str([final.evaluation_rationale, final.market_tech_analysis, final.roadmap_summary]))
        self.assertNotIn("program:999999", str(final.evaluation_rationale))
        self.assertTrue(any(r.get("impact") == "중립" and r.get("source_ref") for r in final.evaluation_rationale))


    def test_async_analysis_owned_progress_retry_and_cache(self):
        from analyses import jobs
        from analyses.models import AnalysisJob
        client = APIClient()
        client.force_authenticate(self.owner)
        url = f"/api/v1/ideas/{self.idea.pk}/analyze/"
        headers = {"HTTP_PREFER": "respond-async"}
        with patch("analyses.jobs.schedule") as schedule:
            with self.captureOnCommitCallbacks(execute=True):
                first = client.post(url, {}, format="json", **headers)
            self.assertEqual(first.status_code, 202, first.data)
            pk = first.data["job_id"]
            schedule.assert_called_once_with(pk)
            self.assertEqual(client.post(url, {}, format="json", **headers).data["job_id"], pk)
            self.assertEqual(client.post(url, {}, format="json").status_code, 409)
            self.assertEqual(client.delete(f"/api/v1/ideas/{self.idea.pk}/").status_code, 409)
            client.force_authenticate(self.other)
            self.assertEqual(client.get("/api/v1/analysis-jobs/").data, [])
            client.force_authenticate(self.owner)
            self.assertEqual(client.get("/api/v1/analysis-jobs/").data[0]["status"], "QUEUED")
        with patch("analyses.jobs.run_idea_analysis", side_effect=RuntimeError("test")):
            jobs.execute(pk)
        self.assertEqual(client.get("/api/v1/analysis-jobs/").data[0]["status"], "FAILED")
        retry = client.post(url, {}, format="json", **headers)
        self.assertEqual(retry.status_code, 202)
        self.assertNotEqual(pk, retry.data["job_id"])
        seen = []
        def local(version, *, progress, **kwargs):
            def record(stage):
                progress(stage)
                seen.append(AnalysisJob.objects.get(version=version).stage)
            return run_idea_analysis(version, progress=record, use_live_embedding=False,
                                     use_external_apis=False, use_ai_comparison=False, **kwargs)
        with patch("analyses.jobs.run_idea_analysis", side_effect=local):
            jobs.execute(retry.data["job_id"])
            jobs.execute(retry.data["job_id"])
        self.assertEqual(seen, ["COMPANIES", "MARKET"])
        done = client.get("/api/v1/analysis-jobs/").data[0]
        self.assertEqual(done["status"], "COMPLETED", done)
        self.assertEqual(done["report_id"], self.version.reports.get().pk)
        cached = client.post(url, {}, format="json", **headers)
        self.assertEqual(cached.status_code, 200)
        self.assertTrue(cached.data["cached"])
        failed = client.post(url, {"force_refresh": True}, format="json", **headers)
        with patch("analyses.jobs.run_idea_analysis", side_effect=RuntimeError("refresh")):
            jobs.execute(failed.data["job_id"])
        pending = client.post(url, {}, format="json", **headers)
        self.assertEqual(pending.status_code, 202)
        self.assertTrue(AnalysisJob.objects.get(pk=pending.data["job_id"]).force_refresh)
        self.assertEqual(self.version.reports.get().pk, done["report_id"])


class AIPrivacyTests(TestCase):
    @patch.dict("os.environ", {"GMS_API_KEY": "test-only", "AI_MODEL_BASIC": "", "AI_MODEL_ANALYSIS": "", "AI_MODEL_REPORT": ""})
    @patch("analyses.services.ai_client.OpenAI")
    def test_model_options_and_disabled_model(self, client):
        import analyses.services.ai_client as ai_client
        from analyses.services.ai_client import ANALYSIS_MODEL, DEFAULT_CHAT_MODEL, REPORT_MODEL, chat_json
        chat = client.return_value.chat.completions.create
        chat.return_value.choices[0].message.content = "{}"
        self.assertEqual(ai_client._configured_model("AI_MODEL_BASIC", "gpt-6-luna"), "gpt-6-luna")
        self.assertEqual(ai_client._configured_model("AI_MODEL_ANALYSIS", "gpt-4o"), "gpt-4o")
        self.assertEqual(ai_client._configured_model("AI_MODEL_REPORT", "gpt-6.1-sol"), "gpt-6.1-sol")
        self.assertEqual(DEFAULT_CHAT_MODEL, "gpt-6-luna")
        self.assertEqual(ANALYSIS_MODEL, "gpt-4o")
        self.assertEqual(REPORT_MODEL, "gpt-6.1-sol")
        chat_json("JSON", "input")
        self.assertEqual(chat.call_args.kwargs["model"], DEFAULT_CHAT_MODEL)
        for model, effort in [("gpt-6-luna", "none"), ("gpt-6.1-sol", "low")]:
            self.assertEqual(chat_json("JSON", "input", model=model), {})
            params = chat.call_args.kwargs
            self.assertEqual(params["reasoning_effort"], effort)
            self.assertGreaterEqual(params["max_completion_tokens"], 800)
            self.assertNotIn("max_tokens", params)
            self.assertNotIn("temperature", params)
        self.assertEqual(chat_json("JSON", "input", model="gpt-4o", max_tokens=500, temperature=0.0), {})
        params = chat.call_args.kwargs
        self.assertEqual(params["model"], "gpt-4o")
        self.assertEqual(params["max_tokens"], 500)
        self.assertEqual(params["temperature"], 0.0)
        self.assertNotIn("reasoning_effort", params)
        self.assertNotIn("max_completion_tokens", params)
        chat.reset_mock()
        self.assertIsNone(chat_json("JSON", "input", model="gpt-6-astra"))
        chat.assert_not_called()

    @patch.dict("os.environ", {"GMS_API_KEY": "test-only"})
    @patch("analyses.services.ai_client.OpenAI")
    def test_chat_and_embedding_mask_sensitive_text_without_breaking_json(self, client):
        from analyses.services.ai_client import chat_json, get_text_embedding
        text = "010-1234-5678 000101-3123456 test@example.org https://example.org/path"
        request = json.dumps({"text": text, "field": "유지"}, ensure_ascii=False)
        chat = client.return_value.chat.completions.create
        chat.return_value.choices[0].message.content = "{}"
        chat_json("system", request)
        masked = json.loads(chat.call_args.kwargs["messages"][1]["content"])
        self.assertEqual(masked, {"text": " ".join(["[REDACTED]"] * 4), "field": "유지"})
        embed = client.return_value.embeddings.create
        embed.return_value.data[0].embedding = [1.0] * 512
        get_text_embedding(text)
        self.assertEqual(embed.call_args.kwargs["input"], masked["text"])


class EvaluationPolicyTests(TestCase):
    def test_five_weights_hold_and_explicit_none(self):
        from analyses.services.evaluation import evaluate
        from analyses.track_b.risks import TITLES
        a = {"idea": {"revenue_model": "월 구독"}}
        rows = {key: {"risk_type": key, "status": "NO_GAP_FOUND", "severity": None,
                      "evidence_fact": "근거", "evidence_refs": [], "missing_evidence": []} for key in TITLES}
        rows["COMPETITION_OVERLAP"].update(status="CONFIRMED_GAP", severity="HIGH")
        rows["TECH_VALIDATION_GAP"].update(status="CONFIRMED_GAP", severity="LOW")
        rows["FUNDING_GAP"].update(status="CONFIRMED_GAP", severity="MEDIUM")
        answers = {"has_mvp": {"answer_status": "ANSWERED", "value": True},
                   "market_validation.price_is_core": {"answer_status": "ANSWERED", "value": True},
                   "market_validation.price_validated": {"answer_status": "NONE", "value": None}}
        b = {"input_snapshot": {"responses": answers}, "risk_assessments": list(rows.values())}
        scores, total, _ = evaluate(a, b)
        self.assertEqual(scores, {"market": 100, "differentiation": 62.5, "tech_readiness": 75,
                                  "business_model": 50, "execution_readiness": 75})
        self.assertEqual(total, 74)
        answers["has_mvp"] = {"answer_status": "NONE", "value": None}
        self.assertEqual(evaluate(a, b)[0]["execution_readiness"], 50)
        answers["has_mvp"]["answer_status"] = "UNKNOWN"
        scores, total, _ = evaluate(a, b)
        self.assertIsNone(total)
        self.assertIsNone(scores["execution_readiness"])
        self.assertEqual(scores["market"], 100)
        rows["TECH_DIFF_REVIEW"].update(status="NEEDS_REVIEW")
        self.assertIsNone(evaluate(a, b)[0]["differentiation"])
