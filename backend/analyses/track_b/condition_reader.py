"""Literal, source-bound eligibility extraction. Metadata tags are not hard requirements."""
from datetime import date
import re
import json

from .contracts import require
from .programs import canonical_region, program_fingerprint, validate_program

from .compound_conditions import leaves, parse_block, parse_expression, tree_conflict

PARSER_VERSION = "conditions-literal-0.3"
SECTION_FIELDS = ("aply_trgt", "aply_trgt_ctnt", "aply_excl_trgt_ctnt", "supt_regin",
                  "biz_enyy", "biz_trgt_age", "prfn_matr")
STAGES = {"예비창업자": "PRE_STARTUP", "초기창업자": "EARLY", "성장단계": "GROWTH",
          "성장단계 창업기업": "GROWTH"}
ALL_STAGES = {"PRE_STARTUP", "EARLY", "GROWTH"}
ALL_AGES = {"만 20세 미만", "만 20세 이상 ~ 만 39세 이하", "만 40세 이상"}
UNLIMITED = {"제한 없음", "제한없음", "무관", "전 연령", "전체"}
EMPTY_EXCLUSIONS = {"없음", "해당없음", "해당 없음", "제외 대상 없음", "신청 제외 대상 없음"}
DATE = r"(\d{4})[-.년]\s*(\d{1,2})[-.월]\s*(\d{1,2})일?"
PREFERENCE = re.compile(r"^(우대\s*사항|우대\s*조건|우선\s*선발\s*대상)\s*[:：]")
EXTERNAL = re.compile(r"(첨부|별첨|공고문|모집요강).*(참조|참고|확인)|세부.*(요건|조건).*참조")
EXCEPTION = re.compile(r"(^|\n)\s*(단[,， ]|다만|예외|또는|혹은)|(?:또는|혹은)\s*($|\n)")


def _condition(field, op, value, label, quote):
    return {"field": field, "op": op, "value": value, "label": label, "evidence_quote": quote}


def _split(text):
    # Do not split at periods: they may belong to official absolute dates.
    return [re.sub(r"^\s*(?:[-*•ㅇ○□※◦∙￭❍✔]+\s*|(?:\d{1,2}[).）]|\(\d{1,2}\))\s+)", "", line).strip()
            for line in re.split(r"[\r\n;；]+", text) if line.strip()]


