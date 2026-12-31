import json
from datetime import date
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock, patch

import requests
from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import SimpleTestCase

from .services.kstartup_client import KStartupClient, KStartupError, parse_page
from .services.kstartup_normalizer import normalize_record, normalize_records, parse_date, safe_url

COLLECTED = "2026-12-18T12:00:00+09:00"
TODAY = date(2026, 12, 18)


def row(**changes):
    original = {
        "pbanc_sn": 101, "biz_pbanc_nm": "<b>AI 시제품 검증 지원</b>",
        "pbanc_ntrp_nm": "가상 창업지원기관", "sprv_inst": "공공기관",
        "supt_biz_clsfc": "사업화", "biz_enyy": "예비창업자",
        "aply_trgt": "일반인", "aply_trgt_ctnt": "예비창업자 대상",
        "aply_excl_trgt_ctnt": "휴·폐업 제외", "supt_regin": "전국",
        "biz_trgt_age": "제한 없음", "pbanc_ctnt": "<p>AI &amp; SW</p><script>doBad()</script>",
        "support_ctnt": "검증 비용 지원", "rcrt_prgs_yn": "Y",
        "pbanc_rcpt_bgng_dt": "20261201", "pbanc_rcpt_end_dt": "20261231",
        "detl_pg_url": "https://www.k-startup.go.kr/example?pbancSn=101",
        "prch_cnpl_no": "010-example-private", "aply_mthd_eml_rcpt_istc": "private@example.test",
    }
    original.update(changes)
    return original


def page(records, number=1, size=2, matched=None, total=None):
    matched = len(records) if matched is None else matched
    return {
        "data": records, "page": number, "perPage": size, "currentCount": len(records),
        "matchCount": matched, "totalCount": matched if total is None else total,
    }


def response(payload, status=200):
    return Mock(status_code=status, content=b"{}", json=Mock(return_value=payload))


