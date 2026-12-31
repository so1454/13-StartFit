"""Explicit condition groups and three-valued evaluation; no inferred legal defaults."""
from datetime import date
import re

from .contracts import require
from .programs import FACT_FIELD, DATE_FIELDS, canonical_region, parse_day

MAX_DEPTH = 4
MAX_NODES = 64
GROUP_KEYS = {"join", "conditions", "label", "evidence_quote"}
LEAF_KEYS = {"field", "op", "value", "label", "evidence_quote"}


def leaves(condition):
    if "join" in condition:
        return [leaf for child in condition["conditions"] for leaf in leaves(child)]
    return [condition]


def validate_tree(condition, text, *, depth=0, budget=None):
    budget = [0] if budget is None else budget
    budget[0] += 1
    require(depth <= MAX_DEPTH and budget[0] <= MAX_NODES and isinstance(condition, dict), "CONDITION_COMPLEXITY")
    group = "join" in condition
    require(set(condition) == (GROUP_KEYS if group else LEAF_KEYS), "CONDITION")
    require(type(condition["label"]) is str and bool(condition["label"].strip())
            and type(condition["evidence_quote"]) is str, "CONDITION")
    quote = condition["evidence_quote"]
    if not quote.strip() or quote not in text:
        return False
    if group:
        require(type(condition["join"]) is str and condition["join"] in {"ALL", "ANY"} and isinstance(condition["conditions"], list)
                and 2 <= len(condition["conditions"]) <= 16, "CONDITION_GROUP")
        return all(validate_tree(child, quote, depth=depth+1, budget=budget) for child in condition["conditions"])
    field, op, value = condition["field"], condition["op"], condition["value"]
    require(type(field) is str and FACT_FIELD.fullmatch(field), "CONDITION_FIELD")
    require(type(op) is str and op in {"EQ", "IN", "NOT_IN", "GTE", "LTE", "GT", "LT"}, "CONDITION_OPERATOR")
    if field in DATE_FIELDS:
        require(op in {"EQ", "GTE", "LTE", "GT", "LT"} and type(value) is str, "CONDITION_OPERATOR")
        parse_day(value)
    elif op in {"IN", "NOT_IN"}:
        require(isinstance(value, list) and 0 < len(value) <= 100 and
                all(type(v) is str and bool(v) for v in value), "CONDITION_VALUE")
    elif op in {"GTE", "LTE", "GT", "LT"}:
        require(type(value) is int and value >= 0, "CONDITION_VALUE")
    else:
        require(type(value) in {str, bool, int} and (type(value) is not str or bool(value)), "CONDITION_VALUE")
    return True


def tree_conflict(condition):
    """Detect impossible mandatory constraints without treating OR alternatives as AND."""
    if "join" in condition:
        if any(tree_conflict(child) for child in condition["conditions"]):
            return True
        if condition["join"] == "ANY":
            return False
        mandatory = []
        def gather(node):
            if "join" not in node:
                mandatory.append(node)
            elif node["join"] == "ALL":
                for child in node["conditions"]:
                    gather(child)
        gather(condition)
    else:
        mandatory = [condition]
    by_field = {}
    for leaf in mandatory:
        by_field.setdefault(leaf["field"], []).append(leaf)
    for field, nodes in by_field.items():
        domains = []
        for node in nodes:
            if node["op"] in {"EQ", "IN"}:
                values = node["value"] if node["op"] == "IN" else [node["value"]]
                if field in {"business_region", "requirement_residence_region", "requirement_head_office_region"}:
                    values = [canonical_region(value) or value for value in values]
                domains.append({(type(value).__name__, value) for value in values})
        if domains and not set.intersection(*domains):
            return True
        lower = [(node["value"], node["op"] == "GTE") for node in nodes if node["op"] in {"GTE", "GT"}]
        upper = [(node["value"], node["op"] == "LTE") for node in nodes if node["op"] in {"LTE", "LT"}]
        try:
            if lower and upper:
                low = max(lower, key=lambda item: (item[0], not item[1]))
                high = min(upper, key=lambda item: (item[0], item[1]))
                if low[0] > high[0] or (low[0] == high[0] and not (low[1] and high[1])):
                    return True
        except TypeError:
            return True
    return False


