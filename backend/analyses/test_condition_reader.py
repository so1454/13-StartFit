from copy import deepcopy
from io import StringIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import SimpleTestCase, TestCase

from analyses.track_b.condition_reader import read_program_conditions
from analyses.track_b.contracts import RiskInputError
from analyses.track_b.programs import check_program, program_fingerprint
from .test_track_b_programs import NOW, applicant, plan, program, review


def sourced(target="신청 대상: 예비창업자", exclusions="휴·폐업 기업 제외", **changes):
    sections = {
        "aply_trgt": "일반인", "aply_trgt_ctnt": target, "aply_excl_trgt_ctnt": exclusions,
        "supt_regin": "전국", "biz_enyy": "예비창업자", "biz_trgt_age": "제한 없음", "prfn_matr": "",
    }
    sections.update(changes)
    p = program()
    p["qualification_sections"] = sections
    p["eligibility_text"] = "\n".join(dict.fromkeys(v for v in sections.values() if v))
    return p


class ConditionReaderTests(SimpleTestCase):
    def parse(self, p):
        return read_program_conditions(p)

    def test_literal_target_and_operating_exclusion_are_source_bound(self):
        p = sourced()
        result = self.parse(p)
        self.assertEqual(result["review"]["status"], "COMPLETE")
        self.assertEqual({c["field"] for c in result["review"]["conditions"]}, {"startup_stage", "requirement_operating"})
        for c in result["review"]["conditions"]:
            self.assertIn(c["evidence_quote"], p["eligibility_text"])
        self.assertEqual(check_program(p, applicant()["facts"], review=result["review"], now=NOW)["eligibility_status"], "MATCHED")

    def test_source_age_tags_do_not_become_canonical_stage_restrictions(self):
        p = sourced(target="예비창업자 또는 창업 7년 이내 기업",
                    biz_enyy="예비창업자,1년미만,3년미만,7년미만")
        result = self.parse(p)
        self.assertEqual(result["review"]["status"], "PARTIAL")
        self.assertFalse(any(c["field"] == "startup_stage" for c in result["review"]["conditions"]))
        self.assertEqual(result["stage_mapping"]["values"], [])

    def test_cross_line_alternative_does_not_enforce_first_branch(self):
        p = sourced(target="예비창업자 대상\n또는 창업 7년 이내 기업")
        result = self.parse(p)
        self.assertTrue(result["tentative_conditions"])
        self.assertFalse(any(c["field"] == "startup_stage" for c in result["review"]["conditions"]))
        response = check_program(p, applicant(startup_stage={"answer_status": "ANSWERED", "value": "GROWTH"})["facts"],
                                 review=result["review"], now=NOW)
        self.assertEqual(response["eligibility_status"], "NEEDS_REVIEW")

    def test_exception_does_not_reject_valid_alternative_group(self):
        p = sourced(target="예비창업자 대상\n단, 초기창업자도 신청 가능")
        result = self.parse(p)
        self.assertEqual(result["review"]["status"], "PARTIAL")
        self.assertFalse(any(c["field"] == "startup_stage" for c in result["review"]["conditions"]))

    def test_stated_stage_list_is_or_within_the_same_condition(self):
        for phrase in ("예비창업자 또는 초기창업자", "예비·초기 창업자"):
            p = sourced(target=phrase)
            result = self.parse(p)
            self.assertEqual(result["review"]["status"], "COMPLETE")
            stage = next(c for c in result["review"]["conditions"] if c["field"] == "startup_stage")
            self.assertEqual((stage["op"], set(stage["value"])), ("IN", {"PRE_STARTUP", "EARLY"}))

    def test_no_exclusion_field_is_unknown_not_no_exclusions(self):
        p = sourced(exclusions="")
        result = self.parse(p)
        self.assertEqual(result["review"]["status"], "PARTIAL")
        self.assertIn("EXCLUSION_MISSING_OR_UNREAD", [r["reason"] for r in result["unresolved"]])

    def test_explicit_no_exclusions_is_recognized(self):
        for text in ("없음", "해당 없음", "신청 제외 대상: 없음"):
            result = self.parse(sourced(exclusions=text))
            self.assertEqual(result["review"]["status"], "COMPLETE")

    def test_regional_metadata_alone_is_not_business_address_requirement(self):
        result = self.parse(sourced(supt_regin="서울"))
        self.assertEqual(result["review"]["status"], "PARTIAL")
        self.assertFalse(any(c["field"] == "business_region" for c in result["review"]["conditions"]))
        self.assertFalse(result["metadata_hints"]["supt_regin"]["is_binding_condition"])

    def test_explicit_business_region_aliases_are_compared_consistently(self):
        p = sourced(target="예비창업자 대상\n사업장 소재지: 광주광역시", supt_regin="광주")
        parsed = self.parse(p)
        self.assertEqual(parsed["review"]["status"], "COMPLETE")
        for value in ("광주", "광주광역시"):
            facts = applicant(business_region={"answer_status": "ANSWERED", "value": value})["facts"]
            self.assertEqual(check_program(p, facts, review=parsed["review"], now=NOW)["eligibility_status"], "MATCHED")
        facts = applicant(business_region={"answer_status": "ANSWERED", "value": "광주시"})["facts"]
        self.assertEqual(check_program(p, facts, review=parsed["review"], now=NOW)["eligibility_status"], "NEEDS_REVIEW")

    def test_region_list_is_in_not_multiple_and_conditions(self):
        p = sourced(target="예비창업자 대상\n사업장 소재지: 서울특별시 또는 경기도")
        parsed = self.parse(p)
        c = next(c for c in parsed["review"]["conditions"] if c["field"] == "business_region")
        self.assertEqual((c["op"], set(c["value"])), ("IN", {"서울", "경기"}))

    def test_residence_head_office_relocation_and_district_are_not_guessed(self):
        for phrase in ("광주 거주자", "서울 본사 소재 기업", "선정 후 서울 이전 가능 기업", "관내 소재 기업"):
            with self.subTest(phrase=phrase):
                result = self.parse(sourced(target=phrase))
                self.assertEqual(result["review"]["status"], "PARTIAL")
                self.assertFalse(any(c["field"] == "business_region" for c in result["review"]["conditions"]))

    def test_preferences_do_not_become_mandatory_region(self):
        p = sourced(target="예비창업자 대상\n※ 우선선발 대상: 광주 거주자")
        parsed = self.parse(p)
        self.assertTrue(parsed["preferences"])
        self.assertEqual(parsed["review"]["status"], "COMPLETE")
        self.assertFalse(any(c["field"] == "business_region" for c in parsed["review"]["conditions"]))

    def test_mandatory_words_inside_preferences_require_review(self):
        result = self.parse(sourced(prfn_matr="팀원 확인서 필수"))
        self.assertEqual(result["review"]["status"], "PARTIAL")

    def test_relative_age_never_uses_collection_date_as_reference(self):
        p = sourced(target="공고일 기준 업력 7년 이하 기업")
        result = self.parse(p)
        self.assertFalse(any(c["field"] == "founded_on" for c in result["review"]["conditions"]))
        self.assertIn("RELATIVE_AGE_REFERENCE_REQUIRED", [r["reason"] for r in result["unresolved"]])

    def test_absolute_founding_date_is_supported_without_legal_defaults(self):
        p = sourced(target="예비창업자 대상\n설립일: 2025-01-01 이후")
        parsed = self.parse(p)
        c = next(c for c in parsed["review"]["conditions"] if c["field"] == "founded_on")
        self.assertEqual((c["op"], c["value"]), ("GTE", "2025-01-01"))

    def test_invalid_date_and_strict_boundaries_are_not_relaxed(self):
        for phrase in ("설립일: 2025-02-30 이후", "설립일: 2025-01-01 초과"):
            parsed = self.parse(sourced(target=phrase))
            self.assertEqual(parsed["review"]["status"], "PARTIAL")
            self.assertFalse(any(c["field"] == "founded_on" for c in parsed["review"]["conditions"]))

    def test_team_range_and_representative_age_have_explicit_roles(self):
        p = sourced(target="예비창업자 대상\n팀 규모: 1명 이상 5명 이하\n대표자 연령: 만 19세 이상 만 39세 이하")
        parsed = self.parse(p)
        self.assertEqual(parsed["review"]["status"], "COMPLETE")
        self.assertEqual(sum(c["field"] == "team_size" for c in parsed["review"]["conditions"]), 2)
        self.assertEqual(sum(c["field"] == "requirement_representative_age" for c in parsed["review"]["conditions"]), 2)
        check = check_program(p, applicant()["facts"], review=parsed["review"], now=NOW)
        self.assertEqual(check["eligibility_status"], "NEEDS_REVIEW")

    def test_worker_count_or_all_members_age_is_not_team_or_representative_age(self):
        for phrase in ("상시근로자 5인 이하", "창업팀 전원 만 19~39세"):
            parsed = self.parse(sourced(target=phrase))
            self.assertEqual(parsed["review"]["status"], "PARTIAL")
            self.assertFalse(any(c["field"] in {"team_size", "requirement_representative_age"} for c in parsed["review"]["conditions"]))

    def test_contradictory_sources_are_not_universal_disqualification(self):
        for target, field in (
            ("예비창업자 대상\n초기창업자 대상", "startup_stage"),
            ("사업장 소재지: 서울\n사업장 소재지: 경기", "business_region"),
            ("설립일: 2025-01-01 이후\n설립일: 2020-01-01 이전", "founded_on"),
        ):
            parsed = self.parse(sourced(target=target))
            self.assertEqual(parsed["review"]["status"], "PARTIAL")
            self.assertFalse(any(c["field"] == field for c in parsed["review"]["conditions"]))

    def test_external_references_are_kept_unresolved(self):
        parsed = self.parse(sourced(target="예비창업자 대상\n자세한 요건은 첨부 공고문 참조"))
        self.assertEqual(parsed["review"]["status"], "PARTIAL")
        self.assertIn("EXTERNAL_CONDITIONS_REFERENCED", [r["reason"] for r in parsed["unresolved"]])

    def test_age_metadata_is_not_automatically_a_representative_age_condition(self):
        parsed = self.parse(sourced(biz_trgt_age="만 20세 이상 ~ 만 39세 이하"))
        self.assertEqual(parsed["review"]["status"], "PARTIAL")
        self.assertFalse(any(c["field"] == "requirement_representative_age" for c in parsed["review"]["conditions"]))

    def test_all_age_metadata_does_not_create_restrictions(self):
        parsed = self.parse(sourced(biz_trgt_age="만 20세 미만,만 20세 이상 ~ 만 39세 이하,만 40세 이상"))
        self.assertEqual(parsed["review"]["status"], "COMPLETE")

    def test_content_hash_binds_section_roles_even_if_combined_text_same(self):
        p = sourced()
        before = program_fingerprint(p)
        p["qualification_sections"]["supt_regin"] = "서울"
        self.assertNotEqual(before, program_fingerprint(p))

    def test_unbound_section_cannot_produce_applied_conditions(self):
        p = sourced()
        p["eligibility_text"] = "공고 원문 일부만 전달됨"
        parsed = self.parse(p)
        self.assertEqual(parsed["review"]["status"], "PARTIAL")
        self.assertFalse(parsed["review"]["conditions"])

    def test_parser_preserves_source_and_performs_no_network_or_writes(self):
        p = sourced()
        before = deepcopy(p)
        with patch("socket.create_connection", side_effect=AssertionError("No network")):
            self.assertEqual(self.parse(p), self.parse(p))
        self.assertEqual(p, before)

    def test_institution_target_does_not_turn_metadata_into_startup_eligibility(self):
        p = sourced(target="창업기업 지원역량을 보유한 공공기관, 대학·연구기관, 민간기관",
                    biz_enyy="예비창업자,1년미만,3년미만,7년미만")
        parsed = self.parse(p)
        self.assertEqual(parsed["review"]["status"], "PARTIAL")
        self.assertFalse(any(c["field"] == "startup_stage" for c in parsed["review"]["conditions"]))

    def test_unknown_fields_or_corrupted_section_types_are_contract_errors(self):
        p = sourced()
        p["qualification_sections"]["supt_regin"] = ["서울"]
        with self.assertRaises(RiskInputError):
            self.parse(p)

    def test_auto_reader_is_used_by_plan_without_overriding_manual_review(self):
        p = sourced()
        output = plan([p])
        self.assertEqual(output["program_checks"][0]["eligibility_status"], "MATCHED")
        self.assertTrue(output["condition_parsing"])
        manual = review(p, [], status="PARTIAL")
        output = plan([p], reviews={p["id"]: manual})
        self.assertEqual(output["program_checks"][0]["eligibility_status"], "NEEDS_REVIEW")
        self.assertFalse(output["condition_parsing"])

    def test_literal_single_stage_can_fill_private_scoring_without_db_mutation(self):
        p = sourced()
        p["target_stage"] = None
        output = plan([p])
        self.assertEqual(len(output["program_recommendations"]), 1)
        self.assertEqual(output["program_recommendations"][0]["target_stage_origin"], "EXTRACTED_LITERAL")
        self.assertIsNone(p["target_stage"])

    def test_partial_multi_stage_is_not_fabricated_as_all(self):
        p = sourced(target="예비창업자 또는 초기창업자")
        p["target_stage"] = None
        output = plan([p])
        self.assertEqual(len(output["program_recommendations"]), 1)
        self.assertIsNone(output["program_recommendations"][0]["score_components"]["stage_fit"])
        self.assertEqual(output["program_recommendations"][0]["target_stage_origin"], "UNKNOWN")

    def test_program_decline_does_not_trigger_condition_reading(self):
        with patch("analyses.track_b.recommendations.read_program_conditions") as reader:
            result = plan([sourced()], programs_requested=False)
        reader.assert_not_called()
        self.assertFalse(result["condition_parsing"])


    def test_explicit_unrestricted_target_and_no_exclusions_without_sections(self):
        p = program(eligibility_text="신청 대상: 제한 없음\n제외 대상: 없음")
        parsed = self.parse(p)
        self.assertEqual(parsed["review"]["status"], "COMPLETE")
        self.assertFalse(parsed["review"]["conditions"])

    def test_preference_heading_with_no_spaces_stays_nonbinding(self):
        parsed = self.parse(sourced(target="예비창업자 대상\n※우선선발대상: 광주 거주자"))
        self.assertEqual(parsed["review"]["status"], "COMPLETE")
        self.assertTrue(parsed["preferences"])
        self.assertFalse(any(c["field"] == "business_region" for c in parsed["review"]["conditions"]))

    def test_operating_exclusion_with_implicit_enterprise_noun_is_recognized(self):
        parsed = self.parse(sourced(exclusions="휴·폐업 제외"))
        self.assertEqual(parsed["review"]["status"], "COMPLETE")
        self.assertTrue(any(c["field"] == "requirement_operating" for c in parsed["review"]["conditions"]))


    def test_relative_age_in_complex_text_is_a_bound_candidate_not_a_cutoff_date(self):
        parsed = self.parse(sourced(target="우수 아이템을 보유한 예비창업자 또는 창업 7년 이내 기업"))
        mention = next(m for m in parsed["candidate_mentions"] if m["kind"] == "BUSINESS_AGE")
        self.assertEqual(mention["values"]["years"], 7)
        self.assertIsNone(mention["values"]["reference_date"])
        self.assertFalse(mention["is_binding_condition"])
        self.assertFalse(any(c["field"] == "founded_on" for c in parsed["review"]["conditions"]))

    def test_age_subject_is_not_silently_changed_to_representative(self):
        parsed = self.parse(sourced(target="관내 거주 중인 청년(만19~39세) (창업팀 전원)"))
        mention = next(m for m in parsed["candidate_mentions"] if m["kind"] == "AGE_RANGE")
        self.assertEqual(mention["values"], {"minimum": 19, "maximum": 39, "subject": "ALL_TEAM_MEMBERS"})
        self.assertFalse(any(c["field"] == "requirement_representative_age" for c in parsed["review"]["conditions"]))

    def test_institution_and_location_candidates_are_quoted_but_not_enforced(self):
        p = sourced(target="창업기업 지원역량을 보유한 공공기관, 대학·연구기관\n선정 후 사업장 소재지 이전 가능")
        parsed = self.parse(p)
        kinds = {m["kind"] for m in parsed["candidate_mentions"]}
        self.assertTrue({"APPLICANT_KIND", "LOCATION_BASIS"} <= kinds)
        self.assertTrue(all(not m["is_binding_condition"] for m in parsed["candidate_mentions"]))
        for mention in parsed["candidate_mentions"]:
            self.assertIn(mention["context_quote"], p["eligibility_text"])


