"""Private development adapter; does not change the shared Track A/API contract."""
from copy import deepcopy
from functools import lru_cache
import json
from pathlib import Path

from jsonschema import Draft202012Validator, FormatChecker

ROOT = Path(__file__).resolve().parents[3]
IDENTITY = ("idea_id", "idea_version_id", "version_no")
IDEA_FIELDS = (
    "title", "problem_statement", "solution_summary", "target_customer",
    "core_technology", "revenue_model", "preparation_stage", "has_mvp", "has_funding_need",
)
COMMON_EVIDENCE = {
    "data_source": str, "method": str, "success_criterion": str, "result": str, "scope": str,
    "blocking_next_step": bool,
}
FIELDS = {
    "funding": {
        "step": str, "period": str, "purpose": str, "currency": ("KRW",),
        "expected_cost": int, "available_budget": int, "blocking_next_step": bool,
    },
    "technical_validation": {
        **COMMON_EVIDENCE, "tested": bool, "core_function": str, "test_path_ready": bool,
        "remaining_gap": ("CORE_UNTESTED", "REQUIRED_CONDITIONS", "LIMITED_CHECKS", "NONE"),
    },
    "market_validation": {
        **COMMON_EVIDENCE, "validated": bool, "first_customer": str, "problem": str,
        "access_path": str, "price_is_core": bool, "price_validated": bool,
        "remaining_gap": ("REQUIRED_VALIDATION", "LIMITED_CHECKS", "NONE"),
    },
}
STATUS = {"ANSWERED", "NONE", "UNKNOWN", "UNANSWERED"}
EMPTY = {"answer_status": "UNANSWERED", "value": None}


class RiskInputError(ValueError):
    def __init__(self, code):
        self.code = code
        super().__init__(f"리스크 입력을 확인해주세요. [{code}]")


def require(condition, code):
    if not condition:
        raise RiskInputError(code)


def json_safe(value):
    try:
        json.dumps(value, ensure_ascii=False, allow_nan=False)
    except (TypeError, ValueError, OverflowError, RecursionError):
        raise RiskInputError("INVALID_JSON") from None


@lru_cache(maxsize=1)
def handoff_validator():
    path = ROOT / "docs/source/track-a-handoff.schema.json"
    schema = json.loads(path.read_text(encoding="utf-8"))
    return Draft202012Validator(schema, format_checker=FormatChecker())


def _references(value, sources):
    if isinstance(value, dict):
        if "source_ref" in value:
            require(value["source_ref"] in sources, "SOURCE_REFERENCE")
        if "source_refs" in value:
            require(all(ref in sources for ref in value["source_refs"]), "SOURCE_REFERENCE")
        for child in value.values():
            _references(child, sources)
    elif isinstance(value, list):
        for child in value:
            _references(child, sources)


def validate_handoff(handoff):
    require(isinstance(handoff, dict), "TRACK_A_SCHEMA")
    json_safe(handoff)
    require(type(handoff.get("schema_version")) is str and handoff["schema_version"] in {"1.0", "1.1"}, "TRACK_A_VERSION")
    require(next(handoff_validator().iter_errors(handoff), None) is None, "TRACK_A_SCHEMA")
    sources = handoff["sources"]
    _references(handoff, sources)
    seen = {}
    for company in handoff["similar_companies"]:
        require(company["source_ref"] == f"company:{company['company_id']}", "COMPANY_SOURCE_ID")
        signature = (company["similarity_score"], company["operating_status"], company["case_category"])
        prior = seen.setdefault(company["company_id"], signature)
        require(prior == signature, "COMPANY_CONFLICT")
        require(not (
            company["operating_status"] == "ACTIVE" and company["case_category"] == "DISCONTINUED"
        ), "COMPANY_CONFLICT")
    for patent in handoff["patent_search"]["items"]:
        require(patent["source_ref"] == f"patent:{patent['patent_id']}", "PATENT_SOURCE_ID")
    counts = handoff["company_search_summary"]
    if counts is not None:
        require(counts["scored_count"] >= counts["eligible_count"] >= len(seen), "COMPANY_COUNTS")
    patents = handoff["patent_search"]
    total = patents["total_unique_matches"]
    require(total is None or total >= len({p["application_no"] for p in patents["items"]}), "PATENT_COUNTS")


def response(raw, kind):
    require(isinstance(raw, dict) and set(raw) <= {"answer_status", "value"}, "RESPONSE_FORMAT")
    state = raw.get("answer_status")
    require(isinstance(state, str) and state in STATUS and "value" in raw, "RESPONSE_FORMAT")
    value = raw["value"]
    if state in {"UNKNOWN", "UNANSWERED"}:
        require(value is None, "RESPONSE_VALUE")
    elif state == "NONE":
        # NONE is absence, not an arbitrary negative fact.
        require(value is None or (kind is bool and type(value) is bool and value is False)
                or (kind is int and type(value) is int and value == 0), "RESPONSE_VALUE")
    elif isinstance(kind, tuple):
        require(type(value) is str and value in kind, "RESPONSE_VALUE")
    elif kind is int:
        require(type(value) is int and value >= 0, "RESPONSE_VALUE")
    elif kind is bool:
        require(type(value) is bool, "RESPONSE_VALUE")
    else:
        require(type(value) is str and bool(value.strip()), "RESPONSE_VALUE")
        value = value.strip()
    return {"answer_status": state, "value": value}


