from copy import deepcopy
from datetime import datetime
import json
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.test import TestCase
from rest_framework.exceptions import PermissionDenied
from rest_framework.test import APIClient

from analyses.models import AnalysisReport
from analyses.services.orchestrator import run_idea_analysis
from analyses.track_b.contracts import RiskInputError
from analyses.track_b.programs import KST
from analyses.track_b.service import calculate_saved_report
from ideas.models import IdeaVersion

NOW = datetime(2026, 12, 18, 12, tzinfo=KST)


def answer(value, status="ANSWERED", **meta):
    return {"answer_status": status, "value": value, **meta}


class SavedTrackBTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.owner = get_user_model().objects.create_user(
            username="saved-owner", password="development-only-password", startup_stage="PRE_STARTUP")
        cls.other = get_user_model().objects.create_user(
            username="saved-other", password="development-only-password", startup_stage="EARLY")

    def setUp(self):
        self.client = APIClient()
        self.client.force_authenticate(self.owner)
        self.body = {
            "title": "쇼핑몰 문의 분류", "problem_statement": "반복 문의 수작업 처리",
            "solution_summary": "문의 자동 분류", "target_customer": "소규모 온라인 판매자",
            "preparation_stage": "IDEA", "has_mvp": None, "has_funding_need": None,
            "applicant_context": {"business_region": "광주", "founded_on": None, "team_size": 3},
            "supplemental_inputs": {"responses": {
                "has_funding_need": answer(None, "UNKNOWN", selected_option="COST_NOT_ESTIMATED"),
            }},
        }

    def make_report(self, body=None):
        response = self.client.post("/api/v1/ideas/", body or self.body, format="json")
        self.assertEqual(response.status_code, 201, response.data)
        version = IdeaVersion.objects.get(idea_id=response.data["id"], version_no=1)
        report, _ = run_idea_analysis(version, use_live_embedding=False, use_external_apis=False, use_ai_comparison=False)
        self.assertEqual(report.track_a_handoff["schema_version"], "1.1")
        return version, report

    def calculate(self, report, **kwargs):
        return calculate_saved_report(report, requester_id=self.owner.pk, now=NOW, program_snapshots=[], **kwargs)

    def funding_body(self):
        body = deepcopy(self.body)
        body["has_mvp"] = False
        body["has_funding_need"] = True
        body["supplemental_inputs"] = {"responses": {
            "funding.step": answer("시제품 시험"), "funding.period": answer("2027년 1월"),
            "funding.purpose": answer("기능 시험"), "funding.currency": answer("KRW"),
            "funding.estimated_cost": answer(5000000), "funding.available_budget": answer(3000000),
            "funding.blocking_next_step": answer(True), "program_opt_in": answer(False),
        }, "confirmed_fields": ["funding.estimated_cost", "funding.available_budget"]}
        return body

    def test_actual_create_track_a_and_null_answers_reach_risk_engine(self):
        version, report = self.make_report()
        original = deepcopy((report.track_a_handoff, version.supplemental_inputs, version.applicant_context))
        result = self.calculate(report)
        self.assertIsNone(result["input_snapshot"]["idea"]["has_mvp"])
        self.assertEqual(result["input_snapshot"]["responses"]["has_funding_need"]["answer_status"], "UNKNOWN")
        self.assertEqual(result["saved_input_adapter"]["response_mapping"]["has_funding_need"][0]["selected_option"], "COST_NOT_ESTIMATED")
        self.assertEqual(result["source_report"]["status"], "TRACK_A_COMPLETED")
        self.assertEqual(result["component_status"]["final_report"], "NOT_RUN")
        report.refresh_from_db()
        version.refresh_from_db()
        self.assertEqual((report.track_a_handoff, version.supplemental_inputs, version.applicant_context), original)
        self.assertEqual(report.track_b_status, "NOT_STARTED")
        self.assertIsNone(report.overall_score)

    def test_estimated_cost_alias_and_flat_answers_are_used(self):
        _, report = self.make_report(self.funding_body())
        result = self.calculate(report)
        funding = next(r for r in result["risk_assessments"] if r["risk_type"] == "FUNDING_GAP")
        self.assertEqual((funding["status"], funding["severity"], funding["metrics"]["shortfall_krw"]),
                         ("CONFIRMED_GAP", "HIGH", 2000000))
        self.assertEqual(result["saved_input_adapter"]["response_mapping"]["funding.expected_cost"][0]["stored_path"],
                         "funding.estimated_cost")
        self.assertEqual(result["component_status"]["program_recommendations"], "NOT_REQUESTED")

    def test_explicit_11_false_is_preserved_without_legacy_confirmation_list(self):
        body = deepcopy(self.body)
        body["has_mvp"] = body["has_funding_need"] = False
        body["supplemental_inputs"] = {}
        _, report = self.make_report(body)
        result = self.calculate(report)
        self.assertIs(result["input_snapshot"]["idea"]["has_mvp"], False)
        self.assertIs(result["input_snapshot"]["idea"]["has_funding_need"], False)

    def test_none_test_history_is_distinct_from_unknown(self):
        for state, expected in (("NONE", "CONFIRMED_GAP"), ("UNKNOWN", "NEEDS_REVIEW")):
            body = deepcopy(self.body)
            body["supplemental_inputs"]["responses"].update({
                "technical_validation.tested": answer(None, state),
                "technical_validation.core_function": answer("문의 분류"),
            })
            _, report = self.make_report(body)
            result = self.calculate(report)
            technical = next(r for r in result["risk_assessments"] if r["risk_type"] == "TECH_VALIDATION_GAP")
            self.assertEqual(technical["status"], expected)
            self.assertEqual(result["input_snapshot"]["responses"]["technical_validation.tested"]["answer_status"], state)

    def test_profile_change_uses_old_version_snapshot_and_new_version_keeps_new_stage(self):
        version, report = self.make_report()
        self.owner.startup_stage = "GROWTH"
        self.owner.save(update_fields=["startup_stage"])
        body = deepcopy(self.body)
        body.pop("title")
        response = self.client.post(f"/api/v1/ideas/{version.idea_id}/versions/", body, format="json")
        self.assertEqual(response.status_code, 201, response.data)
        latest = IdeaVersion.objects.get(idea_id=version.idea_id, version_no=2)
        self.assertEqual(latest.applicant_context["startup_stage"], "GROWTH")
        result = self.calculate(report)
        self.assertEqual(result["applicant_snapshot"]["facts"]["startup_stage"]["value"], "PRE_STARTUP")
        version.refresh_from_db()
        self.assertEqual(version.applicant_context["business_region"], "광주")

    def test_other_owner_is_rejected_before_calculation(self):
        _, report = self.make_report()
        with patch("analyses.track_b.service.diagnose_risks") as engine, self.assertRaises(PermissionDenied):
            calculate_saved_report(report, requester_id=self.other.pk)
        engine.assert_not_called()

    def test_incomplete_track_a_cannot_be_processed(self):
        _, report = self.make_report()
        report.status = "PENDING"
        with self.assertRaises(RiskInputError) as error:
            self.calculate(report)
        self.assertEqual(error.exception.code, "TRACK_A_NOT_READY")

    def test_mismatching_version_or_applicant_snapshot_is_not_merged(self):
        _, report = self.make_report()
        original = deepcopy(report.track_a_handoff)
        report.track_a_handoff["idea_version_id"] += 1
        with self.assertRaises(RiskInputError):
            self.calculate(report)
        report.track_a_handoff = original
        report.track_a_handoff["applicant_context"]["business_region"] = "서울"
        with self.assertRaises(RiskInputError) as error:
            self.calculate(report)
        self.assertEqual(error.exception.code, "APPLICANT_SNAPSHOT_MISMATCH")

    def test_conflicting_aliases_are_not_silently_chosen(self):
        body = self.funding_body()
        body["supplemental_inputs"]["responses"]["funding.expected_cost"] = answer(6000000)
        _, report = self.make_report(body)
        with self.assertRaises(RiskInputError) as error:
            self.calculate(report)
        self.assertEqual(error.exception.code, "ANSWER_ALIAS_CONFLICT")

    def test_unmapped_answers_remain_stored_but_are_not_copied_into_diagnosis(self):
        body = deepcopy(self.body)
        body["supplemental_inputs"]["responses"]["unrelated_private"] = answer("private-sentinel@example.test")
        version, report = self.make_report(body)
        result = self.calculate(report)
        self.assertNotIn("private-sentinel", json.dumps(result))
        self.assertEqual(result["saved_input_adapter"]["unmapped_response_count"], 1)
        version.refresh_from_db()
        self.assertEqual(version.supplemental_inputs["responses"]["unrelated_private"]["value"], "private-sentinel@example.test")

    def test_legacy_report_requires_new_analysis_without_upgrading_json(self):
        body = self.funding_body()
        _, report = self.make_report(body)
        report.track_a_handoff["schema_version"] = "1.0"
        with self.assertRaises(RiskInputError) as error:
            self.calculate(report)
        self.assertEqual(error.exception.code, "REPORT_REANALYSIS_REQUIRED")

    def test_actual_saved_programs_are_read_without_claiming_unreviewed_eligibility(self):
        from datasets.test_support_programs import apply
        from datasets.test_kstartup_collection import row
        from datasets.models import SupportProgram
        apply([row()])
        _, report = self.make_report()
        result = calculate_saved_report(report, requester_id=self.owner.pk, programs_requested=True, now=NOW)
        self.assertEqual(result["program_checks"][0]["eligibility_status"], "NEEDS_REVIEW")
        self.assertFalse(result["program_recommendations"])
        self.assertEqual(SupportProgram.objects.count(), 1)
        self.assertEqual(AnalysisReport.objects.get(pk=report.pk).track_b_status, "NOT_STARTED")

    def test_historical_title_uses_report_snapshot(self):
        version, report = self.make_report()
        version.idea.title = "현재의 다른 제목"
        version.idea.save(update_fields=["title"])
        result = self.calculate(report)
        self.assertEqual(result["input_snapshot"]["idea"]["title"], "쇼핑몰 문의 분류")

    def test_same_ids_with_changed_body_are_rejected(self):
        version, report = self.make_report()
        version.problem_statement = "다른 문제"
        version.save(update_fields=["problem_statement"])
        with self.assertRaises(RiskInputError) as error:
            self.calculate(report)
        self.assertEqual(error.exception.code, "IDEA_SNAPSHOT_MISMATCH")
