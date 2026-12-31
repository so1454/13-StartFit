"""Bounded K-Startup HTML enrichment. Public qualification fields only."""
from copy import deepcopy
from datetime import datetime
from hashlib import sha256
from html.parser import HTMLParser
import json
import re
from urllib.parse import parse_qs, urljoin, urlsplit

import requests

from .kstartup_normalizer import clean_text

SOURCE_VERSION = "kstartup-html-1"
ORIGIN = "https://www.k-startup.go.kr"
MAX_PAGE_BYTES = 3 * 1024 * 1024
VOID = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "param", "source", "track", "wbr"}
LABELS = {"신청대상": "aply_trgt_ctnt", "지원대상": "aply_trgt_ctnt",
          "제외대상": "aply_excl_trgt_ctnt", "신청제외대상": "aply_excl_trgt_ctnt"}
PATHS = {"/web/contents/bizpbanc-ongoing.do", "/web/contents/bizpbanc-deadline.do"}


class ProgramSourceError(ValueError):
    pass


def _digest(value):
    return sha256(json.dumps(value, ensure_ascii=False, sort_keys=True, allow_nan=False).encode()).hexdigest()


def _value(program, field):
    return program[field] if isinstance(program, dict) else getattr(program, field)


def source_binding(program):
    payload = _value(program, "source_payload")
    return _digest({
        "source_name": _value(program, "source_name"), "external_id": _value(program, "external_id"),
        "title": _value(program, "title"), "detail_url": _value(program, "detail_url"),
        "raw": payload.get("raw", {}) if isinstance(payload, dict) else {},
    })


def official_url(program):
    if _value(program, "source_name") != "KSTARTUP":
        raise ProgramSourceError("UNSUPPORTED_SOURCE")
    number = _value(program, "external_id")
    url = _value(program, "detail_url")
    try:
        parts = urlsplit(url or "")
        query = parse_qs(parts.query)
        valid = (type(number) is str and bool(re.fullmatch(r"[1-9][0-9]*", number))
                 and parts.scheme == "https" and parts.hostname in {"www.k-startup.go.kr", "k-startup.go.kr"}
                 and parts.port in {None, 443} and not parts.username and not parts.password
                 and parts.path in PATHS and query.get("pbancSn") == [number])
    except (ValueError, TypeError):
        valid = False
    if not valid:
        raise ProgramSourceError("OFFICIAL_URL_ID_MISMATCH")
    return ORIGIN + parts.path + "?schM=view&pbancSn=" + number


class _Node:
    def __init__(self, tag, attrs=(), parent=None):
        self.tag, self.attrs, self.parent, self.children = tag, dict(attrs), parent, []

    def walk(self):
        yield self
        for item in self.children:
            if isinstance(item, _Node):
                yield from item.walk()

    def text(self):
        if self.tag in {"script", "style", "noscript"}:
            return ""
        result = []
        for item in self.children:
            result.append(item.text() if isinstance(item, _Node) else item)
        joined = "".join(result)
        return "\n" + joined + "\n" if self.tag in {"p", "div", "li", "br", "h3"} else joined

    def has_class(self, value):
        return value in self.attrs.get("class", "").split()


class _DOM(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.root = _Node("document")
        self.stack = [self.root]
        self.node_count = 0

    def handle_starttag(self, tag, attrs):
        self.node_count += 1
        if len(self.stack) > 100 or self.node_count > 30000:
            raise ProgramSourceError("PAGE_STRUCTURE_TOO_COMPLEX")
        node = _Node(tag, attrs, self.stack[-1])
        self.stack[-1].children.append(node)
        if tag not in VOID:
            self.stack.append(node)

    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag, attrs)
        if tag not in VOID:
            self.handle_endtag(tag)

    def handle_endtag(self, tag):
        for index in range(len(self.stack) - 1, 0, -1):
            if self.stack[index].tag == tag:
                del self.stack[index:]
                break

    def handle_data(self, text):
        self.stack[-1].children.append(text)


def _plain(node):
    return clean_text(node.text())


