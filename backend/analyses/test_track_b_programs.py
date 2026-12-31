from copy import deepcopy
from datetime import datetime, timedelta, timezone
import json
from unittest.mock import patch

from django.test import SimpleTestCase, TestCase

from analyses.track_b.contracts import RiskInputError
from analyses.track_b.programs import (
    KST, availability, check_program, deadline_score, program_fingerprint, score_program,
    stage_fit, vector_similarity,
)
from analyses.track_b.recommendations import build_recommendations, order_tasks
from analyses.track_b.risks import TITLES

NOW = datetime(2026, 12, 18, 12, tzinfo=KST)
IDENTITY = {"idea_id": 12, "idea_version_id": 21, "version_no": 1}


def fact(value):
    return {"answer_status": "ANSWERED", "value": value}


def program(pk=1, **changes):
    value = {
        "id": pk, "source_name": "KSTARTUP", "external_id": str(pk), "title": "가상 AI 시제품 검증",
        "category": "FUNDING", "target_stage": "PRE_STARTUP",
        "start_date": "2026-12-01", "end_date": "2026-12-31", "always_open": False,
        "recruiting": "Y", "period_valid": True,
        "eligibility_text": "가상 조건: 예비창업자 / 광주 / 팀 1~5명 / 2025-01-01 이후 설립 / 운영 중 / AI 분야",
        "description": "AI 시제품 검증 비용", "hashtags": ["AI", "시제품"],
        "source_url": "https://example.com/fictional-program",
        "collected_at": "2026-12-18T09:00:00+09:00",
    }
    value.update(changes)
    return value


def condition(field="startup_stage", op="EQ", value="PRE_STARTUP", label="창업 단계", quote="예비창업자"):
    return {"field": field, "op": op, "value": value, "label": label, "evidence_quote": quote}


def review(p, conditions=None, status="COMPLETE"):
    return {
        "content_fingerprint": program_fingerprint(p), "status": status,
        "scope_quote": p["eligibility_text"],
        "conditions": [condition()] if conditions is None else conditions,
    }


def applicant(**changes):
    facts = {"startup_stage": fact("PRE_STARTUP"), "business_region": fact("광주"), "team_size": fact(3),
             "founded_on": fact("2025-01-01"), "requirement_operating": fact(True), "industry": fact("AI")}
    facts.update(changes)
    return {**IDENTITY, "facts": facts}


def risks(**states):
    rows = []
    for code in TITLES:
        state, severity = states.get(code, ("NO_GAP_FOUND", None))
        rows.append({"risk_type": code, "status": state, "severity": severity, "evidence_fact": "개발용 가상 진단"})
    return {
        **IDENTITY, "component_status": {"risk_diagnosis": "COMPLETED"}, "risk_assessments": rows,
        "input_fingerprint": "development-only",
        "input_snapshot": {"responses": {
            "funding.blocking_next_step": fact(True), "technical_validation.blocking_next_step": fact(False),
        }},
    }


def plan(ps, *, rr=None, ap=None, reviews=None, **kwargs):
    return build_recommendations(
        rr or risks(), ap or applicant(), ps,
        programs_requested=kwargs.pop("programs_requested", True),
        idea_text=kwargs.pop("idea_text", "AI 시제품 검증"), condition_reviews=reviews, now=NOW, **kwargs,
    )


