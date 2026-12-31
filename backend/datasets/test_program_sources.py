from copy import deepcopy
from datetime import datetime, timezone
from io import StringIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock, patch

from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import SimpleTestCase, TestCase
import requests

from analyses.track_b.condition_reader import read_program_conditions
from analyses.track_b.program_data import program_snapshot
from datasets.models import SupportProgram
from datasets.services.program_sources import (
    MAX_PAGE_BYTES, ProgramSourceError, fetch_official_source, official_url,
    parse_official_page, save_official_source, source_binding, valid_source,
)
from datasets.test_kstartup_collection import row
from datasets.test_support_programs import apply, LATER

URL = "https://www.k-startup.go.kr/web/contents/bizpbanc-ongoing.do?schM=view&pbancSn=101"


def html(title="AI 시제품 검증 지원", target="예비창업자 대상", exclusions="휴·폐업 기업 제외"):
    excluded = "" if exclusions is None else (
        '<li class="dot_list"><div class="table_inner"><p class="tit">제외대상</p>'
        '<p class="txt">' + exclusions + '</p></div></li>'
    )
    return (
        '<html><div id="scrTitle"><h3>' + title + '</h3></div><ul>'
        '<li class="dot_list"><div class="table_inner"><p class="tit">신청대상</p>'
        '<p class="txt">' + target + '</p></div></li>' + excluded +
        '<li class="dot_list"><p class="tit">연락처</p><p class="txt">PHONE-PRIVATE</p></li></ul>'
        '<div class="board_file"><ul><li><a class="file_bg">가상 공고문.pdf</a>'
        '<a name="downloadBtn" href="/afile/fileDownload/fictional-101">다운로드</a></li></ul></div>'
        '<script>var secret="JS-PRIVATE";</script></html>'
    )


def program_dict():
    return {
        "source_name": "KSTARTUP", "external_id": "101", "title": "AI 시제품 검증 지원",
        "detail_url": URL, "source_payload": {"raw": {"pbanc_sn": 101}},
    }


def parse(text=None, program=None):
    return parse_official_page(html() if text is None else text, program or program_dict(), datetime.now(timezone.utc).isoformat())


class OfficialSourceParserTests(SimpleTestCase):
    def test_extracts_labeled_target_exclusions_and_attachment_provenance(self):
        source = parse()
        self.assertEqual(source["sections"]["aply_excl_trgt_ctnt"], "휴·폐업 기업 제외")
        self.assertEqual(source["attachments"][0]["format"], "pdf")
        self.assertTrue(valid_source(program_dict(), source))
        self.assertNotIn("PHONE-PRIVATE", json.dumps(source))
        self.assertNotIn("JS-PRIVATE", json.dumps(source))

    def test_missing_exclusions_are_not_replaced_with_none(self):
        source = parse(html(exclusions=None))
        self.assertEqual(source["status"], "PARTIAL")
        self.assertIn("aply_excl_trgt_ctnt", source["missing_sections"])
        self.assertNotIn("aply_excl_trgt_ctnt", source["sections"])

    def test_wrong_title_or_error_page_cannot_be_attached(self):
        for page in (html(title="다른 공고"), "<h1>접근 제한</h1>"):
            with self.assertRaises(ProgramSourceError):
                parse(page)

    def test_official_id_host_scheme_and_credentials_are_checked_before_fetch(self):
        for url in (
            "http://www.k-startup.go.kr/web/contents/bizpbanc-ongoing.do?pbancSn=101",
            "https://localhost/web/contents/bizpbanc-ongoing.do?pbancSn=101",
            "https://www.k-startup.go.kr.evil.test/web/contents/bizpbanc-ongoing.do?pbancSn=101",
            URL.replace("101", "999"), URL + "&pbancSn=999",
            URL.replace("www.k-startup", "user:password@www.k-startup"),
        ):
            with self.subTest(url=url), self.assertRaises(ProgramSourceError):
                official_url({**program_dict(), "detail_url": url})

    def test_ambiguous_duplicate_sections_fail_closed(self):
        extra = '<li class="dot_list"><p class="tit">제외대상</p><p class="txt">서로 다른 조건</p></li>'
        with self.assertRaises(ProgramSourceError):
            parse(html().replace("</html>", extra + "</html>"))

    def test_unsupported_markup_does_not_pick_up_unrelated_text(self):
        page = html(exclusions=None).replace("</html>", "<p>제외대상 없음</p></html>")
        source = parse(page)
        self.assertEqual(source["missing_sections"], ["aply_excl_trgt_ctnt"])

    def test_no_baseline_or_url_change_reuses_an_old_source(self):
        source = parse()
        for field, value in (("title", "변경 공고"), ("external_id", "102"), ("detail_url", URL.replace("101", "102"))):
            changed = {**program_dict(), field: value}
            self.assertFalse(valid_source(changed, source))

    def test_raw_target_change_invalidates_source_binding(self):
        source = parse()
        changed = deepcopy(program_dict())
        changed["source_payload"]["raw"]["aply_trgt_ctnt"] = "새로운 조건"
        self.assertFalse(valid_source(changed, source))

    def test_fetch_is_streamed_bounded_and_does_not_follow_redirects(self):
        response = Mock(status_code=200, headers={"content-type": "text/html;charset=utf-8"})
        response.iter_content.return_value = [html().encode()]
        session = Mock()
        session.get.return_value = response
        source = fetch_official_source(program_dict(), session=session, retrieved_at=datetime.now(timezone.utc).isoformat())
        self.assertTrue(source["sections"])
        self.assertEqual(session.get.call_args.kwargs["allow_redirects"], False)
        self.assertTrue(session.get.call_args.kwargs["stream"])
        response.close.assert_called_once()

    def test_redirect_non_html_and_oversized_responses_are_not_parsed(self):
        for status, mime, chunks in (
            (302, "text/html", []), (200, "application/pdf", []),
            (200, "text/html", [b"x" * (MAX_PAGE_BYTES+1)]),
        ):
            response = Mock(status_code=status, headers={"content-type": mime})
            response.iter_content.return_value = chunks
            session = Mock()
            session.get.return_value = response
            with self.assertRaises(ProgramSourceError):
                fetch_official_source(program_dict(), session=session, retrieved_at=datetime.now(timezone.utc).isoformat())
            response.close.assert_called_once()

    def test_connection_errors_do_not_expose_exception_secrets(self):
        session = Mock()
        session.get.side_effect = requests.ConnectionError("secret-auth-details")
        with self.assertRaises(ProgramSourceError) as caught:
            fetch_official_source(program_dict(), session=session, retrieved_at=datetime.now(timezone.utc).isoformat())
        self.assertNotIn("secret-auth-details", str(caught.exception))

    def test_html_size_and_timezone_are_validated(self):
        for page, stamp in ((html(), "2026-12-19T00:00:00"), ("x"*(MAX_PAGE_BYTES+1), datetime.now(timezone.utc).isoformat())):
            with self.assertRaises(ProgramSourceError):
                parse_official_page(page, program_dict(), stamp)


