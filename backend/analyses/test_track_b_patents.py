from copy import deepcopy
import json
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.test import SimpleTestCase, TestCase

from analyses import test_track_b_storage as storage_fixtures
from analyses.models import AnalysisReport
from analyses.test_track_b_programs import NOW
from analyses.track_b.contracts import IDEA_FIELDS, IDENTITY, ROOT
from analyses.track_b.patents import (
    PATENT_PLAN_VERSION, attach_patent_tasks, bind_reviews_to_patents, build_patent_plan,
)
from analyses.track_b.recommendations import build_recommendations, order_tasks
from analyses.track_b.risks import diagnose_risks
from analyses.track_b.service import calculate_saved_report
from analyses.track_b.storage import store_saved_report, task_fingerprint
from datasets.models import PatentRecord


class PatentTaskPlanningTests(SimpleTestCase):
    def setUp(self):
        self.track = json.loads((ROOT / "docs/source/track-a-handoff.example.json").read_text(encoding="utf-8"))
        self.template = deepcopy(self.track["patent_search"]["items"][0])
        self.source = deepcopy(self.track["sources"][self.template["source_ref"]])
        self.inputs = {
            **{key: self.track[key] for key in IDENTITY},
            "idea": {key: deepcopy(self.track["idea"][key]) for key in IDEA_FIELDS},
            "supplemental_inputs": {},
        }
        self.set_patents(1)

    def set_patents(self, count, *, lookup="ok", total=None):
        items = []
        for index in range(count):
            item = deepcopy(self.template)
            item.update(patent_id=200 + index, source_ref=f"patent:{200 + index}",
                        application_no=f"DEV-PATENT-{index}", matched_queries=["리뷰 분류"])
            items.append(item)
            self.track["sources"][item["source_ref"]] = deepcopy(self.source)
        self.track["patent_search"] = {
            "queries": [{"keyword": "리뷰 분류", "status": lookup, "match_count": count if lookup == "ok" else None}],
            "total_unique_matches": count if total is None else total, "items": items,
        }
        self.track["external_api_status"]["kipris"] = lookup
        self.records = [{"id": p["patent_id"], "application_no": p["application_no"], "source_name": "KIPRIS_PLUS"}
                        for p in items]

    def reviews(self, *, status="CONFIRMED_RELATED", indexes=None):
        items = self.track["patent_search"]["items"]
        selected = range(len(items)) if indexes is None else indexes
        return {"items": [{
            "application_no": items[index]["application_no"], "status": status,
            "core_function": "리뷰 분류", "evidence_quote": items[index]["abstract"],
            "comparison_basis": "리뷰의 유형을 분류하는 기능과 처리 방식을 비교해요.",
            "source_refs": [items[index]["source_ref"]],
        } for index in selected]}

    def plan(self, reviews=None):
        bound = bind_reviews_to_patents(self.track, reviews, self.records)
        self.last_risks = diagnose_risks(self.track, self.inputs, patent_relevance=bound, generated_at=NOW)
        return build_patent_plan(self.track, self.last_risks, self.records)

    def full(self, *, reviews=None):
        self.plan(reviews)
        resources = build_recommendations(
            self.last_risks, {**{k: self.track[k] for k in IDENTITY}, "facts": {}}, [],
            programs_requested=False, idea_text="리뷰 분류", now=NOW,
        )
        return {
            **self.last_risks, "recommendations": resources["recommendations"],
            "recommendation_fingerprint": resources["input_fingerprint"],
            "component_status": {**self.last_risks["component_status"], **resources["component_status"]},
        }

    def test_unreviewed_patent_gets_candidate_task_and_no_fake_risk(self):
        plan = self.plan()
        self.assertEqual(len(plan["tasks"]), 1)
        task = plan["tasks"][0]
        self.assertEqual(task["patent_id"], 200)
        self.assertIsNone(task["risk_type"])
        self.assertIsNone(task["relevance_score"])
        self.assertEqual(task["patent_review_status"], "UNREVIEWED")
        self.assertIn("관련성 확인", task["title"])
        self.assertEqual(plan["patent_review_summary"]["related_unique_count"], 0)
        self.assertEqual(plan["patent_review_summary"]["relevance_review_status"], "NOT_STARTED")

    def test_one_related_patent_is_provided_without_inventing_a_gap(self):
        plan = self.plan(self.reviews())
        self.assertEqual(plan["tasks"][0]["patent_review_status"], "CONFIRMED_RELATED")
        self.assertIsNone(plan["tasks"][0]["risk_type"])
        risk = next(r for r in self.last_risks["risk_assessments"] if r["risk_type"] == "TECH_DIFF_REVIEW")
        self.assertEqual(risk["status"], "NO_GAP_FOUND")
        self.assertEqual(plan["patent_review_summary"]["related_unique_count"], 1)

    def test_three_related_patents_connect_to_confirmed_medium_gap(self):
        self.set_patents(3)
        plan = self.plan(self.reviews())
        self.assertEqual(len(plan["tasks"]), 3)
        self.assertTrue(all(t["risk_type"] == "TECH_DIFF_REVIEW" and t["severity"] == "MEDIUM"
                            for t in plan["tasks"]))

    def test_missing_record_is_not_looked_up_by_title_or_application_number(self):
        self.records[0]["id"] = 999
        plan = self.plan(self.reviews())
        self.assertEqual(plan["tasks"], [])
        self.assertEqual(plan["patent_checks"][0]["linkage_status"], "MISSING_RECORD")
        self.assertEqual(plan["patent_review_summary"]["related_unique_count"], 0)

    def test_id_with_different_application_number_is_not_linked_or_counted(self):
        self.records[0]["application_no"] = "DIFFERENT"
        plan = self.plan(self.reviews())
        self.assertEqual(plan["tasks"], [])
        self.assertEqual(plan["patent_checks"][0]["linkage_status"], "IDENTITY_MISMATCH")
        risk = next(r for r in self.last_risks["risk_assessments"] if r["risk_type"] == "TECH_DIFF_REVIEW")
        self.assertEqual(risk["metrics"]["related_unique_count"], 0)
        self.assertEqual(risk["status"], "NEEDS_REVIEW")

    def test_source_name_must_match_real_kipris_record(self):
        for target in ("record", "source"):
            with self.subTest(target=target):
                self.set_patents(1)
                if target == "record":
                    self.records[0]["source_name"] = "UNVERIFIED"
                else:
                    self.track["sources"]["patent:200"]["source_name"] = "UNVERIFIED"
                plan = self.plan(self.reviews())
                self.assertEqual(plan["tasks"], [])
                self.assertEqual(plan["patent_checks"][0]["linkage_status"], "IDENTITY_MISMATCH")

    def test_repeated_patent_merges_search_keywords_once(self):
        repeated = deepcopy(self.track["patent_search"]["items"][0])
        repeated["matched_queries"] = ["다른 검색어"]
        self.track["patent_search"]["items"].append(repeated)
        plan = self.plan()
        self.assertEqual(len(plan["tasks"]), 1)
        self.assertEqual(plan["tasks"][0]["patent_snapshot"]["matched_queries"], ["다른 검색어", "리뷰 분류"])
        self.assertEqual(plan["patent_review_summary"]["delivered_unique_count"], 1)

    def test_same_application_number_with_different_ids_is_conflict(self):
        repeated = deepcopy(self.track["patent_search"]["items"][0])
        repeated.update(patent_id=999, source_ref="patent:999")
        self.track["patent_search"]["items"].append(repeated)
        self.track["sources"]["patent:999"] = deepcopy(self.source)
        plan = self.plan()
        self.assertEqual(plan["tasks"], [])
        self.assertEqual(plan["patent_checks"][0]["linkage_status"], "SOURCE_CONFLICT")

    def test_same_id_with_different_application_numbers_is_conflict(self):
        repeated = deepcopy(self.track["patent_search"]["items"][0])
        repeated["application_no"] = "DIFFERENT"
        self.track["patent_search"]["items"].append(repeated)
        self.track["patent_search"]["total_unique_matches"] = 2
        plan = self.plan()
        self.assertEqual(plan["tasks"], [])
        self.assertTrue(all(c["linkage_status"] == "SOURCE_CONFLICT" for c in plan["patent_checks"]))

    def test_contradictory_abstracts_are_not_silently_overwritten(self):
        repeated = deepcopy(self.track["patent_search"]["items"][0])
        repeated["abstract"] = "서로 다른 설명"
        self.track["patent_search"]["items"].append(repeated)
        self.assertEqual(self.plan()["patent_checks"][0]["linkage_status"], "SOURCE_CONFLICT")

    def test_grounded_not_related_is_not_recommended(self):
        plan = self.plan(self.reviews(status="NOT_RELATED"))
        self.assertEqual(plan["tasks"], [])
        self.assertEqual(plan["patent_checks"][0]["task_status"], "NOT_RELATED")
        self.assertEqual(plan["patent_review_summary"]["relevance_review_status"], "COMPLETE")

    def test_unsupported_related_claim_stays_unreviewed(self):
        reviews = self.reviews()
        reviews["items"][0]["evidence_quote"] = "원문에 없는 인용"
        plan = self.plan(reviews)
        self.assertEqual(plan["tasks"][0]["patent_review_status"], "UNREVIEWED")
        self.assertIsNone(plan["tasks"][0]["risk_type"])

    def test_complete_coverage_replaces_overlapping_generic_patent_task(self):
        full = self.full()
        attached = attach_patent_tasks(full, self.track, self.records, now=NOW)
        self.assertNotIn("patent-comparison", {t["task_key"] for t in attached["recommendations"]})
        self.assertEqual(sum(t["patent_id"] is not None for t in attached["recommendations"]), 1)

    def test_partial_coverage_keeps_a_task_for_unseen_scope(self):
        self.track["patent_search"]["total_unique_matches"] = 4
        full = self.full()
        result = attach_patent_tasks(full, self.track, self.records, now=NOW)
        generic = next(t for t in result["recommendations"] if t["task_key"] == "patent-comparison")
        self.assertEqual(generic["title"], "특허 검색 범위·남은 근거 확인")
        self.assertEqual(result["patent_review_summary"]["source_coverage_status"], "PARTIAL")

    def test_successful_zero_and_failed_lookup_remain_different(self):
        self.set_patents(0)
        plan = self.plan()
        self.assertEqual(plan["tasks"], [])
        self.assertEqual(plan["patent_review_summary"]["source_coverage_status"], "COMPLETE")
        self.assertEqual(plan["patent_review_summary"]["search_unique_count"], 0)
        self.set_patents(0, lookup="timeout")
        self.track["patent_search"]["total_unique_matches"] = None
        plan = self.plan()
        self.assertEqual(plan["patent_review_summary"]["source_coverage_status"], "UNAVAILABLE")
        self.assertIsNone(plan["patent_review_summary"]["search_unique_count"])
        self.assertEqual(plan["patent_review_summary"]["relevance_review_status"], "NOT_STARTED")

    def test_local_fallback_does_not_claim_complete_search_coverage(self):
        self.track["external_api_status"]["kipris"] = "local_fallback"
        self.track["patent_search"]["queries"][0]["status"] = "local_fallback"
        self.assertEqual(self.plan()["patent_review_summary"]["source_coverage_status"], "PARTIAL")

    def test_five_task_limit_prioritizes_reviewed_references_and_keeps_deferred_count(self):
        self.set_patents(7)
        plan = self.plan(self.reviews(indexes=[6]))
        self.assertEqual(len(plan["tasks"]), 5)
        self.assertEqual(plan["tasks"][0]["patent_id"], 206)
        self.assertEqual(plan["patent_review_summary"]["deferred_task_count"], 2)
        self.assertEqual(sum(c["task_status"] == "DEFERRED" for c in plan["patent_checks"]), 2)

    def test_no_input_mutation_and_deterministic_order(self):
        full = self.full()
        original = deepcopy((full, self.track, self.records))
        first = attach_patent_tasks(full, self.track, self.records, now=NOW)
        second = attach_patent_tasks(full, self.track, list(reversed(self.records)), now=NOW)
        self.assertEqual(first, second)
        self.assertEqual((full, self.track, self.records), original)

    def test_meaningful_patent_evidence_change_changes_work_fingerprint(self):
        first = self.plan()["tasks"][0]
        second = deepcopy(first)
        second["patent_evidence_fingerprint"] = "f" * 64
        self.assertNotEqual(task_fingerprint(first), task_fingerprint(second))
        metadata = deepcopy(first)
        metadata["patent_snapshot"]["source"]["collected_at"] = "2026-12-19T00:00:00+09:00"
        self.assertEqual(task_fingerprint(first), task_fingerprint(metadata))

    def test_same_task_key_cannot_merge_different_patents(self):
        first = self.plan()["tasks"][0]
        second = deepcopy(first)
        second["patent_id"] += 1
        from analyses.track_b.contracts import RiskInputError
        with self.assertRaises(RiskInputError):
            order_tasks([first, second], NOW.date())