def validate_input(handoff, version_input):
    validate_handoff(handoff)
    require(isinstance(version_input, dict), "VERSION_INPUT")
    json_safe(version_input)
    require(set(version_input) <= {*IDENTITY, "idea", "supplemental_inputs"}, "VERSION_INPUT")
    for key in IDENTITY:
        require(type(version_input.get(key)) is int and version_input[key] == handoff[key], "VERSION_MISMATCH")
    idea = version_input.get("idea")
    require(isinstance(idea, dict) and all(key in idea for key in IDEA_FIELDS), "IDEA_INPUT")
    for key in IDEA_FIELDS:
        require(type(idea[key]) is type(handoff["idea"][key]) and idea[key] == handoff["idea"][key],
                "IDEA_SNAPSHOT_MISMATCH")
    extra = version_input.get("supplemental_inputs", {})
    require(isinstance(extra, dict), "SUPPLEMENTAL_INPUT")
    allowed = {*FIELDS, "confirmed_fields", "has_mvp", "has_funding_need", "program_opt_in"}
    require(set(extra) <= allowed, "SUPPLEMENTAL_INPUT")
    confirmed = extra.get("confirmed_fields", [])
    require(isinstance(confirmed, list) and all(type(key) is str and key in IDEA_FIELDS for key in confirmed),
            "CONFIRMED_FIELDS")
    answers = {}
    for key in ("has_mvp", "has_funding_need", "program_opt_in"):
        raw = extra.get(key)
        if key not in extra:
            direct = key in {"has_mvp", "has_funding_need"} and type(idea[key]) is bool
            verified = direct and (key in confirmed or handoff["schema_version"] == "1.1")
            raw = {"answer_status": "ANSWERED", "value": idea[key]} if verified else EMPTY
        answers[key] = response(raw, bool)
        if key != "program_opt_in" and answers[key]["answer_status"] in {"ANSWERED", "NONE"}:
            value = answers[key]["value"] if answers[key]["answer_status"] == "ANSWERED" else False
            require(value == idea[key], "RESPONSE_SNAPSHOT_MISMATCH")
    mvp = answers["has_mvp"]
    if mvp["answer_status"] in {"ANSWERED", "NONE"}:
        has_mvp = mvp["value"] if mvp["answer_status"] == "ANSWERED" else False
        require(not ((idea["preparation_stage"] == "IDEA" and has_mvp is True)
                     or (idea["preparation_stage"] == "MVP" and has_mvp is False)),
                "PREPARATION_MVP_CONFLICT")
    for group, fields in FIELDS.items():
        values = extra.get(group, {})
        require(isinstance(values, dict) and set(values) <= set(fields), "SUPPLEMENTAL_FIELD")
        for name, kind in fields.items():
            answers[f"{group}.{name}"] = response(values.get(name, EMPTY), kind)
    return deepcopy(idea), answers


def validate_reviews(handoff, reviews):
    if reviews is None:
        return {}
    require(isinstance(reviews, dict) and set(reviews) == {"items"} and isinstance(reviews["items"], list),
            "PATENT_REVIEW")
    json_safe(reviews)
    by_application = {}
    known = {}
    for patent in handoff["patent_search"]["items"]:
        known.setdefault(patent["application_no"], []).append(patent)
    for item in reviews["items"]:
        require(isinstance(item, dict) and set(item) <= {
            "application_no", "status", "core_function", "evidence_quote", "comparison_basis", "source_refs",
        }, "PATENT_REVIEW")
        number = item.get("application_no")
        require(type(number) is str and number in known, "PATENT_REVIEW_SCOPE")
        require(type(item.get("status")) is str and item["status"] in
                {"CONFIRMED_RELATED", "NOT_RELATED", "UNREVIEWED"}, "PATENT_REVIEW")
        for key in ("core_function", "evidence_quote", "comparison_basis"):
            require(type(item.get(key, "")) is str, "PATENT_REVIEW")
        refs = item.get("source_refs", [])
        require(isinstance(refs, list) and all(type(ref) is str and ref in handoff["sources"] for ref in refs),
                "SOURCE_REFERENCE")
        linked = [p for p in known[number] if p["source_ref"] in refs]
        quote = item.get("evidence_quote", "").strip()
        grounded = bool(
            item.get("core_function", "").strip() and item.get("comparison_basis", "").strip()
            and quote and any(
                quote in (p["title"] + "\n" + (p["abstract"] or "")) for p in linked
            )
        )
        status = item["status"] if grounded else "UNREVIEWED"
        prior = by_application.get(number)
        require(prior is None or prior["status"] == status, "PATENT_REVIEW_CONFLICT")
        by_application[number] = {
            "application_no": number, "status": status,
            "core_function": item.get("core_function", "").strip(),
            "evidence_quote": quote, "comparison_basis": item.get("comparison_basis", "").strip(),
            "source_refs": sorted(set(refs)),
        }
    return by_application
