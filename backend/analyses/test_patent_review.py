from copy import deepcopy
from unittest.mock import patch

from django.http import Http404
from django.test import TestCase

from . import test_track_b_patents as fixtures
from .services.patent_review import review_patents
from .services.report_builder import finalize_report
from .track_b.storage import TrackBConflict, store_saved_report


class ReviewIntegrationTests(TestCase):
    add_patents = fixtures.SavedPatentTaskAPITests.add_patents

    def setUp(self):
        from django.contrib.auth import get_user_model
        self.owner = get_user_model().objects.create_user(username="review-owner", startup_stage="PRE_STARTUP")
        fixtures.SavedPatentTaskAPITests.setUp(self)
        self.version.core_technology = "문의 텍스트 유형 분류"
        self.version.save(update_fields=["core_technology"])
        self.handoff = self.report.track_a_handoff
        self.handoff["idea"]["core_technology"] = self.version.core_technology
        self.report.save(update_fields=["track_a_handoff"])
        self.row = {"id": 1, "status": "CONFIRMED_RELATED", "evidence": "1.1",
                    "basis": "문의 텍스트 유형 분류 기능이 초록의 처리 과정과 같다."}
        ai = patch("analyses.services.patent_review.chat_json", return_value={"items": [self.row]})
        self.chat = ai.start()
        self.addCleanup(ai.stop)
        summary = patch("analyses.services.report_builder.chat_json", return_value=None)
        summary.start()
        self.addCleanup(summary.stop)

    def finish(self):
        return finalize_report(self.report, requester_id=self.owner.pk)

    def test_final_report_uses_grounded_snapshot_and_reuses_cache(self):
        from .services.ai_client import ANALYSIS_MODEL
        original = deepcopy(self.handoff)
        result = self.finish()
        self.assertEqual(self.chat.call_args.kwargs["model"], ANALYSIS_MODEL)
        self.assertEqual(result.status, "COMPLETED")
        self.assertEqual(result.track_a_handoff, original)
        review = result.track_b_result["patent_relevance"]["items"][0]
        self.assertEqual(review["application_no"], self.patent.application_no)
        self.assertEqual(review["source_refs"], [f"patent:{self.patent.pk}"])
        self.assertEqual(review["evidence_quote"], self.patent.abstract)
        self.assertEqual(result.track_b_result["patent_review_summary"]["related_unique_count"], 1)
        self.assertIn("관련 1건", result.analysis_limitations)
        self.assertNotIn("검색 후보의 관련성은 미확인", result.analysis_limitations)
        self.assertEqual(self.finish().pk, result.pk)
        self.chat.assert_called_once()
        self.assertNotIn("applicant_context", self.chat.call_args.args[1])

    def test_partial_review_keeps_only_grounded_rows(self):
        from datasets.models import PatentRecord
        other = PatentRecord.objects.create(
            application_no="SECOND", title="별개 장치", abstract="고객 상담과 무관한 제조 설비의 센서 데이터를 측정하는 장치",
            source_name="KIPRIS_PLUS", detail_url="https://example.com/second",
        )
        self.add_patents([self.patent, other])
        self.chat.return_value = {"items": [self.row, {**self.row, "id": 2, "status": "NOT_RELATED"}]}
        result = self.finish()
        counts = result.track_b_result["patent_review_summary"]
        self.assertEqual((counts["reviewed_unique_count"], counts["related_unique_count"]), (1, 1))
        self.assertIn("미검토 1건", result.analysis_limitations)
        self.assertIsNone(result.score_breakdown["differentiation"])
        self.chat.assert_called_once()

    def test_unverified_claims_do_not_clear_risk(self):
        for reply in (None, [], {"items": [self.row, self.row]}, {"items": [None]},
                      *({"items": [{**self.row, **bad}]} for bad in (
                          {"id": True}, {"id": 7}, {"basis": ""}, {"evidence": "1.99"}, {"evidence": "2.1"}, {"status": "OTHER"},
                          {"evidence": "초록에 없는 근거를 인용한 잘못된 판단입니다."},
                          {"evidence": "분류"}, {"status": "NOT_RELATED", "evidence": ""}))):
            self.chat.return_value = reply
            self.assertIsNone(review_patents(self.handoff))
        self.chat.side_effect = TimeoutError()
        result = self.finish()
        self.assertEqual(result.status, "COMPLETED")
        self.assertEqual(result.track_b_result["patent_checks"][0]["review_status"], "UNREVIEWED")
        self.assertIsNone(result.score_breakdown["differentiation"])
        self.assertIsNone(result.overall_score)
        self.assertIn("관련 건수를 알 수 없어요", result.analysis_limitations)

    def test_long_abstract_preserves_contiguous_source_and_excludes_contacts(self):
        from .services.patent_review import _excerpts
        text = ("고객의 질의 의도를 분류하여 상담을 배정한다. " * 3
                + "상담 분류 처리 결과를 기록하고 " * 30
                + "\n담당자에게 연락하세요. sample@example.org")
        snippets = _excerpts(3, text)
        self.assertGreater(len(snippets), 3)
        for key, excerpt in snippets.items():
            self.assertTrue(key.startswith("3."))
            self.assertIn(excerpt, text)
            self.assertNotIn("@", excerpt)

    def test_owner_and_minimum_inputs_before_external_call(self):
        with self.assertRaises(Http404):
            finalize_report(self.report, requester_id=self.owner.pk + 1)
        empty = deepcopy(self.handoff)
        empty["idea"]["core_technology"] = None
        self.assertIsNone(review_patents(empty))
        empty = deepcopy(self.handoff)
        empty["patent_search"]["items"][0]["abstract"] = None
        self.assertIsNone(review_patents(empty))
        self.patent.delete()
        self.assertIsNone(review_patents(self.handoff))
        self.chat.assert_not_called()

    def test_existing_verified_review_is_preserved(self):
        self.row["status"] = "NOT_RELATED"
        reviews = review_patents(self.handoff)
        store_saved_report(self.report.pk, requester_id=self.owner.pk, patent_relevance=reviews)
        self.chat.reset_mock()
        result = self.finish()
        self.assertEqual(result.track_b_result["patent_relevance"], reviews)
        self.chat.assert_not_called()

    def test_parallel_update_during_review_is_not_overwritten(self):
        def update(*args, **kwargs):
            store_saved_report(self.report.pk, requester_id=self.owner.pk)
            return {"items": [self.row]}
        self.chat.side_effect = update
        with self.assertRaises(TrackBConflict):
            self.finish()
        self.report.refresh_from_db()
        self.assertEqual(self.report.status, "TRACK_A_COMPLETED")
        self.assertFalse(self.report.track_b_result["patent_relevance"]["items"])
