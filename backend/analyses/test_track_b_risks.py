"""Approved policy boundaries, using explicitly fictional Track A fixtures."""
from copy import deepcopy
from datetime import datetime, timezone
import json
from pathlib import Path
from unittest.mock import patch

from django.test import SimpleTestCase

from analyses.track_b.contracts import IDEA_FIELDS, IDENTITY, RiskInputError
from analyses.track_b.risks import diagnose_risks

ROOT = Path(__file__).resolve().parents[2]
AT = datetime(2026, 12, 18, 12, tzinfo=timezone.utc)


def answer(value):
    return {"answer_status": "ANSWERED", "value": value}


def state(value):
    return {"answer_status": value, "value": None}


def funding(**changes):
    values = dict(
        step="시제품 실증", period="2027년 1월", purpose="기능 시험",
        currency="KRW", expected_cost=5000000, available_budget=3000000,
        blocking_next_step=False,
    )
    values.update(changes)
    return {key: answer(value) for key, value in values.items()}


def technical(**changes):
    values = dict(
        tested=True, core_function="문의 분류", data_source="자체 제작 문의 표본",
        method="사전 정답과 분류 결과 대조", success_criterion="사전에 정한 오류 유형별 기준",
        result="표본 100건 중 82건 일치, 불일치 18건 확인", scope="목표 사용 조건의 기능 시험",
        remaining_gap="LIMITED_CHECKS", blocking_next_step=False, test_path_ready=True,
    )
    values.update(changes)
    return {key: answer(value) for key, value in values.items()}


def market(**changes):
    values = dict(
        validated=True, first_customer="소규모 온라인 판매자", problem="반복 문의 처리",
        access_path="참여 판매자 협의체", data_source="동의받은 목표 고객 반응의 요약",
        method="인터뷰와 파일럿", success_criterion="핵심 업무 문제와 사용 의향 확인",
        result="파일럿에서 필요성과 주요 사용 조건 확인", scope="참여 판매자의 현 단계 사용 범위",
        remaining_gap="LIMITED_CHECKS", price_is_core=False, price_validated=False, blocking_next_step=False,
    )
    values.update(changes)
    return {key: answer(value) for key, value in values.items()}