def _clause(quote, *, role):
    text = quote.strip().rstrip(".。")
    if text in {"지원 대상", "신청 대상", "제외 대상", "신청 제외 대상"}:
        return [], "HEADER", None
    if PREFERENCE.match(text):
        if re.search(r"필수|반드시|제외|한함", text):
            return [], "UNRESOLVED", "PREFERENCE_MANDATORY_AMBIGUITY"
        return [], "PREFERENCE", None
    if EXTERNAL.search(text):
        return [], "UNRESOLVED", "EXTERNAL_CONDITIONS_REFERENCED"
    core = re.sub(r"^(?:지원\s*대상|신청\s*대상|제외\s*대상|신청\s*제외\s*대상)\s*[:：]\s*", "", text)
    if (role == "EXCLUSION" or re.match(r"^(?:신청\s*)?제외\s*대상\s*[:：]", text)) and core in EMPTY_EXCLUSIONS:
        return [], "EXCLUSION", None
    if core in {"신청 대상 제한 없음", "지원 대상 제한 없음", "누구나 신청 가능"} or (
        role == "TARGET" and re.match(r"^(?:지원|신청)\s*대상\s*[:：]", text) and core in UNLIMITED
    ):
        return [], "TARGET", None
    if text in {"창업 단계: 제한 없음", "창업 단계 제한 없음", "모든 창업 단계 대상"}:
        return [], "ALL_STAGES", None

    operating = re.fullmatch(r"(?:휴[·ㆍ/]폐업|휴업\s*(?:또는|및)\s*폐업)(?:\s*중인)?\s*(?:기업(?:은)?)?\s*제외", core)
    if operating:
        return [_condition("requirement_operating", "EQ", True, "휴·폐업 상태가 아닌지 여부", quote)], "EXCLUSION", None
    if re.fullmatch(r"국세\s*(?:및|또는|[·ㆍ])\s*지방세\s*체납\s*기업(?:은)?\s*제외", core):
        return [_condition("requirement_tax_clearance", "EQ", True, "국세·지방세 체납 없음", quote)], "EXCLUSION", None
    if core == "동일 사업 중복 수혜 기업 제외":
        return [_condition("requirement_no_duplicate_support", "EQ", True, "동일 사업 중복 수혜 없음", quote)], "EXCLUSION", None
    if role == "EXCLUSION":
        return [], "UNRESOLVED", "UNSUPPORTED_EXCLUSION"

    # Only whole-clause stage statements; never infer stages from a number of years.
    stage_text = re.sub(r"(?:\s*대상|\s*에 한함|\s*만 신청 가능|입니다)$", "", core).strip()
    if re.fullmatch(r"예비[·ㆍ]초기\s*창업자", stage_text):
        values = ["PRE_STARTUP", "EARLY"]
    else:
        tokens = [part.strip() for part in re.split(r",|및|또는|/", stage_text)]
        values = [STAGES[token] for token in tokens] if tokens and all(token in STAGES for token in tokens) else []
    if values:
        values = sorted(set(values))
        return [_condition("startup_stage", "EQ" if len(values) == 1 else "IN",
                           values[0] if len(values) == 1 else values, "창업 단계", quote)], "TARGET", None

    region_match = re.fullmatch(r"(?:사업장 소재지|사업장 지역)\s*[:：]\s*(.+)", core)
    if not region_match:
        region_match = re.fullmatch(r"(.+?)\s*소재(?:의|한)?\s*(?:기업|창업기업)", core)
    if region_match:
        values = [canonical_region(v.strip()) for v in re.split(r",|또는|및|/", region_match[1])]
        if values and all(values):
            values = sorted(set(values))
            return [_condition("business_region", "EQ" if len(values) == 1 else "IN",
                               values[0] if len(values) == 1 else values, "사업장 소재지", quote)], "TARGET", None
        return [], "UNRESOLVED", "REGION_BASIS_OR_NAME_UNCLEAR"

    dated = re.fullmatch(r"(?:설립일\s*[:：]\s*|설립일이\s*)" + DATE + r"\s*(이후|이전)(?:인 기업)?", core)
    if dated:
        try:
            value = date(int(dated[1]), int(dated[2]), int(dated[3])).isoformat()
        except ValueError:
            return [], "UNRESOLVED", "INVALID_ABSOLUTE_DATE"
        return [_condition("founded_on", "GTE" if dated[4] == "이후" else "LTE", value, "설립일", quote)], "TARGET", None

    team = re.fullmatch(r"(?:팀 규모|팀원 수|팀 인원)\s*[:：]\s*(\d+)명\s*이상(?:\s*[~∼]?\s*(\d+)명\s*이하)?", core)
    if team:
        lower, upper = int(team[1]), int(team[2]) if team[2] else None
        if lower < 1 or (upper is not None and upper < lower):
            return [], "UNRESOLVED", "CONTRADICTORY_HEADCOUNT"
        conditions = [_condition("team_size", "GTE", lower, "팀 인원", quote)]
        if upper is not None:
            conditions.append(_condition("team_size", "LTE", upper, "팀 인원", quote))
        return conditions, "TARGET", None
    team = re.fullmatch(r"(?:팀 규모|팀원 수|팀 인원)\s*[:：]\s*(\d+)명\s*이하", core)
    if team and int(team[1]) > 0:
        return [_condition("team_size", "LTE", int(team[1]), "팀 인원", quote)], "TARGET", None
    age = re.fullmatch(r"대표자 연령\s*[:：]\s*만\s*(\d+)세\s*이상\s*[~∼]?\s*만?\s*(\d+)세\s*이하", core)
    if age and int(age[1]) <= int(age[2]):
        return [_condition("requirement_representative_age", "GTE", int(age[1]), "대표자의 만 나이", quote),
                _condition("requirement_representative_age", "LTE", int(age[2]), "대표자의 만 나이", quote)], "TARGET", None
    if re.search(r"\d+\s*년\s*(미만|이내|이하|이상|초과)|공고일\s*기준", core):
        return [], "UNRESOLVED", "RELATIVE_AGE_REFERENCE_REQUIRED"
    if re.search(r"거주|본사|이전|관내|소재", core):
        return [], "UNRESOLVED", "REGION_BASIS_OR_NAME_UNCLEAR"
    if re.search(r"초과|미만", core):
        return [], "UNRESOLVED", "STRICT_BOUNDARY_UNSUPPORTED"
    return [], "UNRESOLVED", "UNSUPPORTED_TARGET_CLAUSE"