class OfficialSourceStorageTests(TestCase):
    def setUp(self):
        self.raw = row(detl_pg_url=URL, aply_excl_trgt_ctnt=None)
        apply([self.raw])
        self.program = SupportProgram.objects.get()

    def source(self):
        return parse(program=self.program)

    def test_save_preserves_original_raw_embedding_and_observed_timestamp(self):
        self.program.embedding_vector = [0.1] * 512
        self.program.save(update_fields=["embedding_vector"])
        original = deepcopy((self.program.source_payload["raw"], self.program.embedding_vector, self.program.collected_at))
        source = self.source()
        save_official_source(self.program.pk, source)
        self.program.refresh_from_db()
        self.assertEqual((self.program.source_payload["raw"], self.program.embedding_vector, self.program.collected_at), original)
        self.assertEqual(self.program.source_payload["eligibility_source"], source)

    def test_source_merges_into_read_only_snapshot_and_reader(self):
        save_official_source(self.program.pk, self.source())
        self.program.refresh_from_db()
        snapshot = program_snapshot(self.program)
        self.assertIn("휴·폐업 기업 제외", snapshot["eligibility_text"])
        parsed = read_program_conditions(snapshot)
        self.assertFalse(any(item["reason"] == "EXCLUSION_MISSING_OR_UNREAD" for item in parsed["unresolved"]))
        self.assertEqual(snapshot["source_provenance"]["status"], "SECTIONS_FOUND")

    def test_stale_source_is_not_used_for_changed_raw_conditions(self):
        save_official_source(self.program.pk, self.source())
        self.program.refresh_from_db()
        self.program.source_payload["raw"]["aply_trgt_ctnt"] = "바뀐 대상"
        self.program.save(update_fields=["source_payload"])
        snapshot = program_snapshot(self.program)
        self.assertEqual(snapshot["source_provenance"]["status"], "STALE")
        self.assertEqual(snapshot["qualification_sections"]["aply_excl_trgt_ctnt"], "")

    def test_source_changed_during_fetch_is_not_saved(self):
        source = self.source()
        self.program.title = "그 사이 바뀐 제목"
        self.program.save(update_fields=["title"])
        with self.assertRaises(ProgramSourceError):
            save_official_source(self.program.pk, source)
        self.program.refresh_from_db()
        self.assertNotIn("eligibility_source", self.program.source_payload)

    def test_identical_reimport_preserves_enrichment_and_raw_change_discards_it(self):
        source = self.source()
        save_official_source(self.program.pk, source)
        apply([self.raw], LATER)
        self.program.refresh_from_db()
        self.assertEqual(self.program.source_payload["eligibility_source"], source)
        newer = deepcopy(self.raw)
        newer["aply_trgt_ctnt"] = "바뀐 대상"
        apply([newer], "2026-12-18T12:00:00+09:00")
        self.program.refresh_from_db()
        self.assertNotIn("eligibility_source", self.program.source_payload)

    def test_audit_command_does_not_write_without_apply(self):
        with TemporaryDirectory() as folder:
            path = Path(folder)/"audit.json"
            with patch("datasets.management.commands.enrich_support_program_sources.fetch_official_source", return_value=self.source()):
                call_command("enrich_support_program_sources", output=str(path), stdout=StringIO())
            self.assertEqual(json.loads(path.read_text(encoding="utf-8"))["summary"]["saved"], 0)
        self.program.refresh_from_db()
        self.assertNotIn("eligibility_source", self.program.source_payload)

    def test_apply_command_writes_and_later_failure_preserves_successful_source(self):
        source = self.source()
        with TemporaryDirectory() as folder:
            with patch("datasets.management.commands.enrich_support_program_sources.fetch_official_source", return_value=source):
                call_command("enrich_support_program_sources", apply=True, output=str(Path(folder)/"first.json"), stdout=StringIO())
            with patch("datasets.management.commands.enrich_support_program_sources.fetch_official_source", side_effect=ProgramSourceError("SOURCE_CONNECTION_FAILED")):
                call_command("enrich_support_program_sources", apply=True, refresh=True, output=str(Path(folder)/"failed.json"), stdout=StringIO())
        self.program.refresh_from_db()
        self.assertEqual(self.program.source_payload["eligibility_source"], source)

    def test_existing_output_and_invalid_limit_are_rejected(self):
        with TemporaryDirectory() as folder:
            path = Path(folder)/"existing.json"
            path.write_text("{}", encoding="utf-8")
            with self.assertRaises(CommandError):
                call_command("enrich_support_program_sources", output=str(path), stdout=StringIO())
        with self.assertRaises(CommandError):
            call_command("enrich_support_program_sources", limit=0, stdout=StringIO())


