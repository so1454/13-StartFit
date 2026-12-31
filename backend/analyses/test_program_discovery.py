from copy import deepcopy
from unittest.mock import patch

from django.test import SimpleTestCase, TestCase

from analyses.test_track_b_programs import (
    NOW, applicant, condition, fact, plan, program, review, risks,
)
from analyses.track_b.program_discovery import selected_program_detail
from analyses.track_b.programs import check_program


class DiscoveryPolicyTests(SimpleTestCase):
    def test_partial_source_is_recommended_without_claiming_eligible(self):
        p = program()
        result = plan([p], reviews={1: review(p, status="PARTIAL")})
        card = result["program_recommendations"][0]
        self.assertEqual(card["recommendation_status"], "RECOMMENDED")
        self.assertEqual(card["eligibility_status"], "NEEDS_REVIEW")
        self.assertNotIn("questions", card)
        self.assertNotIn("condition_results", card)
        self.assertIn("살펴보기", result["recommendations"][0]["title"])
        self.assertNotIn("신청 준비", result["recommendations"][0]["title"])

    def test_no_parser_review_or_official_link_does_not_hide_relevant_candidate(self):
        p = program(source_url=None)
        result = plan([p], reviews={})
        self.assertEqual(len(result["program_recommendations"]), 1)
        self.assertEqual(result["program_recommendations"][0]["eligibility_status"], "NEEDS_REVIEW")
        self.assertIn("program.source_url", result["program_checks"][0]["missing_evidence"])

    def test_source_and_user_unknowns_are_distinct_and_questions_are_lazy(self):
        p = program()
        result = plan([p], ap=applicant(business_region={"answer_status":"UNANSWERED","value":None}),
                      reviews={1:review(p, [condition("business_region","EQ","광주","사업장 소재지","광주")], status="PARTIAL")})
        detail = selected_program_detail(result, 1)
        self.assertEqual(len(detail["questions"]), 1)
        self.assertEqual(detail["questions"][0]["field"], "business_region")
        self.assertEqual(detail["questions"][0]["input_type"], "text")
        self.assertEqual(detail["questions"][0]["label"], "사업장 소재지")
        self.assertIn("program.remaining_conditions", detail["source_items_to_verify"])
        self.assertNotIn("program.remaining_conditions", [q["field"] for q in detail["questions"]])

    def test_unknown_and_none_responses_are_not_repeated_questions(self):
        p=program()
        for state in ("UNKNOWN","NONE"):
            with self.subTest(state=state):
                result=plan([p], ap=applicant(business_region={"answer_status":state,"value":None}),
                            reviews={1:review(p,[condition("business_region","EQ","광주","사업장","광주")])})
                detail=selected_program_detail(result,1)
                self.assertFalse(detail["questions"])
                self.assertEqual(detail["eligibility_status"],"NEEDS_REVIEW")

    def test_answer_reuses_shared_field_and_excludes_only_real_mismatch(self):
        p,other=program(),program(2)
        reviews={q["id"]:review(q,[condition("business_region","EQ","광주","사업장","광주")]) for q in (p,other)}
        missing=plan([p,other],ap=applicant(business_region={"answer_status":"UNANSWERED","value":None}),reviews=reviews)
        self.assertEqual(len(missing["program_recommendations"]),2)
        matching=plan([p,other],reviews=reviews)
        self.assertTrue(all(q["eligibility_status"]=="MATCHED" for q in matching["program_recommendations"]))
        self.assertTrue(all(not selected_program_detail(matching,i)["questions"] for i in (1,2)))
        failed=plan([p,other],ap=applicant(business_region=fact("서울")),reviews=reviews)
        self.assertFalse(failed["program_recommendations"])

    def test_missing_stage_category_and_period_do_not_block_discovery(self):
        p=program(category=None,target_stage=None,period_valid=False)
        result=plan([p],ap=applicant(startup_stage={"answer_status":"UNANSWERED","value":None}),reviews={})
        card=result["program_recommendations"][0]
        self.assertIsNone(card["score_components"]["stage_fit"])
        self.assertIsNone(card["score_components"]["support_fit"])
        self.assertIsNone(card["score_components"]["deadline_score"])
        self.assertIsNone(card["category"])
        self.assertIsNone(card["risk_type"])
        self.assertEqual(card["application_status"],"UNKNOWN")

    def test_unknown_period_does_not_hide_a_known_disqualification(self):
        p=program(period_valid=False)
        r=review(p,[condition()])
        check=check_program(p,applicant(startup_stage=fact("GROWTH"))["facts"],review=r,now=NOW)
        self.assertEqual(check["eligibility_status"],"INELIGIBLE")
        self.assertFalse(plan([p],ap=applicant(startup_stage=fact("GROWTH")),reviews={1:r})["program_recommendations"])

    def test_closed_history_and_scheduled_are_separate_no_application_tasks(self):
        p=program(end_date="2026-12-17")
        future=program(2,start_date="2026-12-19")
        result=plan([p,future])
        self.assertFalse(result["program_recommendations"])
        self.assertEqual(len(result["reference_programs"]),1)
        self.assertEqual(len(result["upcoming_programs"]),1)
        self.assertFalse(result["recommendations"])
        self.assertIn("다음 모집 일정 미확인",result["reference_programs"][0]["schedule_note"])

    def test_institution_operator_recruitment_is_excluded_but_incubatee_is_not(self):
        institution=program(title="AI 기술 사업화 주관기관 모집 공고")
        tenant=program(2,title="대학교 창업보육센터 AI 입주기업 모집")
        result=plan([institution,tenant])
        self.assertEqual([p["support_program_id"] for p in result["program_recommendations"]],[2])
        self.assertEqual(result["program_discovery_summary"]["excluded_institution_count"],1)

    def test_operator_proposal_is_not_a_recipient_program(self):
        p=program(title="스타트업 아카데미 프로그램 운영 제안 모집공고")
        self.assertFalse(plan([p])["program_recommendations"])

    def test_sector_focus_outweighs_incidental_platform_word(self):
        unrelated=program(title="바이오 기술협력 플랫폼",description="AI 시제품 검증 플랫폼",category="RND")
        relevant=program(2,title="AI 시제품 기술 검증",category="RND")
        result=plan([unrelated,relevant],idea_text="AI 시제품 기술 검증")
        self.assertEqual(result["program_recommendations"][0]["support_program_id"],2)
        bio=next(p for p in result["program_recommendations"] if p["support_program_id"]==1)
        self.assertEqual(bio["score_components"]["sector_mismatch_penalty"],.35)

    def test_plain_training_does_not_claim_customer_validation_support(self):
        p=program(title="무료 AI 교육",description="온라인 강의",category="MENTORING")
        card=plan([p],idea_text="AI 고객 인터뷰 수요 검증")["program_recommendations"][0]
        self.assertNotIn("고객·시장 검증",card["matched_support_needs"])

    def test_explicit_past_deadline_is_not_recommended_with_invalid_period_metadata(self):
        p=program(end_date="2026-12-17",period_valid=False)
        result=plan([p])
        self.assertFalse(result["program_recommendations"])
        self.assertEqual(len(result["reference_programs"]),1)

    def test_long_program_title_keeps_task_within_storage_limit(self):
        p=program(title="AI"+"긴제목"*90)
        task=plan([p],reviews={})["recommendations"][0]
        self.assertLessEqual(len(task["title"]),250)

    def test_ai_keyword_inside_korean_title_is_recognized(self):
        p=program(title="부산AI실증지원센터",description="고성능 컴퓨터 지원",category=None)
        card=plan([p],idea_text="AI 서비스 성능 테스트")["program_recommendations"][0]
        self.assertIn("AI",card["matched_topics"])
        self.assertEqual(card["score_components"]["topic_overlap"],1.)

    def test_no_relevance_is_not_filled_by_deadline_or_stage(self):
        p=program(title="ZZZZZ",description="YYYYY",hashtags=[],category=None)
        result=plan([p],idea_text="xxxxx")
        self.assertFalse(result["program_recommendations"])
        self.assertEqual(len(result["unranked_programs"]),1)

    def test_unknown_feature_weights_are_omitted_not_zero_imputed(self):
        p=program(target_stage=None,category=None)
        result=plan([p],reviews={})
        components=result["program_recommendations"][0]["score_components"]
        self.assertNotIn("stage_fit",components["effective_weights"])
        self.assertNotIn("support_fit",components["effective_weights"])
        self.assertAlmostEqual(sum(components["effective_weights"].values()),1.)

    def test_no_gap_does_not_gain_a_fake_funding_risk(self):
        result=plan([program()],reviews={})
        self.assertIsNone(result["program_recommendations"][0]["risk_type"])
        self.assertTrue(all(t["risk_type"] is None for t in result["recommendations"]))

    def test_declining_resources_skips_questions_and_all_resource_pools(self):
        result=plan([program()],programs_requested=False)
        self.assertFalse(result["program_checks"])
        for key in ("program_recommendations","reference_programs","upcoming_programs"):
            self.assertEqual(result[key],[])

    def test_selection_is_read_only_and_only_saved_candidates_are_exposed(self):
        result=plan([program()],reviews={})
        before=deepcopy(result)
        self.assertIsNone(selected_program_detail(result,999))
        selected_program_detail(result,1)
        self.assertEqual(before,result)


