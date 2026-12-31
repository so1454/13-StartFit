"""공고의 출처·자격 원문을 보존하는 수집 단계 정제. 지원 자격 판정은 하지 않는다."""
from datetime import date, datetime
from html.parser import HTMLParser
import re
from urllib.parse import parse_qsl, urlsplit

from .kstartup_client import ANNOUNCEMENTS_URL, SOURCE_URL

# 연락 담당자·전화·이메일 등 개별 연락처 필드는 수집 산출물에 포함하지 않는다.
SOURCE_FIELDS = (
    "pbanc_sn", "biz_pbanc_nm", "intg_pbanc_yn", "intg_pbanc_biz_nm",
    "sprv_inst", "pbanc_ntrp_nm", "biz_prch_dprt_nm",
    "pbanc_ctnt", "support_ctnt", "supt_biz_clsfc",
    "aply_trgt", "aply_trgt_ctnt", "aply_excl_trgt_ctnt",
    "supt_regin", "biz_enyy", "biz_trgt_age", "prfn_matr", "eval_method",
    "pbanc_rcpt_bgng_dt", "pbanc_rcpt_end_dt", "rcrt_prgs_yn",
    "detl_pg_url", "biz_gdnc_url", "biz_aply_url",
)
CATEGORY_LABELS = {
    "FUNDING": ("사업화", "정책자금", "융자", "보증"),
    "RND": ("기술개발", "R&D"),
    "PROTOTYPE": ("시제품", "시제품제작"),
    "MENTORING": ("멘토링", "컨설팅", "교육"),
    "GLOBAL": ("글로벌", "해외진출"),
}
STAGE_LABELS = {"예비창업자": "PRE_STARTUP", "초기창업자": "EARLY", "성장단계": "GROWTH", "전체": "ALL"}
ALWAYS_OPEN_LABELS = {"상시", "상시모집", "연중", "연중상시"}
TAG_PATTERNS = {
    "AI": r"인공지능|(?<![a-z0-9])ai(?![a-z0-9])",
    "SW": r"소프트웨어|(?<![a-z0-9])sw(?![a-z0-9])",
    "ICT": r"(?<![a-z0-9])ict(?![a-z0-9])",
    "SaaS": r"(?<![a-z0-9])saas(?![a-z0-9])",
    "플랫폼": r"플랫폼", "시제품": r"시제품",
}


class RecordError(ValueError):
    pass


class _Text(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts = []
        self.hidden = 0

    def handle_starttag(self, tag, attrs):
        if tag in {"script", "style"}:
            self.hidden += 1
        elif tag in {"br", "p", "div", "li", "tr"} and not self.hidden:
            self.parts.append("\n")

    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag, attrs)
        self.handle_endtag(tag)

    def handle_endtag(self, tag):
        if tag in {"script", "style"}:
            self.hidden = max(0, self.hidden - 1)
        elif tag in {"p", "div", "li", "tr"} and not self.hidden:
            self.parts.append("\n")

    def handle_data(self, value):
        if not self.hidden:
            self.parts.append(value)


def clean_text(value):
    if value is None:
        return ""
    if not isinstance(value, (str, int, float)) or isinstance(value, bool):
        return ""
    parser = _Text()
    parser.feed(str(value))
    lines = [re.sub(r"[ \t\r\f\v\u00a0]+", " ", line).strip() for line in "".join(parser.parts).split("\n")]
    return "\n".join(line for line in lines if line)


def safe_url(value):
    if not isinstance(value, str) or not value.strip():
        return None
    value = value.strip().replace("&amp;", "&")
    if re.search(r"[\s\x00-\x1f\x7f]", value):
        return None
    try:
        parsed = urlsplit(value)
        if parsed.scheme not in {"http", "https"} or not parsed.hostname or parsed.username or parsed.password:
            return None
        parsed.port
        if any(key.lower() in {"servicekey", "api_key", "apikey", "access_token", "token"} for key, _ in parse_qsl(parsed.query)):
            return None
    except ValueError:
        return None
    return value


def parse_date(value):
    text = clean_text(value)
    if not text:
        return None, "missing"
    if re.sub(r"\s", "", text) in ALWAYS_OPEN_LABELS:
        return None, "always_open"
    for fmt in ("%Y%m%d", "%Y-%m-%d", "%Y.%m.%d"):
        try:
            parsed = datetime.strptime(text, fmt).date()
            # strptime의 짧은 숫자 날짜 추측을 허용하지 않는다.
            if parsed.strftime(fmt) == text:
                return parsed, None
        except ValueError:
            pass
    return None, "invalid"


def _source_fields(row):
    result = {}
    for key in SOURCE_FIELDS:
        value = row.get(key)
        if value is None or isinstance(value, (str, int, float, bool)):
            # URL 원천 값도 인증값이 들어 있는 링크를 보존하지 않는다.
            result[key] = safe_url(value) if key.endswith("_url") else value
    return result


