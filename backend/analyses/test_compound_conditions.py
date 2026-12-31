from copy import deepcopy
from datetime import date

from django.test import SimpleTestCase

from analyses.test_condition_reader import sourced
from analyses.test_track_b_programs import NOW, applicant, condition, program, review
from analyses.track_b.compound_conditions import parse_expression, tree_conflict, validate_tree
from analyses.track_b.condition_reader import _clause, read_program_conditions
from analyses.track_b.contracts import RiskInputError
from analyses.track_b.programs import check_program


def fact(value, status="ANSWERED"):
    return {"answer_status": status, "value": value}


class CompoundConditionTests(SimpleTestCase):
    def check(self, target, *, exclusions="없음", **facts):
        p = sourced(target=target, exclusions=exclusions)
        parsed = read_program_conditions(p)
        result = check_program(p, applicant(**facts)["facts"], review=parsed["review"], now=NOW)
        return parsed, result

    def test_and_requires_both_conditions(self):
        parsed, result = self.check("예비창업자 그리고 사업장 소재지: 광주", business_region=fact("서울"))
        self.assertEqual(parsed["review"]["status"], "COMPLETE")
        self.assertEqual(result["eligibility_status"], "INELIGIBLE")
        self.assertEqual(parsed["review"]["conditions"][0]["join"], "ALL")

    def test_or_does_not_fail_the_other_branch(self):
        parsed, result = self.check("예비창업자 또는 사업장 소재지: 서울", business_region=fact("광주"))
        self.assertEqual(parsed["review"]["status"], "COMPLETE")
        self.assertEqual(result["eligibility_status"], "MATCHED")
        self.assertEqual(result["missing_evidence"], [])

    def test_or_true_does_not_ask_unneeded_unknown_branch(self):
        _, result = self.check("예비창업자 또는 본사 소재지: 서울", requirement_head_office_region=fact(None, "UNANSWERED"))
        self.assertEqual(result["eligibility_status"], "MATCHED")
        self.assertEqual(result["questions"], [])

    def test_or_false_plus_unknown_stays_unknown(self):
        _, result = self.check("초기창업자 또는 본사 소재지: 서울", requirement_head_office_region=fact(None, "UNANSWERED"))
        self.assertEqual(result["eligibility_status"], "NEEDS_REVIEW")
        self.assertEqual(result["missing_evidence"], ["requirement_head_office_region"])
        self.assertEqual(len(result["questions"]), 1)

    def test_unknown_is_not_reasked_after_explicit_unknown_answer(self):
        _, result = self.check("초기창업자 또는 본사 소재지: 서울", requirement_head_office_region=fact(None, "UNKNOWN"))
        self.assertEqual(result["questions"], [])
        self.assertEqual(result["eligibility_status"], "NEEDS_REVIEW")

    def test_parenthesized_branches_keep_scope(self):
        _, result = self.check(
            "(초기창업자 그리고 사업장 소재지: 서울) 또는 (예비창업자 그리고 사업장 소재지: 광주)",
        )
        self.assertEqual(result["eligibility_status"], "MATCHED")
        self.assertTrue(result["condition_groups"])
        self.assertTrue(all("field" in row for row in result["condition_results"]))

    def test_mixed_unparenthesized_connectors_are_not_guessed(self):
        parsed, result = self.check("예비창업자 또는 초기창업자 그리고 사업장 소재지: 서울")
        self.assertEqual(parsed["review"]["status"], "PARTIAL")
        self.assertEqual(result["eligibility_status"], "NEEDS_REVIEW")

    def test_unread_branch_is_not_dropped_from_an_or(self):
        parsed, result = self.check("예비창업자 또는 창업 7년 이내 기업")
        self.assertEqual(parsed["review"]["status"], "PARTIAL")
        self.assertFalse(any(c.get("field") == "startup_stage" for c in parsed["review"]["conditions"]))
        self.assertEqual(result["eligibility_status"], "NEEDS_REVIEW")

    def test_explicit_any_of_bullets_are_not_all_required(self):
        parsed, result = self.check("다음 조건 중 하나\n- 초기창업자\n- 사업장 소재지: 광주")
        self.assertEqual(parsed["review"]["status"], "COMPLETE")
        self.assertEqual(result["eligibility_status"], "MATCHED")

    def test_explicit_all_of_bullets_are_all_required(self):
        parsed, result = self.check("다음 요건을 모두 충족\n- 예비창업자\n- 사업장 소재지: 서울")
        self.assertEqual(parsed["review"]["status"], "COMPLETE")
        self.assertEqual(result["eligibility_status"], "INELIGIBLE")

    def test_exclusion_a_or_b_means_both_clearances_are_required(self):
        parsed, result = self.check("예비창업자", exclusions="휴업 기업 또는 국세 체납 기업",
                                    requirement_operating=fact(False), requirement_tax_clearance=fact(True))
        self.assertEqual(parsed["review"]["status"], "COMPLETE")
        self.assertEqual(result["eligibility_status"], "INELIGIBLE")
        node = next(c for c in parsed["review"]["conditions"] if "join" in c)
        self.assertEqual(node["join"], "ALL")

    def test_exclusion_a_and_b_does_not_reject_only_one_issue(self):
        _, result = self.check("예비창업자", exclusions="휴업 기업 그리고 국세 체납 기업",
                               requirement_operating=fact(False), requirement_tax_clearance=fact(True))
        self.assertEqual(result["eligibility_status"], "MATCHED")

    def test_tax_or_credit_exclusion_preserves_both_reasons(self):
        parsed, result = self.check("예비창업자", exclusions="국세 체납자 또는 금융기관 신용불량자",
                                    requirement_tax_clearance=fact(True), requirement_credit_clearance=fact(None, "UNANSWERED"))
        self.assertEqual(parsed["review"]["status"], "COMPLETE")
        self.assertEqual(result["missing_evidence"], ["requirement_credit_clearance"])

    def test_residence_is_not_business_address(self):
        parsed, result = self.check("거주 지역: 서울", business_region=fact("서울"),
                                    requirement_residence_region=fact("광주"))
        self.assertEqual(parsed["review"]["status"], "COMPLETE")
        self.assertEqual(result["eligibility_status"], "INELIGIBLE")

    def test_regional_aliases_work_without_merging_roles(self):
        _, result = self.check("본사 소재지: 광주", requirement_head_office_region=fact("광주광역시"))
        self.assertEqual(result["eligibility_status"], "MATCHED")

    def test_strict_numeric_boundaries_are_preserved(self):
        for value, expected in ((2, "MATCHED"), (3, "INELIGIBLE")):
            with self.subTest(value=value):
                parsed, result = self.check("팀 규모: 3명 미만", team_size=fact(value))
                self.assertEqual(parsed["review"]["conditions"][0]["op"], "LT")
                self.assertEqual(result["eligibility_status"], expected)

    def test_age_and_team_units_are_not_interchangeable(self):
        for text in ("팀 규모: 3세 미만", "대표자 연령: 20명 초과"):
            parsed, result = self.check(text)
            self.assertEqual(parsed["review"]["status"], "PARTIAL")
            self.assertEqual(result["eligibility_status"], "NEEDS_REVIEW")

    def test_explicit_reference_date_preserves_business_age_boundary(self):
        target = "2026-12-18 기준 창업 7년 미만 기업"
        parsed, edge = self.check(target, founded_on=fact("2019-12-18"))
        _, inside = self.check(target, founded_on=fact("2019-12-19"))
        self.assertEqual(parsed["review"]["status"], "COMPLETE")
        self.assertEqual(edge["eligibility_status"], "INELIGIBLE")
        self.assertEqual(inside["eligibility_status"], "MATCHED")

    def test_age_without_reference_and_leap_day_reference_are_held(self):
        for text in ("공고일 기준 창업 7년 이내 기업", "2024-02-29 기준 창업 3년 이내 기업"):
            parsed, result = self.check(text)
            self.assertEqual(parsed["review"]["status"], "PARTIAL")
            self.assertEqual(result["eligibility_status"], "NEEDS_REVIEW")

    def test_subjective_conditions_and_exceptions_are_not_erased(self):
        for text in ("예비창업자 또는 기관이 인정하는 자", "국세 체납 기업 제외. 다만 납부 유예자는 가능"):
            parsed, result = self.check("예비창업자", exclusions=text)
            self.assertEqual(parsed["review"]["status"], "PARTIAL")
            self.assertEqual(result["eligibility_status"], "NEEDS_REVIEW")

    def test_contradictory_and_group_is_a_source_issue(self):
        parsed, result = self.check("예비창업자 그리고 초기창업자")
        self.assertEqual(parsed["review"]["status"], "PARTIAL")
        self.assertEqual(result["eligibility_status"], "NEEDS_REVIEW")

    def test_or_of_different_values_is_not_a_contradiction(self):
        node = parse_expression("사업장 소재지: 광주 또는 예비창업자", "TARGET", _clause)
        self.assertFalse(tree_conflict(node))

    def test_group_children_must_be_quoted_inside_group(self):
        p = program()
        p["eligibility_text"] = "예비창업자\n광주"
        rule = {"join": "ANY", "conditions": [
            condition(quote="예비창업자"), condition("business_region", "EQ", "광주", "지역", "광주")],
            "label": "대안", "evidence_quote": "예비창업자"}
        self.assertFalse(validate_tree(rule, p["eligibility_text"]))

    def test_malformed_and_excessive_trees_are_rejected(self):
        p = program()
        p["eligibility_text"] = "예비창업자"
        leaf = condition(quote="예비창업자")
        node = {"join": "ANY", "conditions": [leaf, leaf], "label": "대안", "evidence_quote": "예비창업자"}
        for _ in range(6):
            node = {**node, "conditions": [deepcopy(node), leaf]}
        with self.assertRaises(RiskInputError):
            validate_tree(node, p["eligibility_text"])

    def test_manual_composite_review_uses_same_safe_evaluator(self):
        p = program(eligibility_text="예비창업자 또는 광주")
        group = {"join": "ANY", "conditions": [
            condition(quote="예비창업자"), condition("business_region", "EQ", "광주", "지역", "광주")],
            "label": "대안", "evidence_quote": p["eligibility_text"]}
        result = check_program(p, applicant()["facts"], review=review(p, [group]), now=NOW)
        self.assertEqual(result["eligibility_status"], "MATCHED")

    def test_independent_exclusion_bullets_keep_known_necessary_checks(self):
        parsed, result = self.check(
            "예비창업자", exclusions="- 휴업 기업\n- 기관의 재량 심사 대상",
            requirement_operating=fact(False),
        )
        self.assertEqual(parsed["review"]["status"], "PARTIAL")
        self.assertTrue(any(c.get("field") == "requirement_operating" for c in parsed["review"]["conditions"]))
        self.assertEqual(result["eligibility_status"], "INELIGIBLE")

    def test_non_bulleted_ambiguous_exclusions_do_not_apply_fragments(self):
        parsed, result = self.check(
            "예비창업자", exclusions="휴업 기업\n기관이 정한 다른 요건",
            requirement_operating=fact(False),
        )
        self.assertFalse(any(c.get("field") == "requirement_operating" for c in parsed["review"]["conditions"]))
        self.assertEqual(result["eligibility_status"], "NEEDS_REVIEW")

    def test_global_exceptions_prevent_independent_bullet_checks(self):
        parsed, result = self.check(
            "예비창업자", exclusions="- 휴업 기업\n- 다만 예외 인정 가능",
            requirement_operating=fact(False),
        )
        self.assertFalse(any(c.get("field") == "requirement_operating" for c in parsed["review"]["conditions"]))
        self.assertEqual(result["eligibility_status"], "NEEDS_REVIEW")

    def test_unknown_bullet_does_not_erase_a_clear_tax_question(self):
        parsed, result = self.check(
            "예비창업자", exclusions="◦ 국세 또는 지방세를 체납 중인 개인, 기업\n◦ 기관이 판단한 부적합 기업",
            requirement_tax_clearance=fact(None, "UNANSWERED"),
        )
        self.assertEqual(parsed["review"]["status"], "PARTIAL")
        self.assertIn("requirement_tax_clearance", result["missing_evidence"])
        self.assertTrue(result["questions"])

    def test_very_large_generated_condition_sets_remain_reviewable(self):
        parsed, result = self.check("\n".join(f"팀 규모: {i}명 이상" for i in range(1, 71)))
        self.assertEqual(parsed["review"]["status"], "PARTIAL")
        self.assertEqual(parsed["review"]["conditions"], [])
        self.assertTrue(any(item["reason"] == "CONDITION_COMPLEXITY_LIMIT" for item in parsed["unresolved"]))
