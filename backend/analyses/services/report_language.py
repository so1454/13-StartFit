"""Founder-facing wording for P07. Keep the original analysis snapshots unchanged."""
import re

INTERNAL = re.compile(
    r"(?<![a-z0-9_])(?:API|TF[-_ ]?IDF|fallback|tfidf_fallback|ACTIVE|NULL|Top[- ]?5|Track\s*[AB]|"
    r"NEEDS_REVIEW|NO_GAP_FOUND|CONFIRMED_GAP|[A-Z_]+_GAP|GMS|AI[-_]?0[1-5])(?![a-z0-9_])|"
    r"(?:company|signal|program|patent|news|trend):\S+|임베딩|[가-힣]+\s*API|API[가-힣]",
    re.I,
)


def risk_message(row):
    if row.get("risk_type") == "COMPETITION_OVERLAP":
        n = row.get("metrics", {}).get("n_active")
        if n is None:
            return "운영 중인 유사 기업을 판단할 자료가 충분하지 않습니다."
        if not n:
            return "조사 범위에서 유사도가 높은 운영 기업은 확인되지 않았습니다. 다른 경쟁사가 있을 수 있습니다."
        return f"조사 범위에서 유사도가 높은 운영 기업은 {n}곳입니다. 실제 고객과 기능이 겹치는지 확인하세요."
    return row["evidence_fact"]


def present_risk(row):
    return {**row, "evidence_fact": risk_message(row), "limitations": [
        "아직 확인하지 못한 특허가 있어 관련 범위를 확정하기 어렵습니다."
        if note.startswith("조회 실패·부분 전달") else
        "보관된 특허 자료에 한정한 검토로 최신 공개 자료가 빠질 수 있습니다."
        if note.startswith("로컬 보관") else note
        for note in row.get("limitations", [])
    ]}


def report_guidance(a, b, scores):
    notes = []
    if not a.get("company_search_summary"):
        notes.append("기업 비교 자료가 부족해 경쟁 범위를 판단하기 어렵습니다.")
    elif not a.get("similar_companies"):
        notes.append("직접 비교할 기업을 찾지 못했습니다. 경쟁사가 없거나 차별성이 입증됐다는 뜻은 아닙니다.")
    elif len(a["similar_companies"]) <= 2:
        notes.append("비교 기업이 적어 시장 전체의 경쟁 상황으로 확대해 해석하기 어렵습니다.")
    if b.get("program_recommendations"):
        notes.append("추천 순위는 신청 자격이나 선정 가능성을 뜻하지 않습니다. 업종·지역·업력과 신청 기간을 공고 원문에서 확인하세요.")
    pending = []
    if scores["market"] is None:
        pending.append("고객 반응과 수요 검증 범위")
    if scores["differentiation"] is None:
        pending.append("운영 기업과 관련 특허의 비교 근거")
    if scores["tech_readiness"] is None:
        pending.append("핵심 기능 시험 결과")
    if scores["business_model"] is None:
        pending.append("수익모델과 가격 검증 여부")
    if scores["execution_readiness"] is None:
        if a["idea"].get("has_mvp") is None:
            pending.append("시제품 보유 여부")
        if any(r["risk_type"] == "FUNDING_GAP" and r["status"] == "NEEDS_REVIEW"
               for r in b["risk_assessments"]):
            pending.append("같은 기간의 예상 비용과 가용 예산")
        elif a["idea"].get("has_mvp") is not None:
            pending.append("시제품과 예산 준비 상태")
    if pending:
        notes.append("종합점수는 보류했습니다. " + ", ".join(pending) + " 항목을 추가로 확인해 주세요.")
    return notes


# AI-04 prose only. Never reinterpret the severity or change the order of tasks.
GENERIC = re.compile(
    r"문제없이 작동|귀하|당신의|기술적 기능|다음 단계로 중요|추가(?:적인)? (?:검증|테스트)[이가]? 필요|"
    r"검증이 필요(?:하다|합니다)|검증을 강화|차별성을 명확히|경쟁사(?:가|는)? 없(?:다|습니다)|"
    r"경쟁 우위가 입증(?:됐다|되었|됩니다)|(?:선정|신청 자격)이? 보장|침해하지 않습니다"
)
NUMBER = re.compile(r"\d+(?:,\d{3})*(?:\.\d+)?(?:%|만 원|만원|원|건|명|곳|점|배)?")
ACTIONS = {
    "MARKET_VALIDATION_GAP": "목표 고객에게 최근 같은 문제를 겪었을 때 어떤 방법으로 해결했고 얼마를 썼는지 물어보세요.",
    "TECH_VALIDATION_GAP": "핵심 기능을 실제 사용 조건에서 시험하고 예상과 달랐던 동작을 기록하세요.",
    "FUNDING_GAP": "다음 준비 단계에 드는 비용과 같은 기간에 쓸 수 있는 예산을 나란히 적어 보세요.",
    "TECH_DIFF_REVIEW": "관련 특허의 초록과 구현할 기능을 대조해 처리 순서가 겹치는 부분을 표시하세요.",
    "COMPETITION_OVERLAP": "고객이 지금 쓰는 대안과 제안한 서비스의 이용 절차를 단계별로 비교하세요.",
}


def clean_prose(value, idea):
    if not isinstance(value, str):
        return ""
    text = " ".join(value.split())
    if not text or INTERNAL.search(text) or GENERIC.search(text):
        return ""
    # Quantitative results belong in the server-rendered evidence, not generated claims.
    provided = " ".join(str(v or "") for v in idea.values())
    if set(NUMBER.findall(text)) - set(NUMBER.findall(provided)):
        return ""
    return text


def summary_text(value, idea):
    text = clean_prose(value, idea)
    sentences = re.split(r"(?<=[.!?])\s+", text)
    if len(sentences) != 3 or len(set(sentences)) != 3 or len(text) > 360:
        return ""
    if not sentences[-1].endswith(("세요.", "십시오.", "제안합니다.", "권합니다.")):
        return ""
    return text


def fallback_summary(risks):
    # Prefer a confirmed finding over an unknown, retaining the server order within each group.
    for status in ("CONFIRMED_GAP", "NEEDS_REVIEW"):
        for row in risks:
            if row.get("status") != status:
                continue
            kind = row.get("risk_type")
            if kind not in ACTIONS:
                continue
            fact = row.get("evidence_fact") or ""
            if not fact or INTERNAL.search(fact):
                fact = "현재 자료만으로 판단하기 어려운 항목이 있습니다."
            action = ACTIONS[kind]
            if status == "NEEDS_REVIEW" and kind == "TECH_DIFF_REVIEW":
                action = "핵심 기능을 설명하는 검색어를 정하고 관련 특허 초록을 다시 확인하세요."
            return f"{fact} {action}"
    return "평가 근거를 실제 사용 환경과 대조하세요. 고객이 직접 사용한 결과를 기록해 다음 버전과 비교하세요."