def normalize_record(row, collected_at, as_of):
    if not isinstance(row, dict):
        raise RecordError("record_not_object")
    source_id = row.get("pbanc_sn")
    if isinstance(source_id, bool) or not isinstance(source_id, (str, int)):
        raise RecordError("missing_or_invalid_id")
    source_id = str(source_id).strip()
    if not re.fullmatch(r"[0-9]{1,100}", source_id):
        raise RecordError("missing_or_invalid_id")
    source_id = str(int(source_id))
    title = clean_text(row.get("biz_pbanc_nm"))
    if not title or len(title) > 300:
        raise RecordError("missing_or_overlong_title")
    if any(isinstance(value, str) and len(value) > 200000 for value in row.values()):
        raise RecordError("overlong_source_field")
    warnings = []
    organization = clean_text(row.get("pbanc_ntrp_nm")) or clean_text(row.get("biz_prch_dprt_nm"))
    if not organization:
        warnings.append("organization_missing")
    classification = clean_text(row.get("supt_biz_clsfc"))
    candidates = [key for key, labels in CATEGORY_LABELS.items() if any(label.lower() in classification.lower() for label in labels)]
    category = candidates[0] if len(candidates) == 1 else None
    if category is None:
        warnings.append("category_needs_review")
    stage_text = clean_text(row.get("biz_enyy"))
    stage = STAGE_LABELS.get(stage_text)
    if stage is None:
        warnings.append("target_stage_needs_review")
    eligibility_parts = [
        (label, clean_text(row.get(key)))
        for label, key in (
            ("신청 대상", "aply_trgt"), ("신청 대상 상세", "aply_trgt_ctnt"),
            ("제외 대상", "aply_excl_trgt_ctnt"), ("지원 지역", "supt_regin"),
            ("사업 업력", "biz_enyy"), ("대상 연령", "biz_trgt_age"), ("우대 사항", "prfn_matr"),
        )
    ]
    eligibility = "\n".join(f"{label}: {value}" for label, value in eligibility_parts if value)
    if not eligibility:
        warnings.append("eligibility_missing")
    start, start_note = parse_date(row.get("pbanc_rcpt_bgng_dt"))
    end, end_note = parse_date(row.get("pbanc_rcpt_end_dt"))
    always_open = end_note == "always_open"
    if start_note:
        warnings.append("start_date_" + start_note)
    if end_note and not always_open:
        warnings.append("end_date_" + end_note)
    inverted = start is not None and end is not None and start > end
    if inverted:
        warnings.append("date_range_invalid")
    recruiting = clean_text(row.get("rcrt_prgs_yn")).upper()
    if recruiting not in {"Y", "N"}:
        recruiting = None
        warnings.append("recruiting_flag_unknown")
    status = "UNKNOWN"
    if not inverted:
        if end is not None and end < as_of:
            status = "CLOSED"
        elif recruiting == "N":
            status = "CLOSED"
        elif start is not None and start > as_of:
            status = "SCHEDULED"
        elif recruiting == "Y" and start_note != "invalid" and ((start is not None and end is not None) or always_open):
            status = "OPEN"
    if recruiting == "Y" and status in {"CLOSED", "SCHEDULED"}:
        warnings.append("recruiting_flag_date_conflict")
    url = safe_url(row.get("detl_pg_url"))
    if url is None:
        warnings.append("detail_url_missing_or_invalid")
    description = clean_text(row.get("pbanc_ctnt"))
    support = clean_text(row.get("support_ctnt"))
    tag_text = " ".join((title, description, support, classification))
    return {
        "source_name": "KSTARTUP", "external_id": source_id, "title": title,
        "organization_name": organization or None, "program_category": category,
        "target_stage": stage, "eligibility_summary": eligibility,
        "description": description, "support_summary": support,
        "apply_start_date": start.isoformat() if start else None,
        "apply_end_date": end.isoformat() if end else None,
        "is_always_open": always_open, "recruiting_flag": recruiting,
        "application_status": status, "detail_url": url,
        "guidance_url": safe_url(row.get("biz_gdnc_url")),
        "application_url": safe_url(row.get("biz_aply_url")),
        "hashtags": [tag for tag, pattern in TAG_PATTERNS.items() if re.search(pattern, tag_text, flags=re.I)],
        "collected_at": collected_at, "source_url": SOURCE_URL,
        "needs_review": warnings, "source_payload": _source_fields(row),
    }


def normalize_records(rows, collected_at, as_of, collection):
    if not isinstance(rows, list):
        raise ValueError("공고 원본은 JSON 배열이어야 합니다.")
    programs, rejected, duplicates = {}, [], []
    for index, row in enumerate(rows):
        try:
            record = normalize_record(row, collected_at, as_of)
        except RecordError as exc:
            rejected.append({"row_index": index, "reason": str(exc)})
            continue
        source_id = record["external_id"]
        if source_id in programs:
            duplicates.append(source_id)
            if programs[source_id]["source_payload"] != record["source_payload"]:
                warnings = programs[source_id]["needs_review"]
                if "duplicate_content_conflict" not in warnings:
                    warnings.append("duplicate_content_conflict")
            continue
        programs[source_id] = record
    items = list(programs.values())
    return {
        "bundle_version": "1", "source_name": "KSTARTUP",
        "source_url": SOURCE_URL, "endpoint": ANNOUNCEMENTS_URL,
        "collected_at": collected_at, "as_of": as_of.isoformat(),
        "collection": collection,
        "counts": {
            "received": len(rows), "normalized": len(items),
            "rejected": len(rejected), "duplicates": len(duplicates),
            "needs_review": sum(bool(item["needs_review"]) for item in items),
        },
        "programs": items, "rejected": rejected, "duplicate_ids": duplicates,
    }
