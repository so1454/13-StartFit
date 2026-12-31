from unittest.mock import patch
from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.test import TestCase, SimpleTestCase
from rest_framework.test import APIClient
from .interview import interpret_turn


class InterviewInterpretationTests(SimpleTestCase):
    def test_presence_only_is_a_followup_answer_not_a_customer(self):
        for text in ["있음", "ㅇㅇ", "있어요", "네"]:
            with self.subTest(text=text), patch("ideas.interview.chat_json", return_value={
                "intent": "ANSWER", "reply": "그 사람은 어떤 상황인가요?",
                "candidate": {"value": text, "quote": text, "confirmation": False},
            }):
                result = interpret_turn({"field": "target_customer", "utterance": text,
                    "context": {"solution_summary": "카페 마감 빵 예약 앱"},
                    "messages": [{"role": "assistant", "content": "주변에 이용하고 싶은 사람이 있나요?"}]})
            self.assertEqual(result["intent"], "QUESTION")
            self.assertIsNone(result["candidate"])
            self.assertIn("상황", result["reply"])

    def test_required_defer_and_user_voice_reply_offer_field_help(self):
        for field in ["title", "target_customer", "solution_summary"]:
            for intent in ["DEFER", "QUESTION", "UNCERTAIN"]:
                with self.subTest(field=field, intent=intent), patch("ideas.interview.chat_json", return_value={
                    "intent": intent, "reply": "나중에 답할게요.", "candidate": None,
                }):
                    result = interpret_turn({"field": field, "utterance": "그냥 넘어갈게요"})
                self.assertIsNone(result["candidate"])
                self.assertNotEqual(result["reply"], "나중에 답할게요.")
                self.assertIn("?", result["reply"])

    def test_cost_not_estimated_is_a_valid_explicit_choice(self):
        text = "아직 필요한 비용을 계산해보지 않았어요"
        with patch("ideas.interview.chat_json", return_value={
            "intent": "ANSWER", "reply": "", "candidate": {
                "value": "COST_NOT_ESTIMATED", "quote": text, "confirmation": False},
        }):
            result = interpret_turn({"field": "funding_answer", "utterance": text})
        self.assertEqual(result["intent"], "ANSWER")
        self.assertEqual(result["candidate"]["value"], "COST_NOT_ESTIMATED")

    def test_overlong_final_value_asks_to_shorten_instead_of_service_failure(self):
        for field, limit in [("title", 150), ("target_customer", 200), ("revenue_model", 100)]:
            text = "가" * (limit + 1)
            with self.subTest(field=field), patch("ideas.interview.chat_json", return_value={
                "intent": "ANSWER", "reply": "", "candidate": {"value": text, "quote": text},
            }):
                result = interpret_turn({"field": field, "utterance": text})
            self.assertEqual(result["intent"], "CLARIFY")
            self.assertIn(str(limit), result["reply"])

    def test_question_or_uncertainty_never_becomes_answer(self):
        for intent in ["QUESTION", "UNCERTAIN", "CLARIFY", "OUT_OF_SCOPE", "DEFER"]:
            with patch("ideas.interview.chat_json", return_value={
                "intent": intent, "reply": "왜 어려운지부터 같이 확인할까요?",
                "candidate": {"value": "YES", "quote": "모르겠어요"},
            }):
                result = interpret_turn({"field": "market_validation.validated", "utterance": "모르겠어요"})
                self.assertEqual(result["intent"], intent)
                self.assertIsNone(result["candidate"])

    def test_free_choice_interpretation_has_verbatim_user_evidence(self):
        with patch("ideas.interview.chat_json", return_value={
            "intent": "ANSWER", "reply": "화면만 있고 기능 실행은 아직 안 되는 상태군요.",
            "candidate": {"value": "NONE", "quote": "화면만 그렸고 눌러도 동작은 안 해요", "confirmation": False},
        }):
            result = interpret_turn({"field": "mvp_answer", "utterance": "화면만 그렸고 눌러도 동작은 안 해요"})
            self.assertEqual(result["candidate"]["value"], "NONE")

    def test_hallucinated_quote_assistant_quote_and_unknown_choice_are_not_confirmed(self):
        data = {"field": "mvp_answer", "utterance": "몰라요", "messages": [{"role": "assistant", "content": "사용할 수 있어요"}]}
        for value, quote in [("ANSWERED", "사실을 지어냈어요"), ("ANSWERED", "사용할 수 있어요")]:
            with patch("ideas.interview.chat_json", return_value={
                "intent": "ANSWER", "reply": "", "candidate": {"value": value, "quote": quote},
            }):
                self.assertIsNone(interpret_turn(data))
        with patch("ideas.interview.chat_json", return_value={
            "intent": "ANSWER", "reply": "어떤 부분이 낯선가요?", "candidate": {"value": "UNKNOWN", "quote": "몰라요"},
        }):
            self.assertEqual(interpret_turn(data)["intent"], "UNCERTAIN")

    def test_masked_context_and_no_ai_money_calculation(self):
        with patch("ideas.interview.chat_json", return_value={
            "intent": "ANSWER", "reply": "", "candidate": {"value": "7000000", "quote": "인건비 월 200만원씩 3개월"},
        }) as ai:
            self.assertIsNone(interpret_turn({
                "field": "funding.expected_cost", "utterance": "인건비 월 200만원씩 3개월 test@example.org",
                "context": {"funding.period": "3개월"}, "messages": [],
            }))
            payload = ai.call_args.args[1]
            self.assertNotIn("test@example.org", payload)
            self.assertIn("[REDACTED]", payload)

    def test_free_text_answer_does_not_require_ai_rewriting(self):
        utterance = "테스트하기 귀찮은 개발자를 위한 시스템"
        with patch("ideas.interview.chat_json", return_value={"intent": "ANSWER", "reply": "설명해주신 아이디어군요.", "candidate": None}):
            result = interpret_turn({"field": "solution_summary", "utterance": utterance})
            self.assertEqual(result["candidate"]["value"], utterance)
            self.assertFalse(result["candidate"]["confirmation"])
        with patch("ideas.interview.chat_json", return_value={"intent": "QUESTION", "reply": "어떤 부분이 어려운가요?", "candidate": None}):
            self.assertIsNone(interpret_turn({"field": "solution_summary", "utterance": "꼭 적어야 하나요?"})["candidate"])

    def test_model_quoting_its_own_next_question_keeps_the_actual_free_answer(self):
        utterance = "화장품에 대한 유해약품을 알려주는 앱"
        question = "이 앱의 주요 기능이나 타겟 고객에 대해 설명해 주실 수 있나요?"
        for candidate in [
            {"value": "주요 기능이나 타겟 고객에 대한 설명", "quote": question, "confirmation": False},
            {"value": utterance}, {"value": utterance, "quote": utterance, "answer_status": []}, {}, None,
        ]:
            with self.subTest(candidate=candidate), patch("ideas.interview.chat_json", return_value={
                "intent": "ANSWER", "reply": question, "candidate": candidate,
            }):
                result = interpret_turn({"field": "solution_summary", "utterance": utterance,
                    "messages": [{"role": "user", "content": utterance}]})
                self.assertEqual(result["candidate"]["value"], utterance)
                self.assertFalse(result["candidate"]["confirmation"])

    def test_answer_needs_no_model_written_reply_but_questions_still_do(self):
        utterance = "화장품 성분 정보를 알려주는 앱"
        with patch("ideas.interview.chat_json", return_value={"intent": "ANSWER", "candidate": None}):
            self.assertEqual(interpret_turn({"field": "solution_summary", "utterance": utterance})["candidate"]["value"], utterance)
        diagnostics = {}
        with patch("ideas.interview.chat_json", return_value={"intent": "QUESTION", "candidate": None}):
            self.assertIsNone(interpret_turn({"field": "solution_summary", "utterance": "이 질문이 무슨 뜻인가요?"}, diagnostics=diagnostics))
        self.assertEqual(diagnostics["reason"], "INVALID_RESPONSE")

    def test_old_absence_is_not_a_candidate_for_a_different_current_answer(self):
        data = {"field": "funding.purpose", "utterance": "인건비 10만원",
                "messages": [{"role": "user", "content": "없음"}]}
        with patch("ideas.interview.chat_json", return_value={
            "intent": "ANSWER", "reply": "", "candidate": {
                "value": "없음", "quote": "없음", "confirmation": True,
            },
        }):
            result = interpret_turn(data)
        self.assertEqual(result["candidate"]["value"], "인건비 10만원")
        self.assertFalse(result["candidate"]["confirmation"])

    def test_verbatim_answer_has_no_meaning_to_reconfirm(self):
        for utterance in ["없음", "없어 그런거", "서버 임대"]:
            with patch("ideas.interview.chat_json", return_value={
                "intent": "ANSWER", "reply": "", "candidate": {
                    "value": utterance, "quote": utterance, "confirmation": True,
                },
            }):
                result = interpret_turn({"field": "funding.step", "utterance": utterance})
                self.assertFalse(result["candidate"]["confirmation"])

    def test_semantic_absence_keeps_original_and_needs_no_confirmation(self):
        utterance = "지금 별도로 진행할 준비 계획은 전혀 세우지 않았어요."
        with patch("ideas.interview.chat_json", return_value={
            "intent": "ANSWER", "reply": "", "candidate": {
                "value": utterance, "quote": utterance, "confirmation": True, "answer_status": "NONE",
            },
        }):
            result = interpret_turn({"field": "funding.step", "utterance": utterance})
        self.assertEqual(result["candidate"]["answer_status"], "NONE")
        self.assertEqual(result["candidate"]["value"], utterance)
        self.assertFalse(result["candidate"]["confirmation"])

    def test_title_does_not_rename_or_reconfirm_user_supplied_name(self):
        utterance = "이름은 장바구니 도우미로 할게요"
        for value, expected in [("장바구니 도우미", "장바구니 도우미"),
                                ("구매할 물건을 정리하는 앱", utterance)]:
            with patch("ideas.interview.chat_json", return_value={
                "intent": "ANSWER", "reply": "이 이름으로 정리할까요?",
                "candidate": {"value": value, "quote": utterance, "confirmation": True},
            }):
                result = interpret_turn({"field": "title", "utterance": utterance,
                    "context": {"solution_summary": "구매할 물건을 정리하는 앱"}})
            self.assertEqual(result["candidate"]["value"], expected)
            self.assertFalse(result["candidate"]["confirmation"])

    def test_normalized_amount_uses_original_without_rejecting_the_turn(self):
        for utterance in ["500000", "50만원", "인건비 50만원", "인건비 월 50만원"]:
            with self.subTest(utterance=utterance), patch("ideas.interview.chat_json", return_value={
                "intent": "ANSWER", "reply": "", "candidate": {
                    "value": "500000", "quote": "500000", "confirmation": False,
                },
            }):
                result = interpret_turn({"field": "funding.expected_cost", "utterance": utterance})
                self.assertEqual(result["candidate"]["value"], utterance)
                self.assertFalse(result["candidate"]["confirmation"])

    def test_reworded_text_requires_confirmation(self):
        with patch("ideas.interview.chat_json", return_value={
            "intent": "ANSWER", "reply": "이렇게 정리해볼까요?",
            "candidate": {"value": "온라인 판매자", "quote": "혼자서 쇼핑몰을 해요", "confirmation": False},
        }):
            result = interpret_turn({"field": "target_customer", "utterance": "혼자서 쇼핑몰을 해요"})
            self.assertTrue(result["candidate"]["confirmation"])