class SavedSourceValidationTests(SimpleTestCase):
    def test_malformed_saved_metadata_is_ignored_instead_of_breaking_analysis(self):
        original = parse()
        for change in (
            {"sections": "invalid"}, {"attachments": "invalid"},
            {"document_sha256": None}, {"missing_sections": [] , "status": "PARTIAL"},
            {"attachments": [{"title": "가상.pdf", "format": "pdf", "url": "https://localhost/private"}]},
        ):
            with self.subTest(change=change):
                self.assertFalse(valid_source(program_dict(), {**original, **change}))


class OfficialArchiveRouteTests(SimpleTestCase):
    def response(self, body):
        response = Mock(status_code=200, headers={"content-type": "text/html"})
        response.iter_content.return_value = [body.encode("utf-8")]
        return response

    def test_explicit_official_archive_route_with_same_id_is_followed_once(self):
        session = Mock()
        first = self.response('<div id="result_url" data-url="/web/contents/bizpbanc-deadline.do?schM=view&amp;pbancSn=101"></div>')
        second = self.response(html())
        session.get.side_effect = [first, second]
        source = fetch_official_source(program_dict(), session=session, retrieved_at=datetime.now(timezone.utc).isoformat())
        self.assertIn("bizpbanc-deadline.do", source["source_url"])
        self.assertTrue(valid_source(program_dict(), source))
        self.assertEqual(session.get.call_count, 2)
        first.close.assert_called_once()
        second.close.assert_called_once()

    def test_archive_route_cannot_change_id_host_or_navigate_to_login(self):
        for target in (
            "/web/contents/bizpbanc-deadline.do?schM=view&amp;pbancSn=999",
            "https://evil.test/private", "/web/contents/webMEMB_JOIN.do",
        ):
            session = Mock()
            session.get.return_value = self.response('<div id="result_url" data-url="' + target + '"></div>')
            with self.assertRaises(ProgramSourceError):
                fetch_official_source(program_dict(), session=session, retrieved_at=datetime.now(timezone.utc).isoformat())
            self.assertEqual(session.get.call_count, 1)

    def test_archive_route_loop_is_bounded(self):
        session = Mock()
        session.get.return_value = self.response('<div id="result_url" data-url="' + URL.replace("&", "&amp;") + '"></div>')
        with self.assertRaises(ProgramSourceError):
            fetch_official_source(program_dict(), session=session, retrieved_at=datetime.now(timezone.utc).isoformat())
        self.assertEqual(session.get.call_count, 1)


class UnnamedAttachmentTests(SimpleTestCase):
    def test_missing_attachment_display_name_does_not_discard_valid_sections(self):
        source = parse(html().replace("가상 공고문.pdf</a>", "</a>"))
        self.assertEqual(source["attachments"][0]["title"], "파일명 미제공")
        self.assertTrue(valid_source(program_dict(), source))
