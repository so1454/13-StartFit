"""Private program eligibility/ranking rules. No ORM, network or shared schema changes."""
from copy import deepcopy
from datetime import date, datetime
from hashlib import sha256
import json
import math
import re
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo

from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

from .contracts import IDENTITY, RiskInputError, json_safe, require

KST = ZoneInfo("Asia/Seoul")
STAGES = ("PRE_STARTUP", "EARLY", "GROWTH")
CATEGORIES = {"FUNDING", "RND", "PROTOTYPE", "MENTORING", "GLOBAL"}
FACT_FIELD = re.compile(r"^(startup_stage|business_region|founded_on|team_size|industry|requirement_[a-z0-9_]+)$")
PROGRAM_FIELDS = (
    "id", "source_name", "external_id", "title", "category", "target_stage",
    "start_date", "end_date", "always_open", "recruiting", "period_valid",
    "eligibility_text", "description", "hashtags", "source_url", "collected_at",
)
DATE_FIELDS = {"founded_on"}
QUALIFICATION_FIELDS = ("aply_trgt", "aply_trgt_ctnt", "aply_excl_trgt_ctnt", "supt_regin",
                        "biz_enyy", "biz_trgt_age", "prfn_matr")
REGION_NAMES = {
    "서울": ("서울", "서울특별시", "서울시"), "부산": ("부산", "부산광역시"),
    "대구": ("대구", "대구광역시"), "인천": ("인천", "인천광역시"),
    "광주": ("광주", "광주광역시"), "대전": ("대전", "대전광역시"),
    "울산": ("울산", "울산광역시"), "세종": ("세종", "세종특별자치시"),
    "경기": ("경기", "경기도"), "강원": ("강원", "강원도", "강원특별자치도"),
    "충북": ("충북", "충청북도"), "충남": ("충남", "충청남도"),
    "전북": ("전북", "전라북도", "전북특별자치도"), "전남": ("전남", "전라남도"),
    "경북": ("경북", "경상북도"), "경남": ("경남", "경상남도"),
    "제주": ("제주", "제주도", "제주특별자치도"),
}


def canonical_region(value):
    if type(value) is not str:
        return None
    return next((key for key, names in REGION_NAMES.items() if value.strip() in names), None)



def aware_time(value=None):
    stamp = value or datetime.now(KST)
    require(isinstance(stamp, datetime) and stamp.utcoffset() is not None, "RECOMMENDATION_TIME")
    return stamp.astimezone(KST)


def parse_day(value):
    if value is None:
        return None
    try:
        require(type(value) is str and re.fullmatch(r"\d{4}-\d{2}-\d{2}", value), "PROGRAM_DATE")
        return date.fromisoformat(value)
    except ValueError as exc:
        if isinstance(exc, RiskInputError):
            raise
        raise RiskInputError("PROGRAM_DATE") from None


def parse_stamp(value):
    try:
        require(type(value) is str, "PROGRAM_TIMESTAMP")
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
        require(parsed.utcoffset() is not None, "PROGRAM_TIMESTAMP")
        return parsed
    except ValueError as exc:
        if isinstance(exc, RiskInputError):
            raise
        raise RiskInputError("PROGRAM_TIMESTAMP") from None