def evaluate_tree(condition, facts, today, evaluate_leaf, path=()):
    if "join" not in condition:
        matched, status = evaluate_leaf(condition, facts, today)
        row = {"field": condition["field"], "matched": matched, "evidence_quote": condition["evidence_quote"],
               "label": condition["label"], "op": condition["op"], "expected": condition["value"]}
        if path:
            row["group_path"] = list(path)
        return matched, [(condition, status)] if matched is None else [], [row], []
    evaluated = [evaluate_tree(child, facts, today, evaluate_leaf, path+(i,)) for i, child in enumerate(condition["conditions"])]
    values = [item[0] for item in evaluated]
    if condition["join"] == "ANY":
        matched = True if True in values else None if None in values else False
    else:
        matched = False if False in values else None if None in values else True
    needed = [entry for value, missing, _, _ in evaluated if value is None for entry in missing] if matched is None else []
    rows = [row for _, _, rows, _ in evaluated for row in rows]
    groups = [group for _, _, _, groups in evaluated for group in groups]
    groups.append({"join": condition["join"], "matched": matched, "group_path": list(path),
                   "evidence_quote": condition["evidence_quote"]})
    return matched, needed, rows, groups


def _condition(field, op, value, label, quote):
    return dict(field=field, op=op, value=value, label=label, evidence_quote=quote)


def _group(join, children, quote, role):
    def size(node):
        return 1 + sum(size(child) for child in node.get("conditions", []))
    if len(children) > 16 or 1 + sum(size(child) for child in children) > MAX_NODES:
        return None
    return children[0] if len(children) == 1 else {
        "join": join, "conditions": children,
        "label": "제외 요건 확인" if role == "EXCLUSION" else "복합 신청 조건",
        "evidence_quote": quote,
    }


def _atom(text, role, literal):
    conditions, _, issue = literal(text, role=role)
    if not issue and conditions:
        return _group("ALL", conditions, text, role)
    if re.search(r"다만|예외|유예|우대|우선|등의|별첨|참조", text):
        return None
    if role == "EXCLUSION":
        core = re.sub(r"(?:은?\s*제외|신청 불가)$", "", text.strip()).strip()
        if re.fullmatch(r"(?:국세|지방세)(?:\s*(?:및|또는|[·ㆍ/])\s*(?:국세|지방세))?(?:를)?\s*체납(?:\s*중인|한)?\s*(?:자|기업|자\(기업\))", core):
            return _condition("requirement_tax_clearance", "EQ", True, "공고에 적힌 세금 체납 없음", text)
        if re.fullmatch(r"(?:금융기관\s*)?(?:신용불량자|채무불이행자)(?:\(기업\))?", core):
            return _condition("requirement_credit_clearance", "EQ", True, "공고의 신용 제한 해당 없음", text)
        if re.fullmatch(r"(?:휴업[·ㆍ/]폐업|휴[·ㆍ/]폐업|휴업|폐업)(?:\s*상태인|\s*중인)?\s*(?:기업|자)", core):
            return _condition("requirement_operating", "EQ", True, "휴·폐업 상태 아님", text)
        if core == "개인사업자":
            return _condition("requirement_not_sole_proprietor", "EQ", True, "개인사업자에 해당하지 않는지", text)
        if re.fullmatch(r"(?:국세|지방세)(?:\s*(?:및|또는|[·ㆍ/])\s*(?:국세|지방세))?(?:를|로)?\s*체납(?:으로 규제)?(?:\s*중인|\s*한)?\s*(?:자|개인|기업|사업자)(?:\s*[,·]\s*(?:기업|개인))?(?:\(기업\))?", core):
            return _condition("requirement_tax_clearance", "EQ", True, "공고에 적힌 세금 체납 없음", text)
        if re.fullmatch(r"금융기관(?:\s*등)?(?:으로부터)?\s*(?:신용불량|채무불이행)(?:으로)?\s*(?:규제\s*중인)?\s*(?:자|개인|기업|사업자)(?:\s*[,·]\s*(?:기업|개인))?", core):
            return _condition("requirement_credit_clearance", "EQ", True, "공고의 신용 제한 해당 없음", text)
        if re.fullmatch(r"(?:휴\s*[,·ㆍ/]\s*폐업|휴업|폐업)(?:\s*상태인|\s*중인|\s*중)?\s*(?:자|개인|기업|사업자)", core):
            return _condition("requirement_operating", "EQ", True, "휴·폐업 상태 아님", text)
        return None
    regional = re.fullmatch(r"(대표자 거주지|거주 지역|본사 소재지|사업장 소재지)\s*[:：]\s*(.+)", text)
    if regional:
        region = canonical_region(regional[2])
        if region:
            field = {"대표자 거주지": "requirement_residence_region", "거주 지역": "requirement_residence_region",
                     "본사 소재지": "requirement_head_office_region", "사업장 소재지": "business_region"}[regional[1]]
            return _condition(field, "EQ", region, regional[1], text)
    numeric = re.fullmatch(r"(팀 규모|팀 인원|대표자 연령)\s*[:：]\s*(?:만\s*)?(\d+)(명|세)\s*(미만|초과)", text)
    if numeric and numeric[3] == ("세" if numeric[1] == "대표자 연령" else "명"):
        field = "team_size" if numeric[1] != "대표자 연령" else "requirement_representative_age"
        return _condition(field, "LT" if numeric[4] == "미만" else "GT", int(numeric[2]), numeric[1], text)
    age = re.fullmatch(r"(\d{4}-\d{2}-\d{2})\s*기준\s*(?:창업|업력)\s*(\d+)년\s*(이내|이하|미만|이상|초과)(?:인?\s*(?:창업)?기업)?", text)
    if age:
        try:
            reference = date.fromisoformat(age[1])
            years = int(age[2])
            if years < 1 or years > 100 or (reference.month, reference.day) == (2, 29):
                return None
            cutoff = reference.replace(year=reference.year-years)
        except ValueError:
            return None
        op = {"이내": "GTE", "이하": "GTE", "미만": "GT", "이상": "LTE", "초과": "LT"}[age[3]]
        return _condition("founded_on", op, cutoff.isoformat(), "명시 기준일의 창업 기간", text)
    return None