def parse_official_page(html, program, retrieved_at, *, document_sha256=None, document_url=None):
    url = official_url(program) if document_url is None else _document_url(program, document_url)
    if type(html) is not str or len(html.encode("utf-8")) > MAX_PAGE_BYTES:
        raise ProgramSourceError("PAGE_TOO_LARGE")
    try:
        stamp = datetime.fromisoformat(retrieved_at.replace("Z", "+00:00"))
        if stamp.utcoffset() is None:
            raise ValueError()
    except (ValueError, TypeError, AttributeError):
        raise ProgramSourceError("SOURCE_TIMESTAMP") from None
    parser = _DOM()
    parser.feed(html)
    nodes = list(parser.root.walk())
    titles = [node for node in nodes if node.attrs.get("id") == "scrTitle"]
    expected = re.sub(r"\s+", "", clean_text(_value(program, "title")))
    if len(titles) != 1 or re.sub(r"\s+", "", _plain(titles[0])) != expected:
        raise ProgramSourceError("PAGE_TITLE_IDENTITY_UNCONFIRMED")
    sections, duplicates = {}, set()
    for node in nodes:
        if node.tag != "p" or not node.has_class("tit"):
            continue
        key = LABELS.get(re.sub(r"\s+", "", _plain(node)).rstrip(":："))
        if key is None:
            continue
        parent = node.parent
        while parent and not (parent.tag == "li" and parent.has_class("dot_list")):
            parent = parent.parent
        if parent is None:
            continue
        values = [_plain(child) for child in parent.walk() if child.tag == "p" and (child.has_class("txt") or child.has_class("list"))]
        body = "\n".join(value for value in values if value)
        if key in sections and sections[key] != body:
            duplicates.add(key)
        sections[key] = body
    if not sections.get("aply_trgt_ctnt") or duplicates:
        raise ProgramSourceError("PAGE_SECTIONS_UNCONFIRMED")
    attachments = []
    for node in nodes:
        if node.tag != "li":
            continue
        descendants = list(node.walk())
        names = [n for n in descendants if n.tag == "a" and n.has_class("file_bg")]
        links = [n for n in descendants if n.tag == "a" and n.attrs.get("name") == "downloadBtn"]
        if len(names) == len(links) == 1:
            title = _plain(names[0]) or clean_text(names[0].attrs.get("title", "")).removeprefix("[첨부파일]").strip() or "파일명 미제공"
            href = links[0].attrs.get("href", "")
            if href.startswith("/afile/fileDownload/") and re.fullmatch(r"/afile/fileDownload/[A-Za-z0-9_-]+", href):
                ext = title.rsplit(".", 1)[-1].lower() if "." in title else "unknown"
                if ext not in {"pdf", "hwp", "hwpx", "doc", "docx", "xls", "xlsx", "ppt", "pptx", "zip", "jpg", "png"}:
                    ext = "unknown"
                attachments.append({"title": title[:300], "url": urljoin(ORIGIN, href), "format": ext})
    attachments = list({item["url"]: item for item in attachments}.values())[:30]
    missing = [key for key in LABELS.values() if not sections.get(key)]
    return {
        "version": SOURCE_VERSION, "external_id": _value(program, "external_id"),
        "source_url": url, "retrieved_at": stamp.isoformat(),
        "base_content_fingerprint": source_binding(program),
        "document_sha256": document_sha256 or sha256(html.encode("utf-8")).hexdigest(),
        "sections": sections, "missing_sections": sorted(set(missing)),
        "attachments": attachments, "status": "PARTIAL" if missing else "SECTIONS_FOUND",
        "limitations": ["공식 상세 페이지에 표시된 대상/제외 원문이며 첨부의 추가 조건·기관 최종 심사는 별도 확인이 필요해요."],
    }