def validate_program(program):
    require(isinstance(program, dict) and all(key in program for key in PROGRAM_FIELDS), "PROGRAM_SNAPSHOT")
    json_safe(program)
    require(type(program["id"]) is int and program["id"] > 0, "PROGRAM_ID")
    require(type(program["source_name"]) is str and program["source_name"] in {"KSTARTUP", "BIZINFO"}, "PROGRAM_SOURCE")
    for name in ("external_id", "title"):
        require(type(program[name]) is str and bool(program[name].strip()), "PROGRAM_TEXT")
    for name in ("eligibility_text", "description"):
        require(type(program[name]) is str, "PROGRAM_TEXT")
    require(program["category"] is None or (type(program["category"]) is str and program["category"] in CATEGORIES), "PROGRAM_CATEGORY")
    require(program["target_stage"] is None or (type(program["target_stage"]) is str and program["target_stage"] in {*STAGES, "ALL"}), "PROGRAM_STAGE")
    require(type(program["always_open"]) is bool and type(program["period_valid"]) is bool, "PROGRAM_PERIOD")
    require(program["recruiting"] is None or (type(program["recruiting"]) is str and program["recruiting"] in {"Y", "N"}), "PROGRAM_PERIOD")
    require(isinstance(program["hashtags"], list) and all(type(tag) is str for tag in program["hashtags"]), "PROGRAM_TAGS")
    if program["source_url"] is not None:
        require(type(program["source_url"]) is str, "PROGRAM_URL")
        try:
            url = urlsplit(program["source_url"])
            require(url.scheme in {"http", "https"} and bool(url.hostname) and not url.username and not url.password, "PROGRAM_URL")
        except ValueError as exc:
            if isinstance(exc, RiskInputError):
                raise
            raise RiskInputError("PROGRAM_URL") from None
    sections = program.get("qualification_sections", {})
    require(isinstance(sections, dict) and set(sections) <= set(QUALIFICATION_FIELDS)
            and all(type(value) is str for value in sections.values()), "QUALIFICATION_SECTIONS")
    parse_day(program["start_date"])
    parse_day(program["end_date"])
    parse_stamp(program["collected_at"])
    if program.get("deadline_at") is not None:
        parse_stamp(program["deadline_at"])


def program_fingerprint(program):
    """Content binding excludes embedding/observation-only updates."""
    content = {key: program[key] for key in PROGRAM_FIELDS if key != "collected_at"}
    content["deadline_at"] = program.get("deadline_at")
    content["qualification_sections"] = program.get("qualification_sections", {})
    if program.get("eligibility_source_evidence") is not None:
        content["eligibility_source_evidence"] = program["eligibility_source_evidence"]
    return sha256(json.dumps(content, sort_keys=True, ensure_ascii=False, allow_nan=False).encode("utf-8")).hexdigest()


def availability(program, now):
    now = aware_time(now)
    today = now.date()
    start, end = parse_day(program["start_date"]), parse_day(program["end_date"])
    if start and end and start > end:
        return "UNKNOWN"
    deadline = parse_stamp(program["deadline_at"]) if program.get("deadline_at") else None
    if program["recruiting"] == "N" or (end and end < today) or (deadline and now > deadline):
        return "CLOSED"
    if not program["period_valid"]:
        return "UNKNOWN"
    if start and start > today:
        return "SCHEDULED"
    if program["recruiting"] == "Y" and ((start and end) or program["always_open"]):
        return "OPEN"
    return "UNKNOWN"


def validate_applicant(snapshot, identity):
    require(isinstance(snapshot, dict) and isinstance(snapshot.get("facts"), dict), "APPLICANT_SNAPSHOT")
    json_safe(snapshot)
    for key in IDENTITY:
        require(type(snapshot.get(key)) is int and snapshot[key] == identity[key], "VERSION_MISMATCH")
    # Copy only required, non-account qualification facts.
    facts = {}
    for key, item in snapshot["facts"].items():
        if type(key) is not str or not FACT_FIELD.fullmatch(key):
            continue
        require(isinstance(item, dict) and set(item) == {"answer_status", "value"}, "APPLICANT_RESPONSE")
        require(type(item["answer_status"]) is str and item["answer_status"] in
                {"ANSWERED", "NONE", "UNKNOWN", "UNANSWERED"}, "APPLICANT_RESPONSE")
        if item["answer_status"] in {"UNKNOWN", "UNANSWERED"}:
            require(item["value"] is None, "APPLICANT_RESPONSE")
        if key == "team_size" and item["value"] is not None:
            require(type(item["value"]) is int and item["value"] >= 1, "APPLICANT_FACT_TYPE")
        facts[key] = deepcopy(item)
    return facts