class ConditionReaderCommandTests(TestCase):
    def setUp(self):
        from datasets.test_support_programs import apply
        from datasets.test_kstartup_collection import row
        from datasets.models import SupportProgram
        apply([row(), row(pbanc_sn=102)])
        self.model = SupportProgram.objects.first()

    def test_read_only_report_is_bounded_and_existing_output_is_not_overwritten(self):
        from datasets.models import SupportProgram
        before = list(SupportProgram.objects.values("id", "source_payload", "collected_at", "embedding_vector"))
        with TemporaryDirectory() as directory:
            path = Path(directory) / "conditions.json"
            call_command("read_support_program_conditions", limit=1, output=str(path), stdout=StringIO())
            data = json.loads(path.read_text(encoding="utf-8"))
            self.assertEqual(data["summary"]["processed"], 1)
            self.assertFalse(data["summary"]["is_complete"])
            with self.assertRaises(CommandError):
                call_command("read_support_program_conditions", limit=1, output=str(path), stdout=StringIO())
            self.assertNotIn("private@example", path.read_text(encoding="utf-8"))
        self.assertEqual(list(SupportProgram.objects.values("id", "source_payload", "collected_at", "embedding_vector")), before)

    def test_invalid_limit_and_missing_id_fail_instead_of_empty_success(self):
        for options in ({"limit": 0}, {"program_ids": [99999]}):
            with self.assertRaises(CommandError):
                call_command("read_support_program_conditions", stdout=StringIO(), **options)
