import copy
import json
from datetime import date
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from django.core.management import call_command
from django.core.management.base import CommandError
from django.db import DatabaseError
from django.test import TestCase
from rest_framework.test import APIClient

from .models import SupportProgram
from .services.kstartup_normalizer import normalize_records
from .services.program_importer import ProgramImportError, import_programs, validate_program_bundle
from .test_kstartup_collection import row

TODAY = date(2026, 12, 18)
STAMP = "2026-12-18T10:00:00+09:00"
LATER = "2026-12-18T11:00:00+09:00"


def bundle(rows, stamp=STAMP, complete=True):
    return normalize_records(rows, stamp, TODAY, {
        "mode": "live", "is_complete": complete, "recruiting_filter": "Y",
    })


def apply(rows, stamp=STAMP, complete=True, dry_run=False):
    fields, partial = validate_program_bundle(bundle(rows, stamp, complete))
    return import_programs(fields, partial, dry_run=dry_run)


class SupportProgramImportTests(TestCase):
    def test_reimport_preserves_id_and_refreshes_observed_time(self):
        first = apply([row()])
        obj = SupportProgram.objects.get()
        pk = obj.pk
        second = apply([row()])
        self.assertEqual((first.created, second.unchanged), (1, 1))
        self.assertEqual(SupportProgram.objects.get().pk, pk)
        apply([row()], LATER)
        obj.refresh_from_db()
        self.assertEqual(obj.collected_at.isoformat(), "2026-12-18T02:00:00+00:00")

    def test_newer_content_updates_and_old_snapshot_does_not_revert(self):
        apply([row()])
        result = apply([row(biz_pbanc_nm="수정된 공식 공고")], LATER)
        self.assertEqual(result.updated, 1)
        result = apply([row()])
        self.assertEqual(result.stale, 1)
        self.assertEqual(SupportProgram.objects.get().title, "수정된 공식 공고")

    def test_equal_timestamp_conflict_rolls_back_the_whole_batch(self):
        apply([row()])
        with self.assertRaises(ProgramImportError):
            apply([row(pbanc_sn=102), row(biz_pbanc_nm="충돌한 공고")])
        self.assertEqual(SupportProgram.objects.count(), 1)
        self.assertEqual(SupportProgram.objects.get().title, "AI 시제품 검증 지원")

    def test_invalid_later_record_prevents_partial_write(self):
        payload = bundle([row(), row(pbanc_sn=102)])
        payload["programs"][1]["source_payload"]["pbanc_ntrp_nm"] = "기관" * 151
        with self.assertRaises(ProgramImportError):
            fields, partial = validate_program_bundle(payload)
            import_programs(fields, partial)
        self.assertFalse(SupportProgram.objects.exists())

    def test_partial_and_empty_imports_preserve_historical_and_missing_notices(self):
        apply([row(), row(pbanc_sn=102, rcrt_prgs_yn="N", pbanc_rcpt_end_dt="20251231", pbanc_rcpt_bgng_dt="20251201")])
        result = apply([row()], LATER, complete=False)
        self.assertTrue(result.partial)
        apply([], LATER)
        self.assertEqual(SupportProgram.objects.count(), 2)
        old = SupportProgram.objects.get(external_id="102")
        self.assertEqual(old.source_payload["normalization"]["recruiting_flag"], "N")
        self.assertEqual(SupportProgram.objects.get(external_id="101").source_payload["normalization"]["recruiting_flag"], "Y")

    def test_explicit_closed_record_only_changes_that_notice(self):
        apply([row(), row(pbanc_sn=102)])
        apply([row(rcrt_prgs_yn="N")], LATER)
        self.assertEqual(SupportProgram.objects.get(external_id="101").normalization["recruiting_flag"], "N")
        self.assertEqual(SupportProgram.objects.get(external_id="102").normalization["recruiting_flag"], "Y")

    def test_unknown_fields_are_preserved_as_null_with_raw_conditions(self):
        apply([row(biz_enyy="예비창업자,3년미만,7년미만", supt_biz_clsfc="시설·공간·보육")])
        obj = SupportProgram.objects.get()
        self.assertIsNone(obj.target_stage)
        self.assertIsNone(obj.program_category)
        self.assertEqual(obj.source_payload["raw"]["biz_enyy"], "예비창업자,3년미만,7년미만")
        self.assertIn("target_stage_needs_review", obj.normalization["needs_review"])
        self.assertNotIn("prch_cnpl_no", obj.source_payload["raw"])

    def test_text_change_invalidates_embedding_but_date_only_change_does_not(self):
        apply([row()])
        obj = SupportProgram.objects.get()
        obj.embedding_vector = [0.1, 0.2]
        obj.save(update_fields=["embedding_vector"])
        result = apply([row(pbanc_rcpt_end_dt="20270131")], LATER)
        obj.refresh_from_db()
        self.assertEqual(obj.embedding_vector, [0.1, 0.2])
        self.assertEqual(result.embeddings_invalidated, 0)
        result = apply([row(pbanc_ctnt="새로운 지원 내용")], "2026-12-18T12:00:00+09:00")
        obj.refresh_from_db()
        self.assertIsNone(obj.embedding_vector)
        self.assertEqual(result.embeddings_invalidated, 1)

    def test_dry_run_does_not_create_or_update(self):
        apply([row()])
        result = apply([row(biz_pbanc_nm="변경"), row(pbanc_sn=102)], LATER, dry_run=True)
        self.assertEqual((result.created, result.updated), (1, 1))
        self.assertEqual(SupportProgram.objects.count(), 1)
        self.assertEqual(SupportProgram.objects.get().title, "AI 시제품 검증 지원")

    def test_duplicate_ids_incorrect_count_and_unaware_time_are_rejected(self):
        original = bundle([row()])
        examples = []
        duplicate = copy.deepcopy(original)
        duplicate["programs"].append(copy.deepcopy(duplicate["programs"][0]))
        duplicate["counts"]["normalized"] = duplicate["counts"]["received"] = 2
        examples.append(duplicate)
        count = copy.deepcopy(original)
        count["counts"]["normalized"] = 99
        examples.append(count)
        stamp = copy.deepcopy(original)
        stamp["collected_at"] = "2026-12-18T10:00:00"
        examples.append(stamp)
        for payload in examples:
            with self.subTest(payload=payload["collected_at"]), self.assertRaises(ProgramImportError):
                validate_program_bundle(payload)

    def test_command_reads_bundle_and_refuses_credentials(self):
        with TemporaryDirectory() as directory:
            path = Path(directory) / "programs.json"
            path.write_text(json.dumps(bundle([row()]), ensure_ascii=False), encoding="utf-8")
            call_command("import_support_programs", path, stdout=StringIO())
            self.assertEqual(SupportProgram.objects.count(), 1)
            path.write_text(json.dumps(bundle([row(biz_pbanc_nm="credential-sentinel", pbanc_sn=102)])), encoding="utf-8")
            with patch.dict("os.environ", {"DATA_GO_KR_API_KEY": "credential-sentinel"}), self.assertRaises(CommandError):
                call_command("import_support_programs", path, stdout=StringIO())
            self.assertEqual(SupportProgram.objects.count(), 1)

    def test_database_failure_is_sanitized_and_rolls_back(self):
        with TemporaryDirectory() as directory:
            path = Path(directory) / "programs.json"
            path.write_text(json.dumps(bundle([row(), row(pbanc_sn=102)])), encoding="utf-8")
            manager = SupportProgram.objects
            create = manager.create
            calls = 0

            def failing_create(**fields):
                nonlocal calls
                calls += 1
                if calls == 2:
                    raise DatabaseError("sensitive internal detail")
                return create(**fields)

            with patch.object(manager, "create", side_effect=failing_create), self.assertRaises(CommandError) as ctx:
                call_command("import_support_programs", path, stdout=StringIO())
            self.assertNotIn("sensitive", str(ctx.exception))
            self.assertFalse(SupportProgram.objects.exists())