class SavedPatentTaskAPITests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.owner = get_user_model().objects.create_user(username="patent-owner", startup_stage="PRE_STARTUP")
        cls.other = get_user_model().objects.create_user(username="patent-other", startup_stage="EARLY")

    def setUp(self):
        storage_fixtures.TrackBStorageAPITests.setUp(self)
        self.patent = PatentRecord.objects.create(
            application_no="DEV-LOCAL-0001", title="가상 문의 분류 처리",
            abstract="문의 텍스트의 유형을 분류하고 결과를 표시하는 가상 시험 특허",
            source_name="KIPRIS_PLUS", detail_url="https://example.com/fictional-patent",
        )
        self.add_patents([self.patent])

    def add_patents(self, patents):
        handoff = deepcopy(self.report.track_a_handoff)
        items = []
        for row in patents:
            ref = f"patent:{row.pk}"
            handoff["sources"][ref] = {
                "source_name": row.source_name, "source_url": row.detail_url, "collected_at": NOW.isoformat(),
            }
            items.append({
                "patent_id": row.pk, "source_ref": ref, "application_no": row.application_no,
                "title": row.title, "abstract": row.abstract, "ipc_code": row.ipc_code,
                "applicant_name": row.applicant_name, "application_date": None,
                "legal_status": row.legal_status, "matched_queries": ["문의 분류"],
            })
        handoff["patent_search"] = {
            "queries": [{"keyword": "문의 분류", "status": "ok", "match_count": len(items)}],
            "total_unique_matches": len(items), "items": items,
        }
        handoff["external_api_status"]["kipris"] = "ok"
        self.report.track_a_handoff = handoff
        self.report.external_api_status = deepcopy(handoff["external_api_status"])
        self.report.save(update_fields=["track_a_handoff", "external_api_status"])

    def reviews(self):
        return {"items": [{
            "application_no": item["application_no"], "status": "CONFIRMED_RELATED",
            "core_function": "문의 분류", "evidence_quote": item["abstract"],
            "comparison_basis": "문의 분류의 입력과 처리 기능을 비교해요.", "source_refs": [item["source_ref"]],
        } for item in self.report.track_a_handoff["patent_search"]["items"]]}

    def post(self, **body):
        response = self.client.post(self.url, body, format="json")
        self.assertIn(response.status_code, (200, 201), response.data)
        return response

    def task(self):
        return self.report.recommendations.get(patent_id=self.patent.pk, is_active=True)

    def complete(self, row):
        response = self.client.patch(f"/api/v1/recommendations/{row.pk}/", {"is_completed": True}, format="json")
        self.assertEqual(response.status_code, 200, response.data)
        return response

    def test_public_saved_report_path_creates_real_patent_fk_and_snapshot(self):
        data = self.post().data
        self.assertEqual(data["result"]["patent_plan_version"], PATENT_PLAN_VERSION)
        row = self.task()
        self.assertEqual(row.action_type, "PATENT_REVIEW")
        self.assertIsNone(row.risk_gap_id)
        self.assertEqual(row.details["patent_snapshot"]["application_no"], self.patent.application_no)
        response = self.client.get(self.tasks_url).data
        self.assertEqual(response["patent_recommendations"][0]["patent_id"], self.patent.pk)
        self.assertEqual(response["patent_review_summary"]["related_unique_count"], 0)
        self.assertEqual(response["patent_review_summary"]["relevance_review_status"], "NOT_STARTED")

    def test_patent_checkbox_and_same_evidence_refresh_preserve_progress(self):
        self.post()
        row = self.task()
        stamp = self.complete(row).data["completed_at"]
        self.post(force_refresh=True)
        refreshed = self.task()
        self.assertEqual(refreshed.pk, row.pk)
        self.assertTrue(refreshed.is_completed)
        self.assertEqual(refreshed.completed_at.isoformat(), stamp)

    def test_trusted_related_review_changes_work_and_is_saved_without_fake_gap(self):
        self.post()
        old = self.task()
        self.complete(old)
        report, cached = store_saved_report(self.report.pk, requester_id=self.owner.pk, patent_relevance=self.reviews())
        self.assertFalse(cached)
        row = self.task()
        self.assertNotEqual(row.pk, old.pk)
        self.assertFalse(row.is_completed)
        self.assertIsNone(row.risk_gap_id)
        self.assertEqual(row.details["patent_review_status"], "CONFIRMED_RELATED")
        old.refresh_from_db()
        self.assertFalse(old.is_active)
        self.assertTrue(old.is_completed)
        self.assertEqual(report.track_b_result["patent_review_summary"]["related_unique_count"], 1)

    def test_identical_review_is_cached_and_force_refresh_reuses_review_on_unchanged_source(self):
        report, _ = store_saved_report(self.report.pk, requester_id=self.owner.pk, patent_relevance=self.reviews())
        row = self.task()
        self.complete(row)
        report, cached = store_saved_report(self.report.pk, requester_id=self.owner.pk, patent_relevance=self.reviews())
        self.assertTrue(cached)
        self.post(force_refresh=True)
        row.refresh_from_db()
        self.assertTrue(row.is_active)
        self.assertTrue(row.is_completed)
        self.assertEqual(row.details["patent_review_status"], "CONFIRMED_RELATED")

    def test_confirmed_patent_gap_is_connected_only_to_same_report(self):
        patents = [self.patent] + [PatentRecord.objects.create(
            application_no=f"DEV-LOCAL-000{i}", title=f"가상 문의 분류 {i}",
            abstract="문의 텍스트를 분류하는 가상 처리 방법", source_name="KIPRIS_PLUS",
        ) for i in (2, 3)]
        self.add_patents(patents)
        report, _ = store_saved_report(self.report.pk, requester_id=self.owner.pk, patent_relevance=self.reviews())
        risk = report.risk_gaps.get(risk_type="TECH_DIFF_REVIEW")
        self.assertEqual(risk.severity, "MEDIUM")
        tasks = report.recommendations.filter(patent_id__isnull=False, is_active=True)
        self.assertEqual(tasks.count(), 3)
        self.assertTrue(all(t.risk_gap_id == risk.pk and t.report_id == report.pk for t in tasks))

    def test_new_handoff_evidence_does_not_inherit_old_related_claim_or_completion(self):
        store_saved_report(self.report.pk, requester_id=self.owner.pk, patent_relevance=self.reviews())
        old = self.task()
        self.complete(old)
        self.report.refresh_from_db()
        self.report.track_a_handoff["patent_search"]["items"][0]["abstract"] = "변경된 시험 자료"
        self.report.save(update_fields=["track_a_handoff"])
        self.post()
        row = self.task()
        self.assertNotEqual(row.pk, old.pk)
        self.assertFalse(row.is_completed)
        self.assertEqual(row.details["patent_review_status"], "UNREVIEWED")
        old.refresh_from_db()
        self.assertFalse(old.is_active)
        self.assertTrue(old.is_completed)

    def test_mutable_record_text_does_not_rewrite_historical_patent(self):
        self.post()
        row = self.task()
        self.complete(row)
        self.patent.title = "나중에 달라진 제목"
        self.patent.abstract = "나중에 바뀐 초록"
        self.patent.save(update_fields=["title", "abstract"])
        self.post(force_refresh=True)
        row.refresh_from_db()
        self.assertTrue(row.is_completed)
        self.assertEqual(row.details["patent_snapshot"]["title"], "가상 문의 분류 처리")
        self.assertIn("가상 시험 특허", row.details["patent_snapshot"]["abstract"])

    def test_missing_record_deactivates_task_without_deleting_completed_history(self):
        self.post()
        row = self.task()
        self.complete(row)
        patent_id = self.patent.pk
        self.patent.delete()
        data = self.post(force_refresh=True).data
        self.assertEqual(data["patent_recommendations"], [])
        self.assertEqual(data["result"]["patent_checks"][0]["linkage_status"], "MISSING_RECORD")
        row.refresh_from_db()
        self.assertIsNone(row.patent_id)
        self.assertFalse(row.is_active)
        self.assertTrue(row.is_completed)
        self.assertEqual(row.details["patent_snapshot"]["patent_id"], patent_id)

    def test_mismatched_database_identity_cannot_confirm_related_risk(self):
        PatentRecord.objects.filter(pk=self.patent.pk).update(application_no="DIFFERENT-RECORD")
        report, _ = store_saved_report(self.report.pk, requester_id=self.owner.pk, patent_relevance=self.reviews())
        result = report.track_b_result
        self.assertEqual(result["patent_recommendations"], [])
        self.assertEqual(result["patent_review_summary"]["related_unique_count"], 0)
        self.assertEqual(result["patent_relevance"]["items"][0]["status"], "UNREVIEWED")

    def test_client_cannot_submit_related_claims_or_patent_ids_or_completion_time(self):
        for body in ({"patent_relevance": self.reviews()}, {"patent_id": self.patent.pk}):
            response = self.client.post(self.url, body, format="json")
            self.assertEqual(response.status_code, 400)
        self.post()
        row = self.task()
        response = self.client.patch(f"/api/v1/recommendations/{row.pk}/", {
            "is_completed": True, "patent_id": self.patent.pk,
        }, format="json")
        self.assertEqual(response.status_code, 400)

    def test_other_user_cannot_read_or_complete_patent_task(self):
        self.post()
        row = self.task()
        self.client.force_authenticate(self.other)
        self.assertEqual(self.client.get(self.tasks_url).status_code, 404)
        response = self.client.patch(f"/api/v1/recommendations/{row.pk}/", {"is_completed": True}, format="json")
        self.assertEqual(response.status_code, 404)

    def test_storage_rechecks_forged_task_patent_binding(self):
        result = calculate_saved_report(self.report, requester_id=self.owner.pk, programs_requested=False, now=NOW)
        task = next(t for t in result["recommendations"] if t["patent_id"] is not None)
        task["patent_id"] += 999
        with patch("analyses.track_b.storage.calculate_saved_report", return_value=result):
            response = self.client.post(self.url, {}, format="json")
        self.assertEqual(response.status_code, 400)
        self.assertFalse(self.report.recommendations.exists())

    def test_storage_rechecks_forged_patent_snapshot(self):
        result = calculate_saved_report(self.report, requester_id=self.owner.pk, programs_requested=False, now=NOW)
        result["patent_recommendations"][0]["patent_snapshot"]["title"] = "다른 특허로 바꾼 내용"
        with patch("analyses.track_b.storage.calculate_saved_report", return_value=result):
            response = self.client.post(self.url, {}, format="json")
        self.assertEqual(response.status_code, 400)
        self.assertFalse(self.report.recommendations.exists())

    def test_legacy_draft_snapshot_is_upgraded_without_duplicating_completed_work(self):
        self.post()
        row = self.task()
        self.complete(row)
        self.report.refresh_from_db()
        self.report.track_b_result.pop("patent_plan_version")
        self.report.save(update_fields=["track_b_result"])
        data = self.post().data
        self.assertFalse(data["cached"])
        row.refresh_from_db()
        self.assertTrue(row.is_active)
        self.assertTrue(row.is_completed)

    def test_final_report_is_not_rewritten_to_upgrade_patent_plan(self):
        self.post()
        self.report.refresh_from_db()
        self.report.track_b_result.pop("patent_plan_version")
        self.report.status = "COMPLETED"
        self.report.save(update_fields=["track_b_result", "status"])
        data = self.post().data
        self.assertTrue(data["cached"])
        self.report.refresh_from_db()
        self.assertNotIn("patent_plan_version", self.report.track_b_result)
        self.assertEqual(self.client.post(self.url, {"force_refresh": True}, format="json").status_code, 409)
