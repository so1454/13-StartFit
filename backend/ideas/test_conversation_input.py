import uuid

from django.contrib.auth import get_user_model
from django.test import TestCase, SimpleTestCase
from rest_framework.test import APIClient
from .serializers import Conversation


class ConversationStateValidationTests(SimpleTestCase):
    def test_legacy_and_new_state_are_validated(self):
        self.assertTrue(Conversation(data={"messages": [], "summary": ""}).is_valid())
        for state in [
            {"pending_costs": {"unrelated": {"raw": "100만원"}}},
            {"pending_costs": {"funding.expected_cost": {"raw": "x" * 2001}}},
            {"manual_fields": ["x" * 151]},
            {"unexpected": True},
        ]:
            serializer = Conversation(data={"messages": [], "summary": "", "input_state": state})
            self.assertFalse(serializer.is_valid(), state)


class ConversationStateStorageTests(TestCase):
    def test_private_draft_preserves_original_manual_and_pending_cost(self):
        owner = get_user_model().objects.create_user(username="conversation_owner", startup_stage="EARLY")
        other = get_user_model().objects.create_user(username="conversation_other", startup_stage="EARLY")
        client = APIClient()
        client.force_authenticate(owner)
        key = str(uuid.uuid4())
        state = {
            "raw_answers": {"funding.step": "시제품 개발이겠지?"},
            "manual_fields": ["funding.step"],
            "pending_costs": {"funding.expected_cost": {"raw": "인건비 월 200만원씩 3개월", "editing": False}},
        }
        response = client.post("/api/v1/ideas/drafts/", {
            "id": key, "title": "대화 상태", "inputs": {"solution_summary": "문의 분류"},
            "conversation": {"messages": [{"role": "user", "content": "원문"}], "summary": "", "input_state": state},
        }, format="json")
        self.assertEqual(response.status_code, 201, response.data)
        detail = client.get(f"/api/v1/ideas/drafts/{key}/")
        self.assertEqual(detail.data["conversation"]["input_state"], state)
        self.assertNotIn("funding.expected_cost", detail.data["inputs"].get("supplemental_inputs", {}).get("responses", {}))
        client.force_authenticate(other)
        self.assertEqual(client.get(f"/api/v1/ideas/drafts/{key}/").status_code, 403)