def _review_conditions(program, review):
    if review is None:
        return None, "공고의 필수·제외 조건 검토가 아직 준비되지 않았어요."
    require(isinstance(review, dict) and set(review) == {"content_fingerprint", "status", "scope_quote", "conditions"}, "CONDITION_REVIEW")
    require(type(review["status"]) is str and review["status"] in {"COMPLETE", "PARTIAL"} and isinstance(review["conditions"], list), "CONDITION_REVIEW")
    require(type(review["scope_quote"]) is str, "CONDITION_REVIEW")
    if review["content_fingerprint"] != program_fingerprint(program):
        return None, "공고 내용이 바뀌어 자격 조건을 다시 확인해야 해요."
    if not review["scope_quote"].strip() or review["scope_quote"] not in program["eligibility_text"]:
        return None, "현재 원문에서 자격 검토 범위를 확인할 수 없어요."
    from .compound_conditions import validate_tree, tree_conflict
    require(len(review["conditions"]) <= 64, "CONDITION_COMPLEXITY")
    budget = [0]
    for condition in review["conditions"]:
        if not validate_tree(condition, program["eligibility_text"], budget=budget):
            return None, "현재 원문에 연결되지 않은 조건은 확정 판정에 쓰지 않아요."
    if review["conditions"] and tree_conflict({
        "join": "ALL", "conditions": review["conditions"],
        "label": "필수 조건", "evidence_quote": review["scope_quote"],
    }):
        return None, "공고의 필수 조건이 서로 충돌해 원문 확인이 필요해요."
    return review["conditions"], None


def _condition_result(condition, facts, today):
    item = facts.get(condition["field"], {"answer_status": "UNANSWERED", "value": None})
    if item["answer_status"] in {"UNKNOWN", "UNANSWERED"} or item["value"] is None:
        return None, item["answer_status"]
    actual, expected, op = item["value"], condition["value"], condition["op"]
    if condition["field"] in DATE_FIELDS:
        actual = parse_day(actual)
        if actual is None or actual > today:
            return None, item["answer_status"]
        expected = parse_day(expected)
    elif op in {"IN", "NOT_IN"}:
        require(type(actual) is str, "APPLICANT_FACT_TYPE")
    else:
        require(type(actual) is type(expected), "APPLICANT_FACT_TYPE")
    if condition["field"] in {"business_region", "requirement_residence_region", "requirement_head_office_region"} and op in {"EQ", "IN", "NOT_IN"}:
        values = expected if isinstance(expected, list) else [expected]
        canonical = [canonical_region(value) for value in values]
        if all(canonical):
            normal_actual = canonical_region(actual)
            if normal_actual is None:
                return None, item["answer_status"]
            actual = normal_actual
            expected = canonical if isinstance(expected, list) else canonical[0]
    if op == "EQ":
        return actual == expected, item["answer_status"]
    if op == "IN":
        return actual in expected, item["answer_status"]
    if op == "NOT_IN":
        return actual not in expected, item["answer_status"]
    comparisons = {"GTE": lambda: actual >= expected, "LTE": lambda: actual <= expected,
                   "GT": lambda: actual > expected, "LT": lambda: actual < expected}
    return comparisons[op](), item["answer_status"]


def check_program(program, facts, *, review=None, now=None):
    stamp = aware_time(now)
    validate_program(program)
    status = availability(program, stamp)
    result = {
        "support_program_id": program["id"], "source_name": program["source_name"],
        "external_id": program["external_id"], "title": program["title"],
        "application_status": status, "checked_at": stamp.isoformat(),
        "deadline_precision": "TIMESTAMP" if program.get("deadline_at") else "DATE_ONLY",
        "deadline_note": ("공식 마감 시각 기준" if program.get("deadline_at")
                          else "날짜 기준 · 상세 마감 시각은 공식 원문 확인"),
        "source_url": program["source_url"], "collected_at": program["collected_at"],
        "content_fingerprint": program_fingerprint(program),
        "eligibility_status": "NEEDS_REVIEW", "reason": "", "missing_evidence": [], "questions": [],
        "condition_results": [], "condition_groups": [],
    }
    if status == "CLOSED":
        result.update(eligibility_status="REFERENCE_ONLY", reason="지난 모집 참고 · 다음 일정 미확인")
        return result
    if status == "SCHEDULED":
        result.update(eligibility_status="NOT_OPEN", reason="공식 접수 시작일 전이에요. 현재 신청 후보에 넣지 않아요.")
        return result
    if status == "UNKNOWN":
        result.update(reason="접수 기간·모집 표시를 확인해야 해요.", missing_evidence=["program.application_period"])
    if program["source_url"] is None:
        result.update(reason="공식 원문 링크를 확인해야 해요.", missing_evidence=["program.source_url"])
        return result
    conditions, issue = _review_conditions(program, review)
    if issue:
        result.update(reason=issue, missing_evidence=["program.eligibility_conditions"])
        return result
    from .compound_conditions import evaluate_tree
    failed, missing, questions = [], [], []
    for index, condition in enumerate(conditions):
        matched, needed, rows, groups = evaluate_tree(condition, facts, stamp.date(), _condition_result, (index,))
        result["condition_results"].extend(rows)
        result["condition_groups"].extend(groups)
        if matched is False:
            failed.append(condition["label"])
        for leaf, answer_status in needed:
            missing.append(leaf["field"])
            if answer_status == "UNANSWERED":
                questions.append(
                    f"이 공고는 ‘{leaf['evidence_quote']}’ 조건을 확인해야 해요. "
                    f"{leaf['label']}에 대해 알려주세요. 모르면 아직 모르겠어요로 답할 수 있어요."
                )
    if failed:
        result.update(eligibility_status="INELIGIBLE", reason="확인된 신청 조건이 맞지 않아요: " + ", ".join(failed))
    elif missing or review["status"] != "COMPLETE" or status == "UNKNOWN":
        if review["status"] != "COMPLETE":
            missing.append("program.remaining_conditions")
        result.update(reason="신청 조건을 더 확인해야 해요.", missing_evidence=sorted(set(missing + result["missing_evidence"])), questions=list(dict.fromkeys(questions)))
    else:
        result.update(eligibility_status="MATCHED", reason="검토한 공고 조건과 같은 버전의 사용자 응답이 일치해요.")
    return result