def valid_source(program, source):
    if not isinstance(source, dict) or source.get("version") != SOURCE_VERSION:
        return False
    if not isinstance(source.get("sections"), dict):
        return False
    try:
        missing = sorted(key for key in {"aply_trgt_ctnt", "aply_excl_trgt_ctnt"} if not source.get("sections", {}).get(key))
        attachments = source.get("attachments")
        if not isinstance(attachments, list) or len(attachments) > 30:
            return False
        for attachment in attachments:
            if (not isinstance(attachment, dict) or set(attachment) != {"title", "url", "format"}
                    or type(attachment["title"]) is not str or not 0 < len(attachment["title"]) <= 300
                    or type(attachment["format"]) is not str or len(attachment["format"]) > 20
                    or type(attachment["url"]) is not str
                    or not re.fullmatch(r"https://www\.k-startup\.go\.kr/afile/fileDownload/[A-Za-z0-9_-]+", attachment["url"])):
                return False
        if (type(source.get("document_sha256")) is not str or not re.fullmatch(r"[a-f0-9]{64}", source["document_sha256"])
                or source.get("missing_sections") != missing
                or source.get("status") != ("PARTIAL" if missing else "SECTIONS_FOUND")):
            return False
        return (source.get("external_id") == _value(program, "external_id")
                and source.get("source_url") == _document_url(program, source.get("source_url"))
                and source.get("base_content_fingerprint") == source_binding(program)
                and isinstance(source.get("sections"), dict)
                and set(source["sections"]) <= set(LABELS.values())
                and all(type(v) is str and len(v) <= 200000 for v in source["sections"].values())
                and bool(source["sections"].get("aply_trgt_ctnt"))
                and type(source.get("retrieved_at")) is str
                and datetime.fromisoformat(source["retrieved_at"]).utcoffset() is not None)
    except (ProgramSourceError, TypeError, ValueError, KeyError):
        return False


def _document_url(program, url):
    candidate = {
        "source_name": _value(program, "source_name"), "external_id": _value(program, "external_id"),
        "detail_url": url,
    }
    return official_url(candidate)


def _fetch_html(client, url):
    response = None
    try:
        response = client.get(url, timeout=(5, 20), allow_redirects=False, stream=True)
        if response.status_code != 200:
            raise ProgramSourceError("SOURCE_HTTP_" + str(response.status_code))
        if "text/html" not in response.headers.get("content-type", "").lower():
            raise ProgramSourceError("SOURCE_NOT_HTML")
        chunks, size = [], 0
        for chunk in response.iter_content(65536):
            size += len(chunk)
            if size > MAX_PAGE_BYTES:
                raise ProgramSourceError("PAGE_TOO_LARGE")
            chunks.append(chunk)
        content = b"".join(chunks)
        try:
            return content, content.decode("utf-8-sig")
        except UnicodeDecodeError:
            raise ProgramSourceError("SOURCE_ENCODING") from None
    finally:
        if response is not None:
            response.close()


def fetch_official_source(program, *, session=None, retrieved_at):
    url = official_url(program)
    client = session or requests.Session()
    owns = session is None
    try:
        for attempt in range(2):
            content, html = _fetch_html(client, url)
            try:
                return parse_official_page(html, program, retrieved_at,
                                           document_sha256=sha256(content).hexdigest(), document_url=url)
            except ProgramSourceError as exc:
                if str(exc) != "PAGE_TITLE_IDENTITY_UNCONFIRMED" or attempt:
                    raise
                parser = _DOM()
                parser.feed(html)
                routes = [node.attrs.get("data-url") for node in parser.root.walk()
                          if node.attrs.get("id") == "result_url" and node.attrs.get("data-url")]
                if len(routes) != 1:
                    raise
                next_url = _document_url(program, urljoin(ORIGIN, routes[0]))
                if next_url == url:
                    raise ProgramSourceError("OFFICIAL_ROUTE_LOOP") from None
                url = next_url
        raise ProgramSourceError("OFFICIAL_ROUTE_UNCONFIRMED")
    except requests.RequestException:
        raise ProgramSourceError("SOURCE_CONNECTION_FAILED") from None
    finally:
        if owns:
            client.close()


def save_official_source(program_id, source):
    from django.db import transaction
    from datasets.models import SupportProgram
    with transaction.atomic():
        program = SupportProgram.objects.select_for_update().get(pk=program_id)
        if source.get("base_content_fingerprint") != source_binding(program):
            raise ProgramSourceError("SOURCE_CHANGED_DURING_FETCH")
        if not valid_source(program, source):
            raise ProgramSourceError("SOURCE_INVALID_METADATA")
        payload = deepcopy(program.source_payload)
        previous = payload.get("eligibility_source")
        if valid_source(program, previous) and datetime.fromisoformat(previous["retrieved_at"]) > datetime.fromisoformat(source["retrieved_at"]):
            raise ProgramSourceError("SOURCE_OLDER_THAN_SAVED")
        payload["eligibility_source"] = deepcopy(source)
        program.source_payload = payload
        program.save(update_fields=["source_payload"])