class AnnouncementNormalizerTests(SimpleTestCase):
    def test_preserves_source_and_cleans_html_without_guessing_eligibility(self):
        result = normalize_record(row(), COLLECTED, TODAY)
        self.assertEqual(result["title"], "AI 시제품 검증 지원")
        self.assertEqual(result["organization_name"], "가상 창업지원기관")
        self.assertEqual(result["description"], "AI & SW")
        self.assertEqual(result["program_category"], "FUNDING")
        self.assertEqual(result["target_stage"], "PRE_STARTUP")
        self.assertEqual(result["application_status"], "OPEN")
        self.assertIn("제외 대상: 휴·폐업 제외", result["eligibility_summary"])
        self.assertIn("AI", result["hashtags"])
        self.assertNotIn("prch_cnpl_no", result["source_payload"])
        self.assertNotIn("aply_mthd_eml_rcpt_istc", result["source_payload"])

    def test_mixed_or_unknown_conditions_are_not_all_or_funding(self):
        result = normalize_record(row(
            biz_enyy="예비창업자,3년미만,7년미만", supt_biz_clsfc="시설·공간·보육"
        ), COLLECTED, TODAY)
        self.assertIsNone(result["target_stage"])
        self.assertIsNone(result["program_category"])
        self.assertIn("target_stage_needs_review", result["needs_review"])
        self.assertEqual(result["source_payload"]["biz_enyy"], "예비창업자,3년미만,7년미만")

    def test_invalid_missing_and_always_open_dates_are_distinct(self):
        for value in ("20260230", "2026121", "2026-2-03", "곧 마감"):
            with self.subTest(value=value):
                self.assertEqual(parse_date(value), (None, "invalid"))
        missing = normalize_record(row(pbanc_rcpt_end_dt=None), COLLECTED, TODAY)
        self.assertIsNone(missing["apply_end_date"])
        self.assertFalse(missing["is_always_open"])
        self.assertEqual(missing["application_status"], "UNKNOWN")
        always = normalize_record(row(pbanc_rcpt_end_dt="상시 모집"), COLLECTED, TODAY)
        self.assertTrue(always["is_always_open"])
        self.assertEqual(always["application_status"], "OPEN")

    def test_closed_flag_future_dates_and_inverted_dates(self):
        examples = [
            ({"pbanc_rcpt_end_dt": "20261217"}, "CLOSED"),
            ({"rcrt_prgs_yn": "N"}, "CLOSED"),
            ({"pbanc_rcpt_bgng_dt": "20261220"}, "SCHEDULED"),
            ({"pbanc_rcpt_bgng_dt": "20270101"}, "UNKNOWN"),
        ]
        for fields, expected in examples:
            with self.subTest(fields=fields):
                result = normalize_record(row(**fields), COLLECTED, TODAY)
                self.assertEqual(result["application_status"], expected)

    def test_unsafe_urls_are_not_stored(self):
        for url in ("javascript:alert(1)", "//example.test", "https://user:pw@example.test", "https://example.test/?serviceKey=secret"):
            with self.subTest(url=url):
                self.assertIsNone(safe_url(url))
                result = normalize_record(row(detl_pg_url=url), COLLECTED, TODAY)
                self.assertIsNone(result["detail_url"])
                self.assertIsNone(result["source_payload"]["detl_pg_url"])

    def test_duplicate_ids_and_bad_records_are_accounted_for(self):
        rows = [row(), row(biz_pbanc_nm="중복 변경"), {}, None, row(pbanc_sn=True), row(pbanc_sn=102)]
        bundle = normalize_records(rows, COLLECTED, TODAY, {})
        self.assertEqual(bundle["counts"]["received"], 6)
        self.assertEqual(bundle["counts"]["normalized"], 2)
        self.assertEqual(bundle["counts"]["duplicates"], 1)
        self.assertEqual(bundle["counts"]["rejected"], 3)
        self.assertIn("duplicate_content_conflict", bundle["programs"][0]["needs_review"])
        self.assertEqual(bundle["programs"][0]["title"], "AI 시제품 검증 지원")

    def test_valid_empty_result_is_a_zero_collection(self):
        bundle = normalize_records([], COLLECTED, TODAY, {"is_complete": True})
        self.assertEqual(bundle["counts"]["normalized"], 0)
        self.assertEqual(bundle["rejected"], [])