def _candidate_mentions(sources):
    """Literal mentions are review aids, never automatically enforced predicates."""
    mentions = []
    for source_field, body, role in sources:
        for line in body.splitlines():
            rules = [
                ("BUSINESS_AGE", r"(?:창업|업력|설립 후)\s*(\d+)\s*년\s*(이내|미만|이하|이상|초과)"),
                ("AGE_RANGE", r"만\s*(\d+)\s*[~∼-]\s*(\d+)\s*세"),
                ("APPLICANT_KIND", r"공공기관|대학[·ㆍ]연구기관|민간기관|대[·ㆍ]중견기업|중소기업"),
                ("STARTUP_STAGE_MENTION", r"예비\s*창업자|초기\s*창업자"),
                ("LOCATION_BASIS", r"거주|본사|사업장 소재지|소재지 이전|관내"),
            ]
            for kind, pattern in rules:
                for match in re.finditer(pattern, line):
                    values = {}
                    if kind == "BUSINESS_AGE":
                        values = {"years": int(match[1]), "boundary": match[2], "reference_date": None}
                    elif kind == "AGE_RANGE":
                        subject = ("ALL_TEAM_MEMBERS" if re.search(r"팀.*전원|팀원.*모두", line) else
                                   "REPRESENTATIVE" if "대표자" in line else "UNCONFIRMED")
                        values = {"minimum": int(match[1]), "maximum": int(match[2]), "subject": subject}
                    mentions.append({
                        "source_field": source_field, "source_role": role, "kind": kind,
                        "evidence_quote": match[0], "context_quote": line,
                        "values": values, "is_binding_condition": False,
                    })
    return mentions