class SupportProgramAPITests(TestCase):
    def setUp(self):
        self.client = APIClient()
        patcher = patch("django.utils.timezone.localdate", return_value=TODAY)
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_public_list_and_detail_show_past_notice_as_reference(self):
        apply([row(), row(pbanc_sn=102, rcrt_prgs_yn="N", pbanc_rcpt_bgng_dt="20251201", pbanc_rcpt_end_dt="20251231")])
        response = self.client.get("/api/v1/datasets/programs/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["count"], 2)
        old = SupportProgram.objects.get(external_id="102")
        response = self.client.get(f"/api/v1/datasets/programs/{old.pk}/")
        self.assertEqual(response.data["application_status"], "CLOSED")
        self.assertEqual(response.data["reference_note"], "지난 모집 참고 · 다음 일정 미확인")
        self.assertNotIn("source_payload", response.data)
        self.assertNotIn("embedding_vector", response.data)
        self.assertEqual(response.data["description"], "AI & SW")

    def test_active_filter_matches_current_date_status_in_all_boundary_cases(self):
        examples = [
            row(pbanc_sn=101, pbanc_rcpt_end_dt="20261218"),
            row(pbanc_sn=102, pbanc_rcpt_end_dt="20261217"),
            row(pbanc_sn=103, pbanc_rcpt_bgng_dt="20261219"),
            row(pbanc_sn=104, pbanc_rcpt_end_dt=None),
            row(pbanc_sn=105, pbanc_rcpt_end_dt="상시 모집"),
            row(pbanc_sn=106, pbanc_rcpt_bgng_dt="20260230", pbanc_rcpt_end_dt="상시"),
            row(pbanc_sn=107, rcrt_prgs_yn="N"),
            row(pbanc_sn=108, pbanc_rcpt_bgng_dt="20270101"),
        ]
        apply(examples)
        expected = {obj.pk for obj in SupportProgram.objects.all() if obj.application_status == "OPEN"}
        response = self.client.get("/api/v1/datasets/programs/?active_only=true")
        actual = {item["id"] for item in response.data["results"]}
        self.assertEqual(actual, expected)
        self.assertEqual(len(actual), 2)

    def test_passing_deadline_closes_notice_without_reimport(self):
        apply([row(pbanc_rcpt_end_dt="20261218")])
        obj = SupportProgram.objects.get()
        self.assertEqual(obj.application_status, "OPEN")
        with patch("django.utils.timezone.localdate", return_value=date(2026, 12, 19)):
            self.assertEqual(obj.application_status, "CLOSED")
            response = self.client.get("/api/v1/datasets/programs/?active_only=true")
        self.assertEqual(response.data["count"], 0)

    def test_category_stage_and_search_filters_and_invalid_values(self):
        apply([
            row(), row(pbanc_sn=102, biz_enyy="전체"),
            row(pbanc_sn=103, biz_enyy="예비창업자,7년미만"),
            row(pbanc_sn=104, supt_biz_clsfc="기술개발"),
        ])
        response = self.client.get("/api/v1/datasets/programs/?stage=PRE_STARTUP&category=FUNDING&q=시제품")
        self.assertEqual(response.data["count"], 2)
        for query in ("stage=OTHER", "category=OTHER", "active_only=maybe"):
            with self.subTest(query=query):
                self.assertEqual(self.client.get("/api/v1/datasets/programs/?" + query).status_code, 400)

    def test_unknown_and_official_future_are_not_predicted_notices(self):
        apply([row(pbanc_rcpt_end_dt=None), row(pbanc_sn=102, pbanc_rcpt_bgng_dt="20261220")])
        unknown = SupportProgram.objects.get(external_id="101")
        scheduled = SupportProgram.objects.get(external_id="102")
        self.assertEqual(unknown.application_status, "UNKNOWN")
        self.assertEqual(scheduled.application_status, "SCHEDULED")

    def test_api_is_read_only_and_missing_notice_returns_404(self):
        self.assertEqual(self.client.post("/api/v1/datasets/programs/", {}, format="json").status_code, 405)
        self.assertEqual(self.client.get("/api/v1/datasets/programs/99999/").status_code, 404)