class ProgramEligibilityTests(SimpleTestCase):
    def test_r14_closed_and_future_are_never_application_candidates(self):
        for changes, expected in (
            ({"end_date": "2026-12-17"}, "REFERENCE_ONLY"),
            ({"recruiting": "N"}, "REFERENCE_ONLY"),
            ({"start_date": "2026-12-19"}, "NOT_OPEN"),
        ):
            with self.subTest(changes=changes):
                p = program(**changes)
                result = check_program(p, applicant()["facts"], review=review(p), now=NOW)
                self.assertEqual(result["eligibility_status"], expected)

    def test_deadline_date_includes_today_but_exact_time_is_respected(self):
        p = program(end_date="2026-12-18")
        self.assertEqual(availability(p, NOW), "OPEN")
        self.assertEqual(check_program(p, {}, now=NOW)["deadline_precision"], "DATE_ONLY")
        p["deadline_at"] = "2026-12-18T11:59:00+09:00"
        self.assertEqual(availability(p, NOW), "CLOSED")
        self.assertEqual(check_program(p, {}, now=NOW)["eligibility_status"], "REFERENCE_ONLY")

    def test_korean_day_is_used_for_utc_inputs(self):
        p = program(end_date="2026-12-18")
        tomorrow_kst = datetime(2026, 12, 18, 15, 1, tzinfo=timezone.utc)
        self.assertEqual(availability(p, tomorrow_kst), "CLOSED")

    def test_unknown_period_is_not_always_open(self):
        for changes in ({"end_date": None}, {"recruiting": None}, {"period_valid": False},
                        {"start_date": "2027-01-01", "end_date": "2026-12-01"}):
            with self.subTest(changes=changes):
                p = program(**changes)
                self.assertEqual(check_program(p, {}, now=NOW)["eligibility_status"], "NEEDS_REVIEW")
        p = program(start_date=None, end_date=None, always_open=True)
        self.assertEqual(availability(p, NOW), "OPEN")

    def test_without_full_verified_condition_review_no_match(self):
        p = program()
        self.assertEqual(check_program(p, applicant()["facts"], now=NOW)["eligibility_status"], "NEEDS_REVIEW")
        self.assertEqual(check_program(p, applicant()["facts"], review=review(p, status="PARTIAL"), now=NOW)["eligibility_status"], "NEEDS_REVIEW")

    def test_region_unknown_is_not_eligible_and_unknown_is_not_reasked(self):
        p = program()
        rules = review(p, [condition("business_region", "EQ", "광주", "사업장 소재지", "광주")])
        for state, question_count in (("UNKNOWN", 0), ("UNANSWERED", 1), ("NONE", 0)):
            result = check_program(p, {"business_region": {"answer_status": state, "value": None}}, review=rules, now=NOW)
            self.assertEqual(result["eligibility_status"], "NEEDS_REVIEW")
            self.assertEqual(len(result["questions"]), question_count)
            if question_count:
                self.assertIn("광주", result["questions"][0])

    def test_known_disqualification_wins_over_other_missing_conditions(self):
        p = program()
        rules = review(p, [condition(), condition("business_region", "EQ", "광주", "사업장", "광주")])
        result = check_program(p, {"startup_stage": fact("GROWTH")}, review=rules, now=NOW)
        self.assertEqual(result["eligibility_status"], "INELIGIBLE")
        self.assertFalse(result["questions"])

    def test_types_of_explicit_conditions_and_inclusive_dates(self):
        p = program()
        rules = review(p, [
            condition(),
            condition("business_region", "IN", ["광주", "서울"], "사업장", "광주"),
            condition("industry", "NOT_IN", ["제외 분야"], "지원 분야", "AI 분야"),
            condition("team_size", "GTE", 1, "인원", "팀 1~5명"),
            condition("team_size", "LTE", 5, "인원", "팀 1~5명"),
            condition("founded_on", "GTE", "2025-01-01", "설립일", "2025-01-01 이후 설립"),
            condition("requirement_operating", "EQ", True, "운영 상태", "운영 중"),
        ])
        result = check_program(p, applicant()["facts"], review=rules, now=NOW)
        self.assertEqual(result["eligibility_status"], "MATCHED")
        result = check_program(p, applicant(team_size=fact(6))["facts"], review=rules, now=NOW)
        self.assertEqual(result["eligibility_status"], "INELIGIBLE")

    def test_future_founding_date_is_not_confirmed_eligibility(self):
        p = program()
        rules = review(p, [condition("founded_on", "GTE", "2025-01-01", "설립일", "2025-01-01 이후 설립")])
        result = check_program(p, applicant(founded_on=fact("2027-01-01"))["facts"], review=rules, now=NOW)
        self.assertEqual(result["eligibility_status"], "NEEDS_REVIEW")

    def test_stale_and_unverifiable_condition_quotes_do_not_match(self):
        p = program()
        rules = review(p)
        p["eligibility_text"] += " 추가 조건"
        self.assertEqual(check_program(p, applicant()["facts"], review=rules, now=NOW)["eligibility_status"], "NEEDS_REVIEW")
        rules = review(p)
        rules["conditions"][0]["evidence_quote"] = "원문에 없는 조건"
        self.assertEqual(check_program(p, applicant()["facts"], review=rules, now=NOW)["eligibility_status"], "NEEDS_REVIEW")

    def test_recollection_or_embedding_update_does_not_change_review_content_hash(self):
        p = program()
        before = program_fingerprint(p)
        p["collected_at"] = "2026-12-18T10:00:00+09:00"
        p["embedding"] = {"not": "part of eligibility"}
        self.assertEqual(program_fingerprint(p), before)

    def test_missing_official_source_is_not_application_candidate(self):
        p = program(source_url=None)
        self.assertEqual(check_program(p, applicant()["facts"], review=review(p), now=NOW)["eligibility_status"], "NEEDS_REVIEW")

    def test_unimplemented_condition_operator_is_contract_error(self):
        p = program()
        rules = review(p, [condition(op="GUESS")])
        with self.assertRaises(RiskInputError):
            check_program(p, applicant()["facts"], review=rules, now=NOW)


