from copy import deepcopy
from datetime import date
import json
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError as ModelValidationError
from django.db import IntegrityError, transaction
from django.test import TestCase
from rest_framework.test import APIClient

from analyses.models import AnalysisReport
from analyses.services.orchestrator import run_idea_analysis
from analyses.track_b import storage
from analyses.track_b.contracts import RiskInputError
from analyses.track_b.models import ActionRecommendation, IdeaRiskGap
from analyses.track_b.service import calculate_saved_report
from analyses.test_track_b_programs import NOW, program, review
from datasets.models import SupportProgram
from ideas.models import IdeaVersion

CALCULATE = "analyses.track_b.storage.calculate_saved_report"


def answer(value):
    return {"answer_status": "ANSWERED", "value": value}


class TrackBStorageAPITests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.owner = get_user_model().objects.create_user(username="storage-owner", startup_stage="PRE_STARTUP")
        cls.other = get_user_model().objects.create_user(username="storage-other", startup_stage="EARLY")

    def setUp(self):
        self.client = APIClient()
        self.client.force_authenticate(self.owner)
        response = self.client.post("/api/v1/ideas/", {
            "title": "테스트 문의 분류", "problem_statement": "반복 문의 수작업 처리",
            "solution_summary": "문의 자동 분류", "target_customer": "소규모 온라인 판매자",
            "preparation_stage": "IDEA", "has_mvp": False, "has_funding_need": True,
            "applicant_context": {"business_region": "광주", "team_size": 3, "founded_on": None},
            "supplemental_inputs": {"responses": {
                "funding.step": answer("시제품 시험"), "funding.period": answer("2027년 1월"),
                "funding.purpose": answer("기능 시험"), "funding.currency": answer("KRW"),
                "funding.estimated_cost": answer(5000000), "funding.available_budget": answer(3000000),
                "funding.blocking_next_step": answer(True), "program_opt_in": answer(False),
            }},
        }, format="json")
        self.assertEqual(response.status_code, 201, response.data)
        self.version = IdeaVersion.objects.get(idea_id=response.data["id"], version_no=1)
        self.report, _ = run_idea_analysis(
            self.version, use_live_embedding=False, use_external_apis=False, use_ai_comparison=False,
        )
        self.url = f"/api/v1/reports/{self.report.pk}/track-b/"
        self.risks_url = f"/api/v1/reports/{self.report.pk}/risks/"
        self.tasks_url = f"/api/v1/reports/{self.report.pk}/recommendations/"

    def store(self, **body):
        response = self.client.post(self.url, body, format="json")
        self.assertIn(response.status_code, (200, 201), response.data)
        return response

    def completion(self, row, value=True):
        return self.client.patch(f"/api/v1/recommendations/{row.pk}/", {"is_completed": value}, format="json")

    def first_task(self):
        return ActionRecommendation.objects.filter(report=self.report, is_active=True).first()

    def calculated(self):
        return calculate_saved_report(self.report, requester_id=self.owner.pk, programs_requested=False, now=NOW)

    def test_get_before_run_is_unknown_not_zero(self):
        for url in (self.url, self.risks_url, self.tasks_url):
            data = self.client.get(url).data
            self.assertFalse(data["result_available"])
            self.assertFalse(data["result_is_current"])
            self.assertEqual(data["track_b_status"], "NOT_STARTED")
            for key in ("risk_gaps", "risk_assessments", "recommendations"):
                if key in data:
                    self.assertIsNone(data[key])

    def test_store_saved_inputs_risks_and_tasks_without_finalizing_report(self):
        original = deepcopy(self.report.track_a_handoff)
        data = self.store().data
        self.assertEqual(data["status"], "TRACK_A_COMPLETED")
        self.assertEqual(data["track_b_status"], "COMPLETED")
        self.assertTrue(data["result_available"])
        self.assertTrue(data["result_is_current"])
        self.assertEqual(len(data["risk_assessments"]), 5)
        self.assertTrue(any(r["risk_type"] == "FUNDING_GAP" for r in data["risk_gaps"]))
        self.assertTrue(data["recommendations"])
        for row in ActionRecommendation.objects.filter(report=self.report):
            self.assertIsNone(row.relevance_score)
            if row.risk_gap_id:
                self.assertEqual(row.risk_gap.report_id, self.report.pk)
        self.report.refresh_from_db()
        self.assertEqual(self.report.track_a_handoff, original)
        self.assertIsNone(self.report.overall_score)
        self.assertEqual(data["result"]["component_status"]["persistence"], "COMPLETED")
        self.assertEqual(data["result"]["component_status"]["final_report"], "NOT_RUN")

    def test_repeat_uses_saved_result_and_same_task_ids(self):
        first = self.store().data
        with patch(CALCULATE, side_effect=AssertionError("must use cache")):
            response = self.store()
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.data["cached"])
        self.assertEqual(first["recommendations"], response.data["recommendations"])

    def test_checkbox_idempotent_true_and_clear_false(self):
        self.store()
        row = self.first_task()
        first = self.completion(row)
        self.assertEqual(first.status_code, 200)
        self.assertTrue(first.data["is_completed"])
        stamp = first.data["completed_at"]
        self.assertIsNotNone(stamp)
        self.assertEqual(self.completion(row).data["completed_at"], stamp)
        cleared = self.completion(row, False)
        self.assertFalse(cleared.data["is_completed"])
        self.assertIsNone(cleared.data["completed_at"])

    def test_get_and_cached_post_use_live_checkbox_not_snapshot_defaults(self):
        self.store()
        row = self.first_task()
        self.completion(row)
        for data in (self.client.get(self.url).data, self.store().data):
            for rows in (data["recommendations"], data["result"]["recommendations"]):
                task = next(t for t in rows if t["id"] == row.pk)
                self.assertTrue(task["is_completed"])

    def test_force_refresh_preserves_same_work_and_completion(self):
        self.store()
        row = self.first_task()
        stamp = self.completion(row).data["completed_at"]
        old_ids = list(self.report.recommendations.values_list("pk", flat=True))
        data = self.store(force_refresh=True).data
        self.assertFalse(data["cached"])
        self.assertEqual(old_ids, list(self.report.recommendations.values_list("pk", flat=True)))
        row.refresh_from_db()
        self.assertTrue(row.is_completed)
        self.assertEqual(row.completed_at.isoformat(), stamp)

    def test_changed_work_is_new_unchecked_revision_with_history(self):
        self.store()
        row = self.first_task()
        self.completion(row)
        result = self.calculated()
        changed = next(t for t in result["recommendations"] if t["task_key"] == row.task_key)
        changed["completion_conditions"].append("새 검증 범위 기록")
        with patch(CALCULATE, return_value=result):
            self.store(force_refresh=True)
        row.refresh_from_db()
        self.assertFalse(row.is_active)
        self.assertTrue(row.is_completed)
        active = self.report.recommendations.get(task_key=row.task_key, is_active=True)
        self.assertNotEqual(active.pk, row.pk)
        self.assertFalse(active.is_completed)
        self.assertIsNone(active.completed_at)
        self.assertEqual(self.completion(row).status_code, 409)
        history = self.client.get(self.tasks_url + "?include_inactive=true").data["recommendations"]
        self.assertEqual({t["id"] for t in history}, set(self.report.recommendations.values_list("pk", flat=True)))

    def test_removed_work_retains_completion_but_leaves_current_list(self):
        self.store()
        row = self.first_task()
        self.completion(row)
        result = self.calculated()
        result["recommendations"] = [t for t in result["recommendations"] if t["task_key"] != row.task_key]
        with patch(CALCULATE, return_value=result):
            self.store(force_refresh=True)
        row.refresh_from_db()
        self.assertFalse(row.is_active)
        self.assertTrue(row.is_completed)
        current_ids = {r["id"] for r in self.client.get(self.tasks_url).data["recommendations"]}
        self.assertNotIn(row.pk, current_ids)

    def test_returning_to_same_work_reuses_its_original_completion(self):
        self.store()
        row = self.first_task()
        self.completion(row)
        original = self.calculated()
        changed = deepcopy(original)
        next(t for t in changed["recommendations"] if t["task_key"] == row.task_key)["description"] += " 새 범위"
        for result in (changed, original):
            with patch(CALCULATE, return_value=result):
                self.store(force_refresh=True)
        row.refresh_from_db()
        self.assertTrue(row.is_active)
        self.assertTrue(row.is_completed)

    def test_first_failure_is_failed_unknown_and_retryable(self):
        with patch(CALCULATE, side_effect=RuntimeError("private-provider-details")):
            with self.assertLogs("analyses.track_b.api", level="ERROR") as logs:
                response = self.client.post(self.url, {}, format="json")
        self.assertEqual(response.status_code, 503)
        self.assertNotIn("private-provider-details", json.dumps(response.data) + str(logs.output))
        self.report.refresh_from_db()
        self.assertEqual(self.report.track_b_status, "FAILED")
        self.assertEqual(self.report.track_b_result, {})
        self.assertFalse(self.report.recommendations.exists())
        self.assertIsNone(self.client.get(self.risks_url).data["risk_gaps"])
        self.assertEqual(self.store().status_code, 201)

    def test_invalid_saved_input_returns_safe_400_and_no_partial_rows(self):
        with patch(CALCULATE, side_effect=RiskInputError("SAVED_INPUT_REQUIRES_CONFIRMATION")):
            response = self.client.post(self.url, {}, format="json")
        self.assertEqual(response.status_code, 400)
        self.report.refresh_from_db()
        self.assertEqual(self.report.track_b_status, "FAILED")
        self.assertFalse(self.report.risk_gaps.exists())

    def test_refresh_failure_after_writes_rolls_back_snapshot_rows_and_progress(self):
        self.store()
        row = self.first_task()
        self.completion(row)
        self.report.refresh_from_db()
        original = deepcopy(self.report.track_b_result)
        rows = list(self.report.recommendations.values())
        persist = storage._persist

        def fail_after_writes(*args, **kwargs):
            persist(*args, **kwargs)
            raise RuntimeError("transaction-test")

        with patch("analyses.track_b.storage._persist", side_effect=fail_after_writes):
            with self.assertLogs("analyses.track_b.api", level="ERROR"):
                response = self.client.post(self.url, {"force_refresh": True}, format="json")
        self.assertEqual(response.status_code, 503)
        self.report.refresh_from_db()
        self.assertEqual(self.report.track_b_result, original)
        self.assertEqual(self.report.track_b_status, "COMPLETED")
        self.assertEqual(list(self.report.recommendations.values()), rows)

    def test_initial_failure_after_writes_rolls_back_all_children(self):
        persist = storage._persist

        def fail(*args, **kwargs):
            persist(*args, **kwargs)
            raise RuntimeError("rollback")

        with patch("analyses.track_b.storage._persist", side_effect=fail):
            with self.assertLogs("analyses.track_b.api", level="ERROR"):
                response = self.client.post(self.url, {}, format="json")
        self.assertEqual(response.status_code, 503)
        self.assertFalse(IdeaRiskGap.objects.exists())
        self.assertFalse(ActionRecommendation.objects.exists())
        self.report.refresh_from_db()
        self.assertEqual(self.report.track_b_result, {})
        self.assertEqual(self.report.track_b_status, "FAILED")

    def test_anonymous_cannot_read_produce_or_complete(self):
        self.client.force_authenticate(None)
        for method, url, body in (
            ("get", self.url, None), ("post", self.url, {}), ("get", self.risks_url, None),
            ("get", self.tasks_url, None), ("patch", "/api/v1/recommendations/1/", {"is_completed": True}),
        ):
            response = getattr(self.client, method)(url, body, format="json")
            self.assertEqual(response.status_code, 401)

    def test_other_owner_gets_404_for_every_private_endpoint(self):
        self.store()
        row = self.first_task()
        self.client.force_authenticate(self.other)
        for method, url, body in (
            ("get", self.url, None), ("post", self.url, {}), ("get", self.risks_url, None),
            ("get", self.tasks_url, None),
            ("patch", f"/api/v1/recommendations/{row.pk}/", {"is_completed": True}),
        ):
            response = getattr(self.client, method)(url, body, format="json")
            self.assertEqual(response.status_code, 404)

    def test_strict_boolean_completion_and_unknown_fields(self):
        self.store()
        row = self.first_task()
        for body in (
            {}, {"is_completed": None}, {"is_completed": 1}, {"is_completed": "true"},
            {"is_completed": True, "report_id": self.report.pk},
            {"is_completed": True, "completed_at": NOW.isoformat()},
            {"is_completed": True, "risk_gap_id": 123},
        ):
            response = self.client.patch(f"/api/v1/recommendations/{row.pk}/", body, format="json")
            self.assertEqual(response.status_code, 400, body)
        row.refresh_from_db()
        self.assertFalse(row.is_completed)

    def test_client_cannot_supply_calculation_or_status_or_fk(self):
        for body in (
            {"force_refresh": 1}, {"force_refresh": "false"}, {"programs_requested": None},
            {"programs_requested": "true"}, {"risk_gaps": []}, {"status": "COMPLETED"},
            {"recommendations": []}, {"requester_id": self.other.pk},
        ):
            response = self.client.post(self.url, body, format="json")
            self.assertEqual(response.status_code, 400, body)
        self.report.refresh_from_db()
        self.assertEqual(self.report.track_b_status, "NOT_STARTED")

    def test_final_report_is_readable_cached_and_checkbox_editable_but_not_recalculated(self):
        self.store()
        self.report.refresh_from_db()
        self.report.status = "COMPLETED"
        self.report.save(update_fields=["status"])
        self.assertTrue(self.store().data["cached"])
        self.assertEqual(self.client.post(self.url, {"force_refresh": True}, format="json").status_code, 409)
        self.assertEqual(self.completion(self.first_task()).status_code, 200)
        self.report.refresh_from_db()
        self.assertEqual(self.report.status, "COMPLETED")

    def test_not_ready_report_is_409_and_does_not_start_track_b(self):
        self.report.status = "PENDING"
        self.report.save(update_fields=["status"])
        self.assertEqual(self.client.post(self.url, {}, format="json").status_code, 409)
        self.report.refresh_from_db()
        self.assertEqual(self.report.track_b_status, "NOT_STARTED")

    def test_source_change_is_detected_and_draft_recalculates(self):
        self.store()
        self.report.refresh_from_db()
        old_hash = self.report.track_b_result["source_fingerprint"]
        self.report.track_a_handoff["generated_at"] = "2026-12-18T12:01:00+09:00"
        self.report.save(update_fields=["track_a_handoff"])
        data = self.client.get(self.url).data
        self.assertTrue(data["result_available"])
        self.assertFalse(data["result_is_current"])
        data = self.store().data
        self.assertFalse(data["cached"])
        self.assertNotEqual(old_hash, data["result"]["source_fingerprint"])

    def test_live_profile_change_does_not_rewrite_historical_context(self):
        self.store()
        get_user_model().objects.filter(pk=self.owner.pk).update(startup_stage="GROWTH")
        self.assertTrue(self.store().data["cached"])
        self.assertTrue(self.client.get(self.url).data["result_is_current"])

    def test_new_report_does_not_inherit_previous_report_completion(self):
        self.store()
        self.completion(self.first_task())
        other_report, _ = run_idea_analysis(
            self.version, force_refresh=True, use_live_embedding=False,
            use_external_apis=False, use_ai_comparison=False,
        )
        self.assertNotEqual(other_report.pk, self.report.pk)
        stored, _ = storage.store_saved_report(other_report.pk, requester_id=self.owner.pk)
        self.assertTrue(stored.recommendations.exists())
        self.assertFalse(stored.recommendations.filter(is_completed=True).exists())

    def test_successful_zero_risks_and_tasks_are_empty_arrays(self):
        result = self.calculated()
        for risk in result["risk_assessments"]:
            risk.update(status="NO_GAP_FOUND", severity=None)
        result.update(risk_gaps=[], recommendations=[])
        with patch(CALCULATE, return_value=result):
            data = self.store().data
        self.assertTrue(data["result_available"])
        self.assertEqual(data["risk_gaps"], [])
        self.assertEqual(data["recommendations"], [])

    def test_cross_version_result_is_rejected(self):
        result = self.calculated()
        result["idea_version_id"] += 999
        with patch(CALCULATE, return_value=result):
            response = self.client.post(self.url, {}, format="json")
        self.assertEqual(response.status_code, 400)
        self.assertFalse(ActionRecommendation.objects.exists())

    def test_program_fk_and_original_metadata_are_saved_and_not_read_from_mutable_program(self):
        p = program()
        resource = SupportProgram.objects.create(
            source_name=p["source_name"], external_id=p["external_id"], title=p["title"],
            program_category="FUNDING", target_stage="PRE_STARTUP",
        )
        p["id"] = resource.pk
        result = calculate_saved_report(
            self.report, requester_id=self.owner.pk, programs_requested=True,
            program_snapshots=[p], condition_reviews={p["id"]: review(p)}, now=NOW,
        )
        self.assertEqual(len(result["program_recommendations"]), 1)
        with patch(CALCULATE, return_value=result):
            self.store(programs_requested=True)
        row = self.report.recommendations.get(support_program=resource, is_active=True)
        self.assertEqual(row.details["support_program_snapshot"]["title"], p["title"])
        resource.title = "나중에 달라진 제목"
        resource.save(update_fields=["title"])
        with patch("analyses.track_b.api.timezone.localdate", return_value=date(2027, 1, 1)):
            data = self.client.get(self.tasks_url).data
        task = next(t for t in data["recommendations"] if t["id"] == row.pk)
        self.assertEqual(task["support_program_snapshot"]["title"], p["title"])
        self.assertIsNotNone(task["deadline_note"])
        resource.delete()
        row.refresh_from_db()
        self.assertIsNone(row.support_program_id)
        self.assertEqual(row.details["support_program_snapshot"]["support_program_id"], p["id"])

    def test_same_program_id_with_wrong_source_is_rejected(self):
        p = program()
        resource = SupportProgram.objects.create(source_name="KSTARTUP", external_id="different", title=p["title"])
        p["id"] = resource.pk
        result = calculate_saved_report(
            self.report, requester_id=self.owner.pk, programs_requested=True,
            program_snapshots=[p], condition_reviews={p["id"]: review(p)}, now=NOW,
        )
        with patch(CALCULATE, return_value=result):
            response = self.client.post(self.url, {"programs_requested": True}, format="json")
        self.assertEqual(response.status_code, 400)
        self.assertFalse(ActionRecommendation.objects.exists())

    def test_model_rejects_cross_report_risk(self):
        self.store()
        row = self.first_task()
        another = AnalysisReport.objects.create(idea_version=self.version, status="TRACK_A_COMPLETED")
        gap = another.risk_gaps.create(
            risk_type="FUNDING_GAP", severity="MEDIUM", title="별도 보고서", evidence_fact="가상",
            hypothesis_detail="가상", priority_rank=1,
        )
        row.risk_gap = gap
        with self.assertRaises(ModelValidationError):
            row.clean()

    def test_database_constraints_block_inconsistent_completion_and_duplicate_active_keys(self):
        self.store()
        row = self.first_task()
        for values in (
            {"is_completed": True, "completed_at": None},
            {"is_completed": False, "completed_at": NOW},
            {"relevance_score": 1.1},
        ):
            with self.assertRaises(IntegrityError), transaction.atomic():
                ActionRecommendation.objects.filter(pk=row.pk).update(**values)
        row.pk = None
        row.task_fingerprint = "f" * 64
        with self.assertRaises(IntegrityError), transaction.atomic():
            row.save(force_insert=True)

    def test_invalid_history_query_is_400(self):
        self.assertEqual(self.client.get(self.tasks_url + "?include_inactive=1").status_code, 400)

    def test_explicit_program_choice_changes_draft_result(self):
        self.store(programs_requested=False)
        response = self.store(programs_requested=True)
        self.assertFalse(response.data["cached"])
        self.assertEqual(response.data["result"]["component_status"]["program_recommendations"], "COMPLETED")

    def test_deleting_idea_cascades_report_risks_and_tasks(self):
        self.store()
        self.version.idea.delete()
        self.assertFalse(AnalysisReport.objects.filter(pk=self.report.pk).exists())
        self.assertFalse(IdeaRiskGap.objects.exists())
        self.assertFalse(ActionRecommendation.objects.exists())

    def test_priority_and_explanation_changes_keep_completed_work(self):
        self.store()
        row = self.first_task()
        self.completion(row)
        result = self.calculated()
        task = next(t for t in result["recommendations"] if t["task_key"] == row.task_key)
        task.update(priority_rank=99, match_reason="검토 근거 보완")
        with patch(CALCULATE, return_value=result):
            self.store(force_refresh=True)
        row.refresh_from_db()
        self.assertTrue(row.is_active)
        self.assertTrue(row.is_completed)
        self.assertEqual(row.priority_rank, 99)
        self.assertEqual(row.match_reason, "검토 근거 보완")

    def test_risk_becomes_unconfirmed_without_creating_fake_gap(self):
        self.store()
        row = self.report.recommendations.get(task_key="funding-budget", is_active=True)
        self.assertIsNotNone(row.risk_gap_id)
        result = self.calculated()
        next(r for r in result["risk_assessments"] if r["risk_type"] == "FUNDING_GAP").update(
            status="NEEDS_REVIEW", severity=None,
        )
        result["risk_gaps"] = [r for r in result["risk_gaps"] if r["risk_type"] != "FUNDING_GAP"]
        next(t for t in result["recommendations"] if t["task_key"] == row.task_key).update(
            risk_type=None, severity=None,
        )
        with patch(CALCULATE, return_value=result):
            self.store(force_refresh=True)
        row.refresh_from_db()
        self.assertIsNone(row.risk_gap_id)
        self.assertFalse(self.report.risk_gaps.filter(risk_type="FUNDING_GAP").exists())

    def test_final_report_blocks_choice_change_and_changed_source_recalculation(self):
        self.store(programs_requested=False)
        self.report.refresh_from_db()
        self.report.status = "COMPLETED"
        self.report.save(update_fields=["status"])
        response = self.client.post(self.url, {"programs_requested": True}, format="json")
        self.assertEqual(response.status_code, 409)
        self.report.track_a_handoff["generated_at"] = "2026-12-18T12:01:00+09:00"
        self.report.save(update_fields=["track_a_handoff"])
        self.assertFalse(self.client.get(self.url).data["result_is_current"])
        self.assertEqual(self.client.post(self.url, {}, format="json").status_code, 409)

    def test_compare_does_not_treat_an_unrun_real_relation_as_zero(self):
        from ideas.services import _extract_high_risks
        self.assertIsNone(_extract_high_risks(self.report))

    def test_compare_can_distinguish_confirmed_zero_high_risks(self):
        from ideas.services import _extract_high_risks
        result = self.calculated()
        for row in result["risk_assessments"]:
            row.update(status="NO_GAP_FOUND", severity=None)
        result.update(risk_gaps=[], recommendations=[])
        with patch(CALCULATE, return_value=result):
            self.store()
        self.report.refresh_from_db()
        self.assertEqual(_extract_high_risks(self.report), [])

    def test_compare_does_not_count_a_stale_saved_result(self):
        from ideas.services import _extract_high_risks
        self.store()
        self.report.refresh_from_db()
        self.report.track_a_handoff["generated_at"] = "2026-12-18T12:01:00+09:00"
        self.assertIsNone(_extract_high_risks(self.report))
