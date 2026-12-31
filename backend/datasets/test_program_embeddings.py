from copy import deepcopy
from io import StringIO
from unittest.mock import patch

from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import TestCase

from .models import SupportProgram
from .services.program_embeddings import (
    MAX_TEXT_CHARACTERS, embed_programs, embedding_text, has_current_embedding,
)
from .test_kstartup_collection import row
from .test_support_programs import apply, LATER

VECTOR = [0.01] * 512
MOCK_PATH = "datasets.services.program_embeddings.get_text_embedding"


class ProgramEmbeddingTests(TestCase):
    def setUp(self):
        apply([row()])

    def generate(self, **options):
        return embed_programs(SupportProgram.objects.all(), **options)

    @patch(MOCK_PATH, return_value=VECTOR)
    def test_generation_has_provenance_and_second_run_makes_no_call(self, api):
        before = SupportProgram.objects.get().collected_at
        result = self.generate()
        obj = SupportProgram.objects.get()
        self.assertEqual(result.generated, 1)
        self.assertEqual(len(obj.embedding_vector), 512)
        self.assertTrue(has_current_embedding(obj))
        self.assertEqual(obj.normalization["embedding"]["model"], "text-embedding-3-small")
        self.assertEqual(obj.collected_at, before)
        result = self.generate()
        self.assertEqual(result.skipped, 1)
        api.assert_called_once()

    @patch(MOCK_PATH, return_value=VECTOR)
    def test_same_snapshot_and_date_only_import_preserve_vector_and_metadata(self, api):
        self.generate()
        old = deepcopy(SupportProgram.objects.get().normalization["embedding"])
        self.assertEqual(apply([row()]).unchanged, 1)
        apply([row(pbanc_rcpt_end_dt="20270131")], LATER)
        obj = SupportProgram.objects.get()
        self.assertEqual(obj.normalization["embedding"], old)
        self.assertEqual(obj.embedding_vector, VECTOR)
        self.assertEqual(self.generate().skipped, 1)
        api.assert_called_once()

    @patch(MOCK_PATH, return_value=VECTOR)
    def test_body_change_clears_vector_and_metadata_then_regenerates(self, api):
        self.generate()
        old = SupportProgram.objects.get().normalization["embedding"]["source_hash"]
        self.assertEqual(apply([row(pbanc_ctnt="새 지원 내용")], LATER).embeddings_invalidated, 1)
        obj = SupportProgram.objects.get()
        self.assertIsNone(obj.embedding_vector)
        self.assertNotIn("embedding", obj.normalization)
        self.generate()
        obj.refresh_from_db()
        self.assertNotEqual(obj.normalization["embedding"]["source_hash"], old)
        self.assertEqual(api.call_count, 2)

    def test_invalid_vectors_fail_without_fake_embedding(self):
        for vector in (None, [0.1], [0.0] * 512, [True] * 512, [float("nan")] * 512, [float("inf")] * 512):
            with self.subTest(kind=str(vector)[:15]), patch(MOCK_PATH, return_value=vector):
                self.assertEqual(self.generate().failed, 1)
                obj = SupportProgram.objects.get()
                self.assertIsNone(obj.embedding_vector)
                self.assertEqual(obj.normalization["embedding"]["status"], "failed")

    @patch(MOCK_PATH, return_value=VECTOR)
    def test_force_failure_keeps_valid_existing_embedding(self, api):
        self.generate()
        api.return_value = None
        self.assertEqual(self.generate(force=True).failed, 1)
        obj = SupportProgram.objects.get()
        self.assertEqual(obj.embedding_vector, VECTOR)
        self.assertTrue(has_current_embedding(obj))
        self.assertEqual(obj.normalization["embedding"]["last_attempt_status"], "failed")

    @patch(MOCK_PATH, return_value=None)
    def test_consecutive_failures_stop_before_remaining_records(self, api):
        apply([row(pbanc_sn=i) for i in range(102, 107)])
        result = self.generate(limit=20)
        self.assertEqual((result.failed, api.call_count), (3, 3))
        self.assertTrue(result.stopped_after_failures)

    @patch(MOCK_PATH, return_value=VECTOR)
    def test_limit_then_resume_skips_previous_records(self, api):
        apply([row(pbanc_sn=102), row(pbanc_sn=103)])
        first = self.generate(limit=2)
        self.assertEqual(first.generated, 2)
        self.assertTrue(first.limit_reached)
        second = self.generate(limit=2)
        self.assertEqual((second.generated, second.skipped, api.call_count), (1, 2, 3))

    def test_response_for_outdated_content_is_not_saved(self):
        def change_during_request(text):
            apply([row(pbanc_ctnt="호출 도중 바뀐 내용")], LATER)
            return VECTOR

        with patch(MOCK_PATH, side_effect=change_during_request):
            self.assertEqual(self.generate().stale, 1)
        self.assertIsNone(SupportProgram.objects.get().embedding_vector)

    def test_description_is_cleaned_and_input_is_bounded_without_raw_contact_fields(self):
        obj = SupportProgram.objects.get()
        obj.source_payload["raw"]["prch_cnpl_no"] = "contact-sentinel"
        obj.source_payload["normalization"]["description"] = "<b>가</b>" * 10000
        obj.source_payload["normalization"]["support_summary"] = "나" * 10000
        text = embedding_text(obj)
        self.assertLessEqual(len(text), MAX_TEXT_CHARACTERS)
        self.assertNotIn("contact-sentinel", text)
        self.assertNotIn("<b>", text)
        self.assertIn("공고명:", text)

    @patch(MOCK_PATH, return_value=VECTOR)
    def test_missing_metadata_and_model_change_require_regeneration(self, api):
        self.generate()
        obj = SupportProgram.objects.get()
        obj.source_payload["normalization"]["embedding"]["model"] = "old-model"
        obj.save(update_fields=["source_payload"])
        self.assertEqual(self.generate().generated, 1)
        self.assertEqual(api.call_count, 2)

    @patch(MOCK_PATH)
    def test_dry_run_has_no_request_or_write_even_without_key(self, api):
        with patch.dict("os.environ", {"GMS_API_KEY": ""}):
            call_command("embed_support_programs", dry_run=True, stdout=StringIO())
        api.assert_not_called()
        self.assertIsNone(SupportProgram.objects.get().embedding_vector)
        self.assertNotIn("embedding", SupportProgram.objects.get().normalization)

    @patch(MOCK_PATH, return_value=None)
    def test_command_failure_is_nonzero_and_retryable(self, api):
        with patch.dict("os.environ", {"GMS_API_KEY": "test-key"}), self.assertRaises(CommandError):
            call_command("embed_support_programs", stdout=StringIO())
        with patch.dict("os.environ", {"GMS_API_KEY": ""}), self.assertRaises(CommandError):
            call_command("embed_support_programs", stdout=StringIO())

    @patch(MOCK_PATH, return_value=VECTOR)
    def test_command_selection_and_active_filter(self, api):
        apply([row(pbanc_sn=102, rcrt_prgs_yn="N")])
        closed = SupportProgram.objects.get(external_id="102")
        with patch.dict("os.environ", {"GMS_API_KEY": "test-key"}):
            call_command("embed_support_programs", closed.pk, active_only=True, stdout=StringIO())
            api.assert_not_called()
            call_command("embed_support_programs", closed.pk, stdout=StringIO())
            api.assert_called_once()
            with self.assertRaises(CommandError):
                call_command("embed_support_programs", 99999, stdout=StringIO())
        self.assertIsNone(SupportProgram.objects.get(external_id="101").embedding_vector)