def read_program_conditions(program):
    validate_program(program)
    sections = program.get("qualification_sections")
    if sections is not None:
        require(isinstance(sections, dict) and set(sections) <= set(SECTION_FIELDS)
                and all(type(value) is str for value in sections.values()), "QUALIFICATION_SECTIONS")
    unresolved, preferences, extracted, tentative = [], [], [], []
    target_seen = exclusion_seen = False
    sources = [("eligibility_text", program["eligibility_text"], "TARGET")] if sections is None else [
        ("aply_trgt_ctnt", sections.get("aply_trgt_ctnt", ""), "TARGET"),
        ("aply_excl_trgt_ctnt", sections.get("aply_excl_trgt_ctnt", ""), "EXCLUSION"),
    ]
    stage_unlimited = False
    for field, text, role in sources:
        local, local_unresolved, local_preference = [], [], []
        local_target = local_exclusion = local_unlimited = False
        block = parse_block(text, role, _clause)
        for quote in ([text] if block is not None else _split(text)):
            # All emitted evidence must exist verbatim in the snapshot being checked.
            if quote not in program["eligibility_text"]:
                local_unresolved.append({"source_field": field, "reason": "SOURCE_TEXT_NOT_BOUND", "evidence_quote": quote})
                continue
            if block is not None:
                conditions, kind, issue = [block], role, None
            else:
                conditions, kind, issue = _clause(quote, role=role)
                if issue:
                    expression = parse_expression(quote, role, _clause)
                    if expression is not None:
                        conditions, kind, issue = [expression], role, None
            if issue:
                local_unresolved.append({"source_field": field, "reason": issue, "evidence_quote": quote})
            elif kind == "PREFERENCE":
                local_preference.append({"source_field": field, "evidence_quote": quote})
            elif kind in {"TARGET", "ALL_STAGES"}:
                local_target = True
                local_unlimited = local_unlimited or kind == "ALL_STAGES"
            elif kind == "EXCLUSION":
                local_exclusion = True
            local.extend({**condition, "_source_field": field} for condition in conditions)
        if block is None and EXCEPTION.search(text):
            local_unresolved.append({"source_field": field, "reason": "CROSS_CLAUSE_EXCEPTION_OR_ALTERNATIVE", "evidence_quote": text})
        if local_unresolved:
            # Explicit independent exclusion bullets permit known necessary checks.
            # Cross-line alternatives, exceptions, and all-of qualifiers still invalidate fragments.
            source_lines = [line.strip() for line in text.splitlines() if line.strip()]
            bulleted = len(source_lines) >= 2 and all(
                re.match(r"^(?:[-*•ㅇ○□※◦∙￭❍✔]|\d{1,2}[).）]|\(\d{1,2}\))", line) for line in source_lines)
            independent = (role == "EXCLUSION" and bulleted
                           and not EXCEPTION.search("\n".join(_split(text)))
                           and not re.search(r"다만|예외|단[,， ]|모두|전부|동시에|위 조건|상기 조건", text))
            if independent:
                extracted.extend(local)
            tentative.extend(local)
            unresolved.extend(local_unresolved)
        else:
            extracted.extend(local)
            stage_unlimited = stage_unlimited or local_unlimited
        preferences.extend(local_preference)
        target_seen = target_seen or (local_target and not local_unresolved)
        exclusion_seen = exclusion_seen or (local_exclusion and not local_unresolved)
    if not target_seen:
        unresolved.append({"source_field": "aply_trgt_ctnt", "reason": "TARGET_REVIEW_INCOMPLETE", "evidence_quote": ""})
    if not exclusion_seen:
        unresolved.append({"source_field": "aply_excl_trgt_ctnt", "reason": "EXCLUSION_MISSING_OR_UNREAD", "evidence_quote": ""})

    hints = {}
    if sections is not None:
        hints = {key: {"raw": value, "is_binding_condition": False}
                 for key, value in sections.items() if key not in {"aply_trgt_ctnt", "aply_excl_trgt_ctnt", "prfn_matr"} and value}
        if sections.get("prfn_matr"):
            preferences.append({"source_field": "prfn_matr", "evidence_quote": sections["prfn_matr"]})
            if re.search(r"필수|반드시|제외|한함", sections["prfn_matr"]):
                unresolved.append({"source_field": "prfn_matr", "reason": "PREFERENCE_MANDATORY_AMBIGUITY", "evidence_quote": sections["prfn_matr"]})
        region = sections.get("supt_regin", "").strip()
        if region and region not in {"전국", "전체", "제한 없음", "제한없음"} and not any(c.get("field") in {"business_region", "requirement_residence_region", "requirement_head_office_region"}
                    for root_condition in extracted for c in leaves(root_condition)):
            unresolved.append({"source_field": "supt_regin", "reason": "METADATA_REGION_BASIS_UNCONFIRMED", "evidence_quote": region})
        age = sections.get("biz_trgt_age", "").strip()
        if age and age not in UNLIMITED and {p.strip() for p in age.split(",")} != ALL_AGES and not any(
            c.get("field") == "requirement_representative_age" for c in extracted
        ):
            unresolved.append({"source_field": "biz_trgt_age", "reason": "METADATA_AGE_SCOPE_UNCONFIRMED", "evidence_quote": age})
        business_age = sections.get("biz_enyy", "")
        if re.search(r"\d+\s*년", business_age) and not any(c.get("field") in {"startup_stage", "founded_on"}
                    for root_condition in extracted for c in leaves(root_condition)) and not stage_unlimited:
            unresolved.append({"source_field": "biz_enyy", "reason": "RELATIVE_AGE_REFERENCE_REQUIRED", "evidence_quote": business_age})

    # Contradictory conjunctive constraints are source issues, not universal rejection.
    stage_sets = [{c["value"]} if c["op"] == "EQ" else set(c["value"])
                  for c in extracted if c.get("field") == "startup_stage"]
    stage_values = set.intersection(*stage_sets) if stage_sets else (ALL_STAGES if stage_unlimited else set())
    if stage_sets and not stage_values:
        unresolved.append({"source_field": "aply_trgt_ctnt", "reason": "CONTRADICTORY_STAGES", "evidence_quote": ""})
        tentative.extend(c for c in extracted if c.get("field") == "startup_stage")
        extracted = [c for c in extracted if c.get("field") != "startup_stage"]
    region_sets = [{c["value"]} if c["op"] == "EQ" else set(c["value"])
                   for c in extracted if c.get("field") == "business_region"]
    if region_sets and not set.intersection(*region_sets):
        unresolved.append({"source_field": "aply_trgt_ctnt", "reason": "CONTRADICTORY_REGIONS", "evidence_quote": ""})
        tentative.extend(c for c in extracted if c.get("field") == "business_region")
        extracted = [c for c in extracted if c.get("field") != "business_region"]
    for field in ("team_size", "founded_on", "requirement_representative_age"):
        lower = [c["value"] for c in extracted if c.get("field") == field and c["op"] == "GTE"]
        upper = [c["value"] for c in extracted if c.get("field") == field and c["op"] == "LTE"]
        if lower and upper and max(lower) > min(upper):
            unresolved.append({"source_field": "aply_trgt_ctnt", "reason": "CONTRADICTORY_BOUNDS", "evidence_quote": ""})
            tentative.extend(c for c in extracted if c.get("field") == field)
            extracted = [c for c in extracted if c.get("field") != field]
    conditions = [{key: value for key, value in item.items() if not key.startswith("_")} for item in extracted]
    unique = {json.dumps(c, sort_keys=True, ensure_ascii=False): c for c in conditions}
    conditions = list(unique.values())
    safe_conditions = []
    for condition in conditions:
        if tree_conflict(condition):
            unresolved.append({"source_field": "aply_trgt_ctnt", "reason": "CONTRADICTORY_GROUP", "evidence_quote": condition["evidence_quote"]})
            tentative.append(condition)
        else:
            safe_conditions.append(condition)
    conditions = safe_conditions
    def node_count(node):
        return 1 + sum(node_count(child) for child in node.get("conditions", []))
    if sum(node_count(node) for node in conditions) > 64:
        unresolved.append({"source_field": "aply_trgt_ctnt", "reason": "CONDITION_COMPLEXITY_LIMIT", "evidence_quote": ""})
        tentative.extend(conditions)
        conditions = []
    return {
        "parser_version": PARSER_VERSION, "support_program_id": program["id"],
        "review": {"content_fingerprint": program_fingerprint(program),
                   "status": "PARTIAL" if unresolved else "COMPLETE",
                   "scope_quote": program["eligibility_text"], "conditions": conditions},
        "unresolved": unresolved, "preferences": preferences, "metadata_hints": hints,
        "candidate_mentions": _candidate_mentions(sources),
        "tentative_conditions": tentative,
        "source_provenance": program.get("source_provenance", {"status": "NOT_ENRICHED"}),
        "stage_mapping": {"values": sorted(stage_values), "is_persisted": False},
        "limitations": ["제공된 신청 대상·제외 원문 범위의 문자 규칙 판독이며 기관의 최종 자격 심사를 대신하지 않아요.",
                        "목록 태그·상대 업력·연령·우대 사항을 필수 자격이나 법정 기준으로 추정하지 않아요."],
    }