class InterviewApiTests(TestCase):
    def test_invisible_only_text_is_rejected_before_ai(self):
        self.client.force_authenticate(self.user)
        with patch("ideas.interview.chat_json") as ai:
            response = self.client.post(self.url, {**self.body, "utterance": "\u200b\u200c\u200d"}, format="json")
        self.assertEqual(response.status_code, 400)
        ai.assert_not_called()

    def setUp(self):
        cache.clear()
        self.client = APIClient()
        self.user = get_user_model().objects.create_user(username="interview", startup_stage="EARLY")
        self.url = "/api/v1/ideas/interview-turn/"
        self.body = {"field": "target_customer", "utterance": "답을 꼭 해야 하나요?", "context": {}, "messages": []}

    def test_requires_authentication_and_validates_before_ai(self):
        with patch("ideas.interview.chat_json") as ai:
            self.assertEqual(self.client.post(self.url, self.body, format="json").status_code, 401)
            self.client.force_authenticate(self.user)
            bad = {**self.body, "field": "overall_score"}
            self.assertEqual(self.client.post(self.url, bad, format="json").status_code, 400)
            ai.assert_not_called()

    def test_idea_sentence_continues_even_when_extractor_quotes_its_own_question(self):
        self.client.force_authenticate(self.user)
        body = {"field": "solution_summary", "utterance": "화장품에 대한 유해약품을 알려주는 앱",
                "messages": [{"role": "user", "content": "화장품에 대한 유해약품을 알려주는 앱"}]}
        with patch("ideas.interview.chat_json", return_value={
            "intent": "ANSWER", "reply": "주요 기능을 설명해 주실 수 있나요?",
            "candidate": {"value": "주요 기능 설명", "quote": "주요 기능을 설명해 주실 수 있나요?"},
        }):
            response = self.client.post(self.url, body, format="json")
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response.data["candidate"]["value"], body["utterance"])

    def test_unavailable_keeps_turn_uncommitted_and_question_is_not_answer(self):
        from .models import IdeaDraft, StartupIdea
        self.client.force_authenticate(self.user)
        with patch("ideas.interview.chat_json", return_value=None):
            response = self.client.post(self.url, self.body, format="json")
            self.assertEqual(response.status_code, 503)
            self.assertEqual(response.data["error"]["reason"], "AI_UNAVAILABLE")
        with patch("ideas.interview.chat_json", return_value={"intent": "QUESTION", "reply": "비교할 대상을 알기 위해 필요해요. 주변에서 이 불편을 겪는 사람이 있나요?", "candidate": None}):
            response = self.client.post(self.url, self.body, format="json")
            self.assertEqual(response.status_code, 200, response.data)
            self.assertIsNone(response.data["candidate"])
        self.assertEqual(IdeaDraft.objects.count(), 0)
        self.assertEqual(StartupIdea.objects.count(), 0)