class ProgramRankingTests(SimpleTestCase):
    def test_existing_stage_fit_values_are_preserved(self):
        for stage, target, score in (
            ("PRE_STARTUP", "PRE_STARTUP", 1.), ("PRE_STARTUP", "ALL", .8),
            ("PRE_STARTUP", "EARLY", .5), ("PRE_STARTUP", "GROWTH", .1),
            ("ETC", "PRE_STARTUP", None), (None, "PRE_STARTUP", None),
        ):
            self.assertEqual(stage_fit(stage, target), score)

    def test_deadline_scoring_boundaries_and_always_open(self):
        for days, score in ((0, .85), (6, .85), (7, 1.), (30, 1.), (31, .6)):
            p = program(end_date=(NOW.date()+timedelta(days=days)).isoformat())
            self.assertEqual(deadline_score(p, NOW), score)
        self.assertEqual(deadline_score(program(always_open=True), NOW), .7)

    def test_single_formula_no_reweighting(self):
        score = score_program(program(), stage="PRE_STARTUP", text_similarity=.5, now=NOW)
        self.assertAlmostEqual(score["relevance_score"], .45*.5+.35+.2)
        self.assertIsNone(score_program(program(), stage=None, text_similarity=.5, now=NOW))

    def test_even_perfect_similarity_does_not_override_failed_eligibility(self):
        p = program()
        p["embedding"] = {"model": "text-embedding-3-small", "dimensions": 512, "current": True, "values": [1.]*512}
        result = plan([p], ap=applicant(startup_stage=fact("GROWTH")), reviews={p["id"]: review(p)}, idea_embedding=p["embedding"])
        self.assertFalse(result["program_recommendations"])
        self.assertEqual(result["program_checks"][0]["eligibility_status"], "INELIGIBLE")

    def test_embeddings_or_keyword_fallback_are_real_similarities(self):
        p = program()
        result = plan([p], reviews={1: review(p)})
        item = result["program_recommendations"][0]
        self.assertEqual(item["text_similarity_mode"], "keyword_char_tfidf")
        self.assertGreater(item["score_components"]["text_similarity"], 0)
        vector = {"model": "text-embedding-3-small", "dimensions": 512, "current": True, "values": [1.]*512}
        p["embedding"] = vector
        result = plan([p], reviews={1: review(p)}, idea_embedding=vector)
        self.assertEqual(result["program_recommendations"][0]["text_similarity_mode"], "embedding_cosine")

    def test_invalid_stale_or_incompatible_vectors_are_not_used(self):
        vector = {"model": "text-embedding-3-small", "dimensions": 512, "current": True, "values": [1.]*512}
        for changes in ({"current": False}, {"dimensions": 256}, {"model": "other"},
                        {"values": [0.]*512}, {"values": [True]*512}, {"values": [float("nan")]*512}):
            bad = {**vector, **changes}
            self.assertIsNone(vector_similarity(vector, bad))

    def test_unknown_stage_or_empty_comparison_is_unranked_not_zero_fit(self):
        p = program(eligibility_text="가상 자격 제한 없음")
        for ap, text in ((applicant(startup_stage={"answer_status": "UNKNOWN", "value": None}), "AI"),
                         (applicant(), "")):
            rules = review(p, [])
            result = plan([p], ap=ap, reviews={1: rules}, idea_text=text)
            if text:
                card = result["program_recommendations"][0]
                self.assertIsNone(card["score_components"]["stage_fit"])
            else:
                self.assertFalse(result["program_recommendations"])
                self.assertEqual(len(result["unranked_programs"]), 1)

    def test_unknown_program_category_is_not_assigned_funding(self):
        p = program(category=None)
        result = plan([p], reviews={1: review(p)})
        self.assertEqual(len(result["program_recommendations"]), 1)
        self.assertIsNone(result["program_recommendations"][0]["category"])
        self.assertIsNone(result["program_recommendations"][0]["score_components"]["support_fit"])

    def test_stable_ties_and_limit_use_source_external_id(self):
        first, second = program(2), program(1)
        reviews = {p["id"]: review(p) for p in (first, second)}
        result = plan([first, second], reviews=reviews, limit=1)
        self.assertEqual([r["external_id"] for r in result["program_recommendations"]], ["1"])
        other = plan([second, first], reviews=reviews, limit=1)
        self.assertEqual(result, other)