class AnnouncementClientTests(SimpleTestCase):
    def test_key_encoding_and_explicit_json_filter(self):
        session = Mock()
        session.get.return_value = response(page([row()]))
        client = KStartupClient("abc%2Bdef%3D", session)
        client.fetch_page(per_page=2)
        params = session.get.call_args.kwargs["params"]
        self.assertEqual(params["serviceKey"], "abc+def=")
        self.assertEqual(params["returnType"], "json")
        self.assertEqual(params["cond[rcrt_prgs_yn::EQ]"], "Y")
        self.assertFalse(session.get.call_args.kwargs["allow_redirects"])

    def test_collects_all_pages_and_marks_page_limit(self):
        session = Mock()
        session.get.side_effect = [
            response(page([row(), row(pbanc_sn=102)], matched=3)),
            response(page([row(pbanc_sn=103)], number=2, matched=3)),
        ]
        records, metadata = KStartupClient("test-key", session).collect(per_page=2)
        self.assertEqual(len(records), 3)
        self.assertTrue(metadata["is_complete"])
        session.get.side_effect = None
        session.get.return_value = response(page([row(), row(pbanc_sn=102)], matched=3))
        _, metadata = KStartupClient("test-key", session).collect(per_page=2, max_pages=1)
        self.assertFalse(metadata["is_complete"])

    def test_count_changes_are_reported_as_non_snapshot(self):
        session = Mock()
        session.get.side_effect = [
            response(page([row(), row(pbanc_sn=102)], matched=4)),
            response(page([row(pbanc_sn=103)], number=2, matched=3)),
        ]
        _, metadata = KStartupClient("test-key", session).collect(per_page=2)
        self.assertFalse(metadata["is_complete"])
        self.assertFalse(metadata["count_stable"])

    def test_upstream_errors_never_echo_credentials(self):
        for failure in (requests.Timeout("serviceKey=SECRET"), requests.ConnectionError("https://test/?serviceKey=SECRET")):
            session = Mock()
            session.get.side_effect = failure
            with self.subTest(failure=type(failure).__name__), self.assertRaises(KStartupError) as ctx:
                KStartupClient("SECRET", session).fetch_page()
            self.assertNotIn("SECRET", str(ctx.exception))
            self.assertNotIn("serviceKey", str(ctx.exception))
        for status in (401, 403, 429, 500):
            session = Mock()
            session.get.return_value = response({}, status)
            with self.subTest(status=status), self.assertRaises(KStartupError):
                KStartupClient("SECRET", session).fetch_page()

    def test_malformed_envelopes_are_errors_instead_of_zero(self):
        examples = [None, {"data": None}, {"data": []}, page([], number=2), page([], matched=1, total=0)]
        for payload in examples:
            with self.subTest(payload=payload), self.assertRaises(KStartupError):
                parse_page(payload, 1, 2)
        session = Mock()
        session.get.return_value = response(None)
        session.get.return_value.json.side_effect = ValueError("serviceKey=SECRET")
        with self.assertRaises(KStartupError) as ctx:
            KStartupClient("SECRET", session).fetch_page()
        self.assertNotIn("SECRET", str(ctx.exception))

    def test_empty_success_and_parameter_validation(self):
        self.assertEqual(parse_page(page([]), 1, 2).records, [])
        client = KStartupClient("test-key", Mock())
        for args in ({"page": 0}, {"per_page": 0}, {"recruiting": "ALL"}):
            with self.subTest(args=args), self.assertRaises(KStartupError):
                client.fetch_page(**args)
        with self.assertRaises(KStartupError):
            client.collect(max_pages=0)


class CollectSupportProgramsCommandTests(SimpleTestCase):
    def setUp(self):
        self.directory = TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.root = Path(self.directory.name)

    def test_offline_roundtrip_and_refuses_overwrite(self):
        source = self.root / "source.json"
        target = self.root / "output.json"
        source.write_text(json.dumps({"data": [row()]}), encoding="utf-8")
        call_command("collect_support_programs", input=source, output=target, as_of="2026-12-18", stdout=StringIO())
        payload = json.loads(target.read_text(encoding="utf-8"))
        self.assertEqual(payload["programs"][0]["external_id"], "101")
        self.assertEqual(payload["collection"]["mode"], "offline")
        self.assertIsNone(payload["collection"]["is_complete"])
        original = target.read_bytes()
        with self.assertRaises(CommandError):
            call_command("collect_support_programs", input=source, output=target)
        self.assertEqual(target.read_bytes(), original)

    def test_missing_input_and_api_failure_do_not_create_output(self):
        target = self.root / "output.json"
        with self.assertRaises(CommandError):
            call_command("collect_support_programs", input=self.root / "missing.json", output=target)
        with patch("datasets.management.commands.collect_support_programs.KStartupClient", side_effect=KStartupError("안전한 오류")):
            with self.assertRaises(CommandError):
                call_command("collect_support_programs", output=target)
        self.assertFalse(target.exists())

    def test_secret_echo_is_not_written(self):
        source = self.root / "source.json"
        target = self.root / "output.json"
        source.write_text(json.dumps([row(biz_pbanc_nm="credential-sentinel")]), encoding="utf-8")
        with patch.dict("os.environ", {"DATA_GO_KR_API_KEY": "credential-sentinel"}):
            with self.assertRaises(CommandError):
                call_command("collect_support_programs", input=source, output=target)
        self.assertFalse(target.exists())