def _split_top(text, token):
    depth, starts, found = 0, 0, []
    for match in re.finditer(r"[()]|\s+(?:또는|혹은|및|그리고)\s+", text):
        word = match[0].strip()
        if word == "(":
            depth += 1
        elif word == ")":
            depth -= 1
            if depth < 0:
                return None
        elif depth == 0 and word in token:
            found.append(text[starts:match.start()].strip())
            starts = match.end()
    if depth:
        return None
    return found + [text[starts:].strip()] if found else [text]


def parse_expression(text, role, literal, depth=0):
    text = text.strip()
    if not text or depth > MAX_DEPTH or len(text) > 20000:
        return None
    atom = _atom(text, role, literal)
    if atom is not None:
        return atom
    if text.startswith("(") and text.endswith(")"):
        inner = _split_top(text[1:-1], set())
        if inner is not None:
            return parse_expression(text[1:-1], role, literal, depth+1)
    options = [({"또는", "혹은"}, "ANY"), ({"및", "그리고"}, "ALL")]
    # Mixed unparenthesized operators are ambiguous; require the source to state grouping.
    top_or, top_and = _split_top(text, options[0][0]), _split_top(text, options[1][0])
    if top_or is None or top_and is None or (len(top_or) > 1 and len(top_and) > 1):
        return None
    for pieces, (_, join) in zip((top_or, top_and), options):
        if len(pieces) > 1:
            children = [parse_expression(part, role, literal, depth+1) for part in pieces]
            if not all(child is not None for child in children):
                return None
            if role == "EXCLUSION":
                join = "ALL" if join == "ANY" else "ANY"
            return _group(join, children, text, role)
    return None


def parse_block(text, role, literal):
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    if len(lines) < 3:
        return None
    header = lines[0].rstrip(":：")
    if re.fullmatch(r"다음 (?:조건|요건) 중 (?:하나|어느 하나)(?:를 충족)?|다음 중 하나", header):
        join = "ANY"
    elif re.fullmatch(r"다음 (?:조건|요건)을 모두 충족", header):
        join = "ALL"
    else:
        return None
    children = [parse_expression(re.sub(r"^[-*•ㅇ○□]+\s*", "", line), role, literal) for line in lines[1:]]
    if not all(child is not None for child in children):
        return None
    if role == "EXCLUSION":
        join = "ALL" if join == "ANY" else "ANY"
    return _group(join, children, text, role)