class ProgramActionTests(SimpleTestCase):
    def test_resources_without_funding_gap_do_not_create_fake_risk(self):
        p = program()
        result = plan([p], reviews={1: review(p)})
        item = result["program_recommendations"][0]
        self.assertIsNone(item["risk_type"])
        self.assertIsNone(result["recommendations"][0]["risk_type"])

    def test_resource_decline_skips_qualification_questions_and_keeps_direct_tasks(self):
        result = plan([program()], programs_requested=False, rr=risks(FUNDING_GAP=("NEEDS_REVIEW", None)))
        self.assertEqual(result["component_status"]["program_recommendations"], "NOT_REQUESTED")
        self.assertFalse(result["program_checks"])
        self.assertEqual(len(result["recommendations"]), 1)
        self.assertIsNone(result["recommendations"][0]["risk_type"])

    def test_no_program_still_provides_actionable_validation_tasks(self):
        result = plan([], rr=risks(MARKET_VALIDATION_GAP=("CONFIRMED_GAP", "MEDIUM")))
        task = result["recommendations"][0]
        self.assertEqual(task["action_type"], "MARKET_VALIDATION")
        self.assertTrue(task["completion_conditions"])
        self.assertIsNone(task["relevance_score"])
        self.assertFalse(task["is_completed"])

    def test_cost_plan_is_prerequisite_and_completion_is_not_inferred(self):
        p = program(end_date="2026-12-18")
        result = plan([p], rr=risks(FUNDING_GAP=("CONFIRMED_GAP", "HIGH")), reviews={1: review(p)})
        tasks = result["recommendations"]
        self.assertEqual(tasks[0]["task_key"], "funding-budget")
        self.assertEqual(tasks[1]["prerequisites"], ["funding-budget"])
        self.assertTrue(all(not task["is_completed"] and task["completed_at"] is None for task in tasks))

    def test_same_program_is_not_duplicated_for_multiple_risks(self):
        p = program(category="RND")
        result = plan([p], rr=risks(
            TECH_VALIDATION_GAP=("CONFIRMED_GAP", "MEDIUM"), FUNDING_GAP=("CONFIRMED_GAP", "HIGH")),
            reviews={1: review(p)})
        self.assertEqual(len(result["program_recommendations"]), 1)
        self.assertEqual(sum(t["support_program_id"] == 1 for t in result["recommendations"]), 1)

    def test_duplicate_task_merge_and_cycle_detection(self):
        task = plan([], rr=risks(MARKET_VALIDATION_GAP=("CONFIRMED_GAP", "LOW")))["recommendations"][0]
        self.assertEqual(len(order_tasks([task, deepcopy(task)], NOW.date())), 1)
        other = deepcopy(task)
        other["task_key"] = "other"
        task["prerequisites"] = ["other"]
        other["prerequisites"] = [task["task_key"]]
        with self.assertRaises(RiskInputError):
            order_tasks([task, other], NOW.date())

    def test_next_step_blockage_precedes_severity_then_stable_code(self):
        result = plan([], rr=risks(
            FUNDING_GAP=("CONFIRMED_GAP", "MEDIUM"), COMPETITION_OVERLAP=("CONFIRMED_GAP", "HIGH")))
        self.assertEqual(result["recommendations"][0]["risk_type"], "FUNDING_GAP")

    def test_version_mismatch_and_missing_risk_phase_are_rejected(self):
        ap = applicant()
        ap["idea_version_id"] = 22
        with self.assertRaises(RiskInputError):
            plan([], ap=ap)
        rr = risks()
        rr["component_status"]["risk_diagnosis"] = "NOT_RUN"
        with self.assertRaises(RiskInputError):
            plan([], rr=rr)

    def test_duplicate_programs_cannot_change_ranking_weights(self):
        p = program()
        with self.assertRaises(RiskInputError):
            plan([p, deepcopy(p)], reviews={1: review(p)})

    def test_inputs_unchanged_json_safe_and_no_network_calls(self):
        p, rr, ap = program(), risks(), applicant()
        before = deepcopy((p, rr, ap))
        with patch("socket.create_connection", side_effect=AssertionError("No network")):
            result = plan([p], rr=rr, ap=ap, reviews={1: review(p)})
        self.assertEqual((p, rr, ap), before)
        json.dumps(result, allow_nan=False)
        self.assertEqual(result["component_status"]["persistence"], "NOT_RUN")

    def test_account_fields_are_not_copied_to_result(self):
        ap = applicant()
        ap["facts"]["email"] = fact("private-sentinel@example.com")
        result = plan([program()], ap=ap, reviews={1: review(program())})
        self.assertNotIn("private-sentinel", json.dumps(result))


class SavedProgramAdapterTests(TestCase):
    def test_adapter_preserves_unknowns_and_reads_without_writing_or_contact_copy(self):
        from datasets.test_support_programs import apply
        from datasets.test_kstartup_collection import row
        from datasets.models import SupportProgram
        from analyses.track_b.program_data import program_snapshot
        apply([row(biz_enyy="예비창업자,7년미만")])
        obj = SupportProgram.objects.get()
        before = deepcopy(obj.source_payload)
        with self.assertNumQueries(0):
            snapshot = program_snapshot(obj)
        self.assertIsNone(snapshot["target_stage"])
        self.assertIsNone(snapshot["embedding"])
        self.assertNotIn("private@example", json.dumps(snapshot))
        obj.refresh_from_db()
        self.assertEqual(obj.source_payload, before)