def stage_fit(stage, target):
    if target == "ALL":
        return .8
    if stage not in STAGES or target not in STAGES:
        return None
    gap = abs(STAGES.index(stage) - STAGES.index(target))
    return 1.0 if gap == 0 else .5 if gap == 1 else .1


def deadline_score(program, now):
    now = aware_time(now)
    if availability(program, now) != "OPEN":
        return None
    if program["always_open"]:
        return .70
    remaining = (parse_day(program["end_date"]) - now.date()).days
    return 1.0 if 7 <= remaining <= 30 else .85 if remaining < 7 else .60


def valid_vector(vector):
    try:
        return (
        isinstance(vector, (list, tuple)) and len(vector) == 512
        and all(type(x) in {int, float} and math.isfinite(x) for x in vector)
            and any(x != 0 for x in vector)
        )
    except (OverflowError, TypeError, ValueError):
        return False


def vector_similarity(idea, program):
    if not isinstance(idea, dict) or not isinstance(program, dict):
        return None
    if any(item.get("model") != "text-embedding-3-small" or item.get("dimensions") != 512
           or item.get("current") is not True or not valid_vector(item.get("values")) for item in (idea, program)):
        return None
    a, b = idea["values"], program["values"]
    # Scaling avoids overflow for otherwise finite inputs.
    max_a, max_b = max(abs(v) for v in a), max(abs(v) for v in b)
    a = [x / max_a for x in a]
    b = [x / max_b for x in b]
    cosine = sum(x*y for x, y in zip(a, b)) / math.sqrt(sum(x*x for x in a)*sum(y*y for y in b))
    return max(0., min(1., cosine))


def text_similarities(idea_text, programs):
    texts = [" ".join([p["title"], p["description"], *p["hashtags"]]).strip() for p in programs]
    if not idea_text.strip():
        return [None] * len(programs)
    try:
        matrix = TfidfVectorizer(ngram_range=(1, 2), sublinear_tf=True, token_pattern=r"(?u)\b\w+\b").fit_transform([idea_text, *texts])
        if not matrix[0].nnz:
            return [None] * len(programs)
        values = cosine_similarity(matrix[:1], matrix[1:]).ravel()
        return [float(max(0., min(1., score))) if matrix[i+1].nnz else None for i, score in enumerate(values)]
    except ValueError:
        return [None] * len(programs)


def score_program(program, *, stage, text_similarity, now):
    stage_score, due = stage_fit(stage, program["target_stage"]), deadline_score(program, now)
    if text_similarity is None or stage_score is None or due is None:
        return None
    require(type(text_similarity) in {int, float} and math.isfinite(text_similarity) and 0 <= text_similarity <= 1, "TEXT_SIMILARITY")
    return {
        "text_similarity": text_similarity, "stage_fit": stage_score, "deadline_score": due,
        "relevance_score": .45*text_similarity + .35*stage_score + .20*due,
    }