class DiscoveryStorageAPITests(TestCase):
    # Reuse fixture setup, not the earlier test methods.
    from analyses.test_track_b_storage import TrackBStorageAPITests as Fixture
    setUpTestData=classmethod(Fixture.setUpTestData.__func__)
    setUp=Fixture.setUp
    store=Fixture.store
    first_task=Fixture.first_task
    completion=Fixture.completion

    def candidate_result(self):
        from datasets.models import SupportProgram
        from analyses.track_b.service import calculate_saved_report
        p=program()
        obj=SupportProgram.objects.create(source_name=p["source_name"],external_id=p["external_id"],title=p["title"])
        p["id"]=obj.pk
        result=calculate_saved_report(self.report,requester_id=self.owner.pk,programs_requested=True,
                    program_snapshots=[p],condition_reviews={p["id"]:review(p,status="PARTIAL")},now=NOW)
        return p,result

    def test_pending_candidate_is_stored_and_selectable_by_owner_only(self):
        p,result=self.candidate_result()
        with patch("analyses.track_b.storage.calculate_saved_report",return_value=result):
            data=self.store(programs_requested=True).data
        self.assertEqual(data["program_discovery_summary"]["recommended_count"],1)
        self.assertEqual(data["program_recommendations"][0]["eligibility_status"],"NEEDS_REVIEW")
        url=f"/api/v1/reports/{self.report.pk}/programs/{p['id']}/"
        self.assertEqual(self.client.get(url).status_code,200)
        self.client.force_authenticate(self.other)
        self.assertEqual(self.client.get(url).status_code,404)
        self.client.force_authenticate(None)
        self.assertEqual(self.client.get(url).status_code,401)

    def test_selected_answer_uses_existing_version_api_and_keeps_old_report(self):
        from analyses.services.orchestrator import run_idea_analysis
        from analyses.track_b.service import calculate_saved_report
        from ideas.models import IdeaVersion
        p,_=self.candidate_result()
        rules=review(p,[
            condition("business_region","EQ","광주","사업장 소재지","광주"),
            condition("requirement_operating","EQ",True,"운영 상태","운영 중"),
        ],status="PARTIAL")
        before=calculate_saved_report(self.report,requester_id=self.owner.pk,programs_requested=True,
                    program_snapshots=[p],condition_reviews={p["id"]:rules},now=NOW)
        with patch("analyses.track_b.storage.calculate_saved_report",return_value=before):
            self.store(programs_requested=True)
        url=f"/api/v1/reports/{self.report.pk}/programs/{p['id']}/"
        detail=self.client.get(url).data
        self.assertEqual(len(detail["questions"]),1)
        question=detail["questions"][0]
        self.assertEqual(question["input_type"],"boolean")
        self.assertIsNone(question["save_path"])
        body={key:getattr(self.version,key) for key in (
            "problem_statement","solution_summary","target_customer","core_technology",
            "revenue_model","preparation_stage","has_mvp","has_funding_need",
        )}
        body["applicant_context"]={key:self.version.applicant_context[key]
                                   for key in ("business_region","founded_on","team_size")}
        body["supplemental_inputs"]=deepcopy(self.version.supplemental_inputs)
        body["supplemental_inputs"]["responses"][question["response_key"]]=fact(True)
        response=self.client.post(f"/api/v1/ideas/{self.version.idea_id}/versions/",body,format="json")
        self.assertEqual(response.status_code,201,response.data)
        version=IdeaVersion.objects.get(idea_id=self.version.idea_id,version_no=2)
        new_report,_=run_idea_analysis(version,use_live_embedding=False,use_external_apis=False,use_ai_comparison=False)
        after=calculate_saved_report(new_report,requester_id=self.owner.pk,programs_requested=True,
                    program_snapshots=[p],condition_reviews={p["id"]:rules},now=NOW)
        self.assertFalse(selected_program_detail(after,p["id"])["questions"])
        self.assertTrue(next(r for r in after["program_checks"][0]["condition_results"]
                             if r["field"]=="requirement_operating")["matched"])
        self.assertEqual(len(self.client.get(url).data["questions"]),1)

    def test_unrun_or_unselected_detail_is_404(self):
        url=f"/api/v1/reports/{self.report.pk}/programs/999/"
        self.assertEqual(self.client.get(url).status_code,404)
        self.store()
        self.assertEqual(self.client.get(url).status_code,404)

    def test_old_draft_recalculates_discovery_but_final_is_immutable(self):
        self.store()
        self.report.refresh_from_db()
        old=self.report.track_b_result
        old.pop("program_discovery_version")
        self.report.track_b_result=old
        self.report.save(update_fields=["track_b_result"])
        self.assertFalse(self.store().data["cached"])
        self.report.refresh_from_db()
        self.report.track_b_result.pop("program_discovery_version")
        self.report.status="COMPLETED"
        self.report.save(update_fields=["track_b_result","status"])
        with patch("analyses.track_b.storage.calculate_saved_report",side_effect=AssertionError("immutable")):
            self.assertTrue(self.store().data["cached"])

    def test_clear_ineligible_or_closed_tamper_cannot_persist_as_candidate(self):
        for field,value in (("eligibility_status","INELIGIBLE"),("application_status","CLOSED")):
            with self.subTest(field=field):
                p,result=self.candidate_result()
                result["program_recommendations"][0][field]=value
                with patch("analyses.track_b.storage.calculate_saved_report",return_value=result):
                    response=self.client.post(self.url,{"programs_requested":True},format="json")
                self.assertEqual(response.status_code,400)
                from datasets.models import SupportProgram
                SupportProgram.objects.filter(pk=p["id"]).delete()

    def test_card_condition_detail_keeps_saved_source_after_program_changes(self):
        p,result=self.candidate_result()
        with patch("analyses.track_b.storage.calculate_saved_report",return_value=result):
            self.store(programs_requested=True)
        from datasets.models import SupportProgram
        SupportProgram.objects.filter(pk=p["id"]).update(title="바뀐 제목")
        detail=self.client.get(f"/api/v1/reports/{self.report.pk}/programs/{p['id']}/").data
        self.assertEqual(detail["program"]["title"],p["title"])
        self.assertTrue(detail["result_is_current"])