class TrackBRiskTests(SimpleTestCase):
    def setUp(self):
        self.track = json.loads((ROOT / "docs/source/track-a-handoff.example.json").read_text(encoding="utf-8"))
        self.company_template = deepcopy(self.track["similar_companies"][0])
        self.patent_template = deepcopy(self.track["patent_search"]["items"][0])
        self.inputs = {
            **{key: self.track[key] for key in IDENTITY},
            "idea": {key: deepcopy(self.track["idea"][key]) for key in IDEA_FIELDS},
            "supplemental_inputs": {},
        }

    def run_engine(self, **groups):
        self.inputs["supplemental_inputs"].update(groups)
        return diagnose_risks(self.track, self.inputs, generated_at=AT)

    def risk(self, code, **groups):
        return next(item for item in self.run_engine(**groups)["risk_assessments"] if item["risk_type"] == code)

    def set_companies(self, statuses_and_scores):
        template = deepcopy(self.company_template)
        self.track["similar_companies"] = []
        for index, (status, score) in enumerate(statuses_and_scores, 1):
            item = deepcopy(template)
            item.update(company_id=100 + index, rank_order=index, operating_status=status, similarity_score=score)
            item["source_ref"] = f"company:{100 + index}"
            item["case_category"] = "DISCONTINUED" if status in {"CLOSED", "INACTIVE"} else "GROWTH"
            if status in {"CLOSED", "INACTIVE"}:
                item["discontinuation_reason"] = {
                    "status": "unverified", "summary": None, "evidence_type": None, "source_refs": [],
                }
            self.track["sources"][item["source_ref"]] = deepcopy(next(iter(self.track["sources"].values())))
            self.track["similar_companies"].append(item)
        self.track["company_search_summary"] = {"scored_count": len(statuses_and_scores), "eligible_count": len(statuses_and_scores)}
        self.track["processing_status"]["company_search"] = "ok"

    def set_patents(self, count, *, total=None, lookup="ok", query_status=None):
        template = deepcopy(self.patent_template)
        items, reviews = [], []
        total = count if total is None else total
        for i in range(count):
            item = deepcopy(template)
            item.update(patent_id=200+i, source_ref=f"patent:{200+i}", application_no=f"DEV-PATENT-{i}")
            items.append(item)
            self.track["sources"][item["source_ref"]] = deepcopy(next(iter(self.track["sources"].values())))
            reviews.append({
                "application_no": item["application_no"], "status": "CONFIRMED_RELATED",
                "core_function": "리뷰 분류", "evidence_quote": item["abstract"],
                "comparison_basis": "사용자 리뷰를 유형별로 분류하는 처리 기능에 대응",
                "source_refs": [item["source_ref"]],
            })
        self.track["external_api_status"]["kipris"] = lookup
        self.track["patent_search"] = {
            "total_unique_matches": total, "items": items,
            "queries": [{"keyword": "리뷰 감성분석", "status": query_status or lookup, "match_count": total}],
        }
        return {"items": reviews}

    def patent_risk(self, reviews):
        output = diagnose_risks(self.track, self.inputs, patent_relevance=reviews, generated_at=AT)
        return next(item for item in output["risk_assessments"] if item["risk_type"] == "TECH_DIFF_REVIEW")

    def test_r01_funding_shortfall_known_but_impact_unknown(self):
        values = funding()
        values["blocking_next_step"] = state("UNKNOWN")
        result = self.risk("FUNDING_GAP", funding=values)
        self.assertEqual(result["metrics"]["shortfall_krw"], 2000000)
        self.assertEqual((result["status"], result["severity"]), ("NEEDS_REVIEW", None))
        self.assertFalse(result["questions"])

    def test_r02_support_wish_does_not_invent_shortfall(self):
        result = self.risk("FUNDING_GAP", confirmed_fields=["has_funding_need"])
        self.assertEqual(result["status"], "NEEDS_REVIEW")
        self.assertIsNone(result["metrics"]["shortfall_krw"])
        self.assertTrue(result["questions"])
        self.assertIn("비교", result["questions"][0])

    def test_r03_sufficient_budget_offers_resources_without_fake_risk(self):
        result = self.run_engine(funding=funding(expected_cost=100, available_budget=100))
        self.assertNotIn("FUNDING_GAP", [item["risk_type"] for item in result["risk_gaps"]])
        self.assertTrue(result["support_program_offer"]["show_prompt"])
        self.assertEqual(result["component_status"]["program_recommendations"], "NOT_RUN")

    def test_support_decline_does_not_repeat_offer(self):
        result = self.run_engine(program_opt_in=answer(False))
        self.assertFalse(result["support_program_offer"]["show_prompt"])
        self.assertFalse(result["support_program_offer"]["selected"])

    def test_funding_impact_and_none_budget(self):
        for blocked, severity in ((True, "HIGH"), (False, "MEDIUM")):
            values = funding(blocking_next_step=blocked)
            values["available_budget"] = state("NONE")
            result = self.risk("FUNDING_GAP", funding=values)
            self.assertEqual(result["severity"], severity)
            self.assertEqual(result["metrics"]["shortfall_krw"], 5000000)

    def test_funding_different_scope_or_unknown_not_zero(self):
        for field in ("period", "step", "purpose", "currency", "expected_cost", "available_budget"):
            with self.subTest(field=field):
                values = funding()
                values[field] = state("UNKNOWN")
                result = self.risk("FUNDING_GAP", funding=values)
                self.assertEqual(result["status"], "NEEDS_REVIEW")
                self.assertIsNone(result["metrics"]["shortfall_krw"])

    def test_r04_legacy_boolean_defaults_are_not_user_answers(self):
        result = self.run_engine()
        self.assertIsNone(result["input_snapshot"]["idea"]["has_mvp"])
        self.assertIsNone(result["input_snapshot"]["idea"]["has_funding_need"])
        self.assertEqual(result["input_snapshot"]["responses"]["has_mvp"]["answer_status"], "UNANSWERED")
        self.assertEqual(next(r for r in result["risk_assessments"] if r["risk_type"] == "TECH_VALIDATION_GAP")["status"], "NEEDS_REVIEW")
        # Explicit confirmation preserves false as a real response.
        result = self.run_engine(confirmed_fields=["has_mvp"])
        self.assertIs(result["input_snapshot"]["idea"]["has_mvp"], False)

    def test_r05_r18_mvp_absence_with_required_real_condition_test(self):
        result = self.risk("TECH_VALIDATION_GAP", technical_validation=technical(remaining_gap="REQUIRED_CONDITIONS"))
        self.assertEqual(result["severity"], "MEDIUM")
        self.assertTrue(result["limitations"])

    def test_r06_mvp_present_does_not_replace_core_test(self):
        self.track["idea"]["has_mvp"] = self.inputs["idea"]["has_mvp"] = True
        result = self.risk("TECH_VALIDATION_GAP", technical_validation=technical(tested=False))
        self.assertEqual(result["severity"], "MEDIUM")

    def test_technical_high_requires_direct_blockage_and_no_path(self):
        result = self.risk("TECH_VALIDATION_GAP", technical_validation=technical(
            tested=False, blocking_next_step=True, test_path_ready=False))
        self.assertEqual(result["severity"], "HIGH")
        result = self.risk("TECH_VALIDATION_GAP", technical_validation=technical(tested=False, test_path_ready=True))
        self.assertEqual(result["severity"], "MEDIUM")

    def test_technical_low_and_no_gap_require_evidence_and_remaining_scope(self):
        self.assertEqual(self.risk("TECH_VALIDATION_GAP", technical_validation=technical())["severity"], "LOW")
        self.assertEqual(self.risk("TECH_VALIDATION_GAP", technical_validation=technical(remaining_gap="NONE"))["status"], "NO_GAP_FOUND")
        for field in ("data_source", "method", "success_criterion", "result", "scope"):
            with self.subTest(field=field):
                values = technical()
                values[field] = state("UNANSWERED")
                result = self.risk("TECH_VALIDATION_GAP", technical_validation=values)
                self.assertEqual(result["status"], "NEEDS_REVIEW")
                self.assertIsNone(result["severity"])

    def test_conflicting_technical_answers_are_reviewed(self):
        result = self.risk("TECH_VALIDATION_GAP", technical_validation=technical(blocking_next_step=True))
        self.assertEqual(result["status"], "NEEDS_REVIEW")

    def test_r07_competition_threshold_is_inclusive_without_reweighting(self):
        self.set_companies([("ACTIVE", .72), ("ACTIVE", .76), ("ACTIVE", .719)])
        before = deepcopy(self.track)
        result = self.risk("COMPETITION_OVERLAP")
        self.assertEqual((result["metrics"]["n_active"], result["severity"]), (2, "MEDIUM"))
        self.assertEqual(self.track, before)

    def test_r08_competition_zero_one_three(self):
        for n, expected in ((0, "NO_GAP_FOUND"), (1, "NO_GAP_FOUND"), (3, "CONFIRMED_GAP")):
            with self.subTest(n=n):
                self.set_companies([("ACTIVE", .8)] * n)
                result = self.risk("COMPETITION_OVERLAP")
                self.assertEqual(result["status"], expected)
                self.assertEqual(result["severity"], "HIGH" if n == 3 else None)

    def test_r09_discontinued_examples_are_not_counted_as_active(self):
        self.set_companies([("CLOSED", .9), ("INACTIVE", .8)])
        result = self.risk("COMPETITION_OVERLAP")
        self.assertEqual(result["metrics"]["n_active"], 0)
        self.assertEqual(result["status"], "NEEDS_REVIEW")
        self.assertTrue(result["limitations"])

    def test_r10_deduplicate_company_and_do_not_infer_unknown_active(self):
        self.set_companies([("ACTIVE", .9), ("ACTIVE", .8), ("UNKNOWN", .9)])
        self.assertEqual(self.risk("COMPETITION_OVERLAP")["status"], "NEEDS_REVIEW")
        duplicate = deepcopy(self.track["similar_companies"][0])
        duplicate["rank_order"] = 4
        self.track["similar_companies"].append(duplicate)
        self.assertEqual(self.risk("COMPETITION_OVERLAP")["metrics"]["n_active"], 2)

    def test_known_three_active_remains_high_when_another_is_unknown(self):
        self.set_companies([("ACTIVE", .9)] * 3 + [("UNKNOWN", .9)])
        self.assertEqual(self.risk("COMPETITION_OVERLAP")["severity"], "HIGH")

    def test_partial_company_search_is_not_no_competition(self):
        self.set_companies([])
        self.track["processing_status"]["company_search"] = "partial"
        self.assertEqual(self.risk("COMPETITION_OVERLAP")["status"], "NEEDS_REVIEW")

    def test_r11_patent_boundaries_count_only_grounded_unique_reviews(self):
        for n, severity in ((0, None), (2, None), (3, "MEDIUM"), (9, "MEDIUM"), (10, "HIGH")):
            with self.subTest(n=n):
                reviews = self.set_patents(n)
                result = self.patent_risk(reviews)
                self.assertEqual(result["severity"], severity)
                self.assertEqual(result["metrics"]["related_unique_count"], n)
                self.assertEqual(result["status"], "CONFIRMED_GAP" if severity else "NO_GAP_FOUND")

    def test_duplicate_application_reviews_count_once(self):
        reviews = self.set_patents(2)
        reviews["items"].append(deepcopy(reviews["items"][0]))
        result = self.patent_risk(reviews)
        self.assertEqual(result["metrics"]["related_unique_count"], 2)

    def test_r12_failed_partial_and_normal_zero_patent_lookup_are_distinct(self):
        self.assertEqual(self.patent_risk(self.set_patents(0))["status"], "NO_GAP_FOUND")
        self.set_patents(0)
        self.track["external_api_status"]["kipris"] = "timeout"
        self.track["patent_search"] = {"total_unique_matches": None, "items": [],
                                      "queries": [{"keyword": "기능", "status": "timeout", "match_count": None}]}
        self.assertEqual(self.patent_risk(None)["status"], "NEEDS_REVIEW")
        reviews = self.set_patents(2, lookup="partial", query_status="ok")
        self.track["patent_search"]["queries"].append({"keyword": "두번째", "status": "timeout", "match_count": None})
        self.assertEqual(self.patent_risk(reviews)["status"], "NEEDS_REVIEW")

    def test_r16_large_hit_count_does_not_become_related_count(self):
        reviews = self.set_patents(2, total=100)
        result = self.patent_risk(reviews)
        self.assertEqual(result["metrics"]["related_unique_count"], 2)
        self.assertIsNone(result["severity"])
        self.assertEqual(result["status"], "NEEDS_REVIEW")

    def test_missing_patent_quote_basis_or_source_is_unreviewed(self):
        for field in ("evidence_quote", "comparison_basis", "source_refs"):
            with self.subTest(field=field):
                reviews = self.set_patents(3)
                reviews["items"][0].pop(field)
                result = self.patent_risk(reviews)
                self.assertEqual(result["status"], "NEEDS_REVIEW")
                self.assertEqual(result["metrics"]["related_unique_count"], 2)

    def test_fabricated_patent_quote_is_not_confirmed(self):
        reviews = self.set_patents(3)
        reviews["items"][0]["evidence_quote"] = "출처에 없는 AI 설명"
        self.assertEqual(self.patent_risk(reviews)["metrics"]["related_unique_count"], 2)

    def test_patent_medium_waits_if_unreviewed_can_change_to_high(self):
        reviews = self.set_patents(9, total=10)
        self.assertEqual(self.patent_risk(reviews)["status"], "NEEDS_REVIEW")
        reviews = self.set_patents(10, total=100, lookup="partial", query_status="ok")
        self.assertEqual(self.patent_risk(reviews)["severity"], "HIGH")

    def test_r13_trend_and_news_do_not_replace_customer_validation(self):
        self.assertIsNotNone(self.track["trend_snapshot"])
        self.assertEqual(self.risk("MARKET_VALIDATION_GAP")["status"], "NEEDS_REVIEW")

    def test_market_high_then_medium_when_customer_and_access_are_ready(self):
        values = market(validated=False, blocking_next_step=True)
        values["first_customer"] = state("NONE")
        self.assertEqual(self.risk("MARKET_VALIDATION_GAP", market_validation=values)["severity"], "HIGH")
        self.assertEqual(self.risk("MARKET_VALIDATION_GAP", market_validation=market(validated=False))["severity"], "MEDIUM")

    def test_market_low_and_current_scope_no_gap(self):
        self.assertEqual(self.risk("MARKET_VALIDATION_GAP", market_validation=market())["severity"], "LOW")
        self.assertEqual(self.risk("MARKET_VALIDATION_GAP", market_validation=market(remaining_gap="NONE"))["status"], "NO_GAP_FOUND")
        self.assertEqual(self.risk("MARKET_VALIDATION_GAP", market_validation=market(
            price_is_core=True, price_validated=False))["severity"], "MEDIUM")
        values = market()
        values["result"] = state("UNKNOWN")
        self.assertEqual(self.risk("MARKET_VALIDATION_GAP", market_validation=values)["status"], "NEEDS_REVIEW")

    def test_r17_none_unknown_unanswered_keep_meaning_and_do_not_repeat_known_unknown(self):
        for response_state, expected in (("NONE", "CONFIRMED_GAP"), ("UNKNOWN", "NEEDS_REVIEW"), ("UNANSWERED", "NEEDS_REVIEW")):
            with self.subTest(state=response_state):
                values = technical()
                values["tested"] = state(response_state)
                result = self.risk("TECH_VALIDATION_GAP", technical_validation=values)
                self.assertEqual(result["status"], expected)
                self.assertEqual(bool(result["questions"]), response_state == "UNANSWERED")
                saved = self.run_engine()["input_snapshot"]["responses"]["technical_validation.tested"]
                self.assertEqual(saved["answer_status"], response_state)

    def test_r15_all_identity_keys_and_body_snapshot_must_match(self):
        for key in IDENTITY:
            original = self.inputs[key]
            self.inputs[key] += 1
            with self.subTest(key=key), self.assertRaises(RiskInputError) as error:
                self.run_engine()
            self.assertEqual(error.exception.code, "VERSION_MISMATCH")
            self.inputs[key] = original
        self.inputs["idea"]["solution_summary"] = "다른 본문"
        with self.assertRaises(RiskInputError):
            self.run_engine()

    def test_future_nullable_shared_contract_is_not_silently_invented(self):
        self.track["idea"]["has_mvp"] = None
        with self.assertRaises(RiskInputError):
            self.run_engine()
        self.track["schema_version"] = "1.1"
        self.inputs["idea"]["has_mvp"] = None
        self.assertIsNone(self.run_engine()["input_snapshot"]["idea"]["has_mvp"])
        self.track["schema_version"] = "9.9"
        with self.assertRaises(RiskInputError) as error:
            self.run_engine()
        self.assertEqual(error.exception.code, "TRACK_A_VERSION")

    def test_missing_reference_is_contract_error_not_no_gap(self):
        self.track["sources"].pop(self.track["similar_companies"][0]["source_ref"])
        with self.assertRaises(RiskInputError) as error:
            self.run_engine()
        self.assertEqual(error.exception.code, "SOURCE_REFERENCE")

    def test_invalid_values_are_rejected_without_echoing_raw_input(self):
        for invalid in (True, -1, 1.5, float("nan"), "sensitive-sentinel"):
            values = funding()
            values["expected_cost"] = answer(invalid)
            with self.subTest(value=str(invalid)), self.assertRaises(RiskInputError) as error:
                self.run_engine(funding=values)
            self.assertNotIn("sensitive-sentinel", str(error.exception))

    def test_unknown_response_keys_and_forged_confirmation_are_rejected(self):
        values = funding()
        values["expected_cost"] = {"answer_status": "UNKNOWN", "value": 0}
        with self.assertRaises(RiskInputError):
            self.run_engine(funding=values)
        self.inputs["supplemental_inputs"] = {"has_mvp": answer(not self.track["idea"]["has_mvp"])}
        with self.assertRaises(RiskInputError):
            self.run_engine()

    def test_result_is_deterministic_json_and_does_not_mutate_inputs_or_call_network(self):
        before = deepcopy((self.track, self.inputs))
        with patch("socket.create_connection", side_effect=AssertionError("No network expected")):
            first = self.run_engine()
            second = self.run_engine()
        self.assertEqual(first, second)
        self.assertEqual((self.track, self.inputs), before)
        json.dumps(first, allow_nan=False)
        self.assertEqual(len(first["risk_assessments"]), 5)
        self.assertTrue(all(r["severity"] is None for r in first["risk_assessments"] if r["status"] != "CONFIRMED_GAP"))
        self.assertEqual(first["component_status"]["final_report"], "NOT_RUN")

    def test_only_confirmed_gaps_have_rows_and_stable_priority(self):
        result = self.run_engine(funding=funding(blocking_next_step=True), technical_validation=technical())
        gaps = result["risk_gaps"]
        self.assertEqual([row["priority_rank"] for row in gaps], list(range(1, len(gaps)+1)))
        self.assertEqual(gaps[0]["severity"], "HIGH")
        self.assertEqual(len({row["risk_type"] for row in gaps}), len(gaps))
        self.assertTrue(all(row["severity"] in {"HIGH", "MEDIUM", "LOW"} for row in gaps))

    def test_snapshots_do_not_copy_unconsumed_account_fields(self):
        self.inputs["idea"]["email"] = "private-sentinel@example.com"
        self.inputs["idea"]["password"] = "private-password-sentinel"
        result = self.run_engine()
        self.assertNotIn("private-sentinel", json.dumps(result))
        self.assertNotIn("private-password-sentinel", json.dumps(result))

    def test_explicit_preparation_mvp_conflict_requires_input_confirmation(self):
        self.track["idea"]["preparation_stage"] = self.inputs["idea"]["preparation_stage"] = "MVP"
        with self.assertRaises(RiskInputError) as error:
            self.run_engine(confirmed_fields=["has_mvp"])
        self.assertEqual(error.exception.code, "PREPARATION_MVP_CONFLICT")

    def test_unperformed_validation_cannot_claim_no_remaining_gap(self):
        for code, group, values in (
            ("TECH_VALIDATION_GAP", "technical_validation", technical(tested=False, remaining_gap="NONE")),
            ("MARKET_VALIDATION_GAP", "market_validation", market(validated=False, remaining_gap="NONE")),
        ):
            with self.subTest(code=code):
                result = self.risk(code, **{group: values})
                self.assertEqual(result["status"], "NEEDS_REVIEW")

    def test_sources_include_original_observation_and_input_is_version_scoped(self):
        result = self.run_engine()
        for item in result["risk_assessments"]:
            for ref in item["evidence_refs"]:
                if not ref.startswith("input:"):
                    self.assertEqual(result["sources"][ref], self.track["sources"][ref])

    def test_missing_patent_items_are_not_implicitly_reviewed(self):
        result = self.patent_risk(self.set_patents(2, total=9))
        self.assertEqual(result["status"], "NEEDS_REVIEW")
        self.assertEqual(result["metrics"]["unreviewed_count"], 7)

    def test_only_proven_not_related_reviews_support_no_gap(self):
        reviews = self.set_patents(3)
        for item in reviews["items"]:
            item["status"] = "NOT_RELATED"
        result = self.patent_risk(reviews)
        self.assertEqual(result["status"], "NO_GAP_FOUND")
        self.assertEqual(result["metrics"]["related_unique_count"], 0)

    def test_no_first_customer_asks_missing_impact_without_repeating_absence(self):
        for response_state in ("UNANSWERED", "UNKNOWN"):
            values = market(validated=False)
            values["first_customer"] = state("NONE")
            values["blocking_next_step"] = state(response_state)
            result = self.risk("MARKET_VALIDATION_GAP", market_validation=values)
            self.assertEqual(result["status"], "NEEDS_REVIEW")
            self.assertEqual(len(result["questions"]), 1 if response_state == "UNANSWERED" else 0)


    def test_absent_next_plan_does_not_reask_its_financial_details(self):
        values = {key: state("UNANSWERED") for key in funding()}
        values["step"] = state("NONE")
        result = self.risk("FUNDING_GAP", funding=values)
        self.assertEqual(result["status"], "NEEDS_REVIEW")
        self.assertEqual(result["questions"], [])
        self.assertIsNone(result["metrics"]["shortfall_krw"])

    def test_absent_cost_purpose_does_not_invent_zero_or_ask_dependent_amounts(self):
        values = funding()
        values["purpose"] = state("NONE")
        for key in ("currency", "expected_cost", "available_budget", "blocking_next_step"):
            values[key] = state("UNANSWERED")
        result = self.risk("FUNDING_GAP", funding=values)
        self.assertEqual(result["status"], "NEEDS_REVIEW")
        self.assertEqual(result["questions"], [])
        self.assertIsNone(result["metrics"]["shortfall_krw"])

    def test_absent_budget_does_not_replace_a_still_needed_impact_question(self):
        values = funding()
        values["available_budget"] = state("NONE")
        values["blocking_next_step"] = state("UNANSWERED")
        result = self.risk("FUNDING_GAP", funding=values)
        self.assertEqual(len(result["questions"]), 1)
        self.assertIn("중단 여부", result["questions"][0])
        self.assertEqual(result["metrics"]["shortfall_krw"], 5000000)
