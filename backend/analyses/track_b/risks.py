"""Policy rules only: no ORM, HTTP, AI, report persistence or public API changes."""
from copy import deepcopy
from datetime import datetime, timezone
from hashlib import sha256
import json

from .contracts import IDEA_FIELDS, IDENTITY, require, validate_input, validate_reviews

POLICY_VERSION = "week1-feedback-2026-12-17"
ENGINE_VERSION = "risk-rules-0.1"
TITLES = {
    "FUNDING_GAP": "다음 준비에 필요한 자금 확인",
    "TECH_VALIDATION_GAP": "핵심 기능의 기술 검증",
    "COMPETITION_OVERLAP": "유사 운영 기업과의 경쟁 중복",
    "TECH_DIFF_REVIEW": "관련 특허와의 기능 차별화 검토",
    "MARKET_VALIDATION_GAP": "목표 고객의 수요 검증",
}
LABELS = {
    "step": "다음 준비 목표", "period": "비교 기간", "purpose": "자금 용도",
    "currency": "비교 통화", "expected_cost": "예상 비용", "available_budget": "가용 예산",
    "blocking_next_step": "다음 필수 단계의 중단 여부", "tested": "핵심 기능 시험 이력",
    "core_function": "시험할 핵심 기능", "data_source": "자료 출처", "method": "검증 방법",
    "success_criterion": "성공 판단 기준", "result": "측정·반응 결과", "scope": "확인 범위",
    "remaining_gap": "남은 필수 검증", "test_path_ready": "실행 가능한 시험 경로",
    "validated": "직접 고객 반응 확인 이력", "first_customer": "첫 고객군", "problem": "고객 문제",
    "access_path": "고객에게 접근할 방법", "price_is_core": "가격이 핵심 가정인지 여부",
    "price_validated": "지불 의향·가격 반응 확인",
}
EVIDENCE = ("data_source", "method", "success_criterion", "result", "scope")
SUCCESS = {"ok", "cache_hit", "local_fallback"}


class Answers:
    def __init__(self, values):
        self.values = values

    def state(self, path):
        return self.values[path]["answer_status"]

    def value(self, path):
        item = self.values[path]
        if item["answer_status"] == "ANSWERED":
            return item["value"]
        if item["answer_status"] == "NONE":
            if path == "funding.available_budget":
                return 0
            if path.endswith((".tested", ".validated", ".price_validated", ".blocking_next_step", ".test_path_ready")) or path in {"has_mvp", "has_funding_need", "program_opt_in"}:
                return False
        return None

    def known(self, group, names):
        return all(self.value(f"{group}.{name}") is not None for name in names)


def _assessment(code, state, fact, *, severity=None, missing=(), questions=(), refs=(), metrics=None, limitations=()):
    return {
        "risk_type": code, "status": state, "severity": severity, "evidence_fact": fact,
        "missing_evidence": list(missing), "questions": list(questions),
        "evidence_refs": list(refs), "metrics": metrics or {}, "limitations": list(limitations),
    }


def _questions(answers, paths):
    output = []
    for path in paths:
        if answers.state(path) != "UNANSWERED":
            continue
        group, field = path.split(".")
        if group == "funding":
            plan_state = answers.values.get("funding.step", {}).get("answer_status")
            purpose_state = answers.values.get("funding.purpose", {}).get("answer_status")
            if field != "step" and plan_state == "NONE":
                continue
            if field in {"currency", "expected_cost", "available_budget", "blocking_next_step"} and purpose_state == "NONE":
                continue
        label = LABELS[field]
        if group == "funding":
            reason = "예상 비용과 같은 준비 범위의 예산을 비교하면 필요한 지원을 살펴볼 수 있어요."
        elif group == "technical_validation":
            reason = "어디까지 시험했는지 알면 남은 기능 점검을 구분할 수 있어요."
        else:
            reason = "어떤 고객 반응을 확인했는지 알면 다음 검증을 정할 수 있어요."
        output.append(f"{reason} {label}에 대해 알려주세요. 없다면 없음, 모르면 아직 모르겠어요로 답할 수 있어요.")
    return output


def _review(code, fact, answers, group, fields, **options):
    paths = [f"{group}.{name}" for name in fields]
    return _assessment(
        code, "NEEDS_REVIEW", fact,
        missing=[LABELS[name] for name in fields], questions=_questions(answers, paths),
        refs=[f"input:{path}" for path in sorted(set(paths) | {
            key for key, response in answers.values.items() if key.startswith(group + ".")
            and response["answer_status"] in {"ANSWERED", "NONE"}
        })], **options,
    )


def funding(answers):
    code, group = "FUNDING_GAP", "funding"
    required = ("step", "period", "purpose", "currency", "expected_cost", "available_budget")
    missing = [name for name in required if answers.value(f"{group}.{name}") is None]
    if missing:
        return _review(code, "비용·예산·동일한 비교 범위를 아직 확인하지 못했어요. 지원 희망만으로 부족을 확정하지 않아요.",
                       answers, group, missing, metrics={"shortfall_krw": None})
    shortfall = max(0, answers.value("funding.expected_cost") - answers.value("funding.available_budget"))
    metrics = {"shortfall_krw": shortfall}
    refs = [f"input:funding.{name}" for name in required]
    fact = f"확인한 동일 준비·기간·원화 기준 부족액은 {shortfall:,}원이에요."
    if not shortfall:
        return _assessment(code, "NO_GAP_FOUND", fact, refs=refs, metrics=metrics)
    blocked = answers.value("funding.blocking_next_step")
    if blocked is None:
        return _review(code, fact + " 다음 준비에 미치는 영향은 추가 확인이 필요해요.",
                       answers, group, ["blocking_next_step"], metrics=metrics)
    impact = "부족으로 다음 필수 단계가 중단된다고 답했어요." if blocked else "범위·순서를 조정해 진행할 수 있다고 답했어요."
    return _assessment(code, "CONFIRMED_GAP", fact + " " + impact, severity="HIGH" if blocked else "MEDIUM",
                       refs=refs + ["input:funding.blocking_next_step"], metrics=metrics)


def technical(answers):
    code, group = "TECH_VALIDATION_GAP", "technical_validation"
    val = lambda name: answers.value(f"{group}.{name}")
    tested = val("tested")
    if tested is None:
        return _review(code, "MVP 보유 여부와 별개로 핵심 기능을 시험한 범위를 아직 확인하지 못했어요.",
                       answers, group, ["tested"])
    if not val("core_function"):
        return _review(code, "현재 단계에 필요한 핵심 기능의 범위를 확인해야 해요.", answers, group, ["core_function"])
    blocked, path_ready, remaining = val("blocking_next_step"), val("test_path_ready"), val("remaining_gap")
    if tested is False and remaining == "NONE":
        return _review(code, "핵심 기능을 시험하지 않았다는 응답과 필수 검증을 마쳤다는 응답을 함께 확인해야 해요.", answers, group, ["tested", "remaining_gap"])
    refs = [f"input:{group}.{name}" for name in ("tested", "core_function", "blocking_next_step", "remaining_gap")]
    if blocked is True:
        if path_ready is True or remaining == "NONE":
            return _review(code, "다음 단계가 중단된다는 응답과 시험 경로·남은 시험 응답을 함께 확인해야 해요.",
                           answers, group, ["blocking_next_step", "test_path_ready", "remaining_gap"])
        if path_ready is None:
            return _review(code, "중단된 필수 기능을 시험할 수 있는 경로가 있는지 확인이 필요해요.",
                           answers, group, ["test_path_ready"])
        return _assessment(code, "CONFIRMED_GAP", "필수 핵심 기능을 구현·시험할 경로가 없어 다음 단계가 중단된다고 답했어요.",
                           severity="HIGH", refs=refs + ["input:technical_validation.test_path_ready"])
    if tested is False or remaining in {"CORE_UNTESTED", "REQUIRED_CONDITIONS"}:
        return _assessment(code, "CONFIRMED_GAP", "핵심 기능 또는 실제 사용 조건의 필수 시험이 남아 있다고 답했어요.",
                           severity="MEDIUM", refs=refs,
                           limitations=["일부 시험·표본의 결과를 서비스 전체 성능으로 일반화하지 않아요."])
    missing = [name for name in (*EVIDENCE, "remaining_gap") if val(name) is None]
    if missing:
        return _review(code, "시험 여부만으로 검증 완료나 심각도 완화를 판단하지 않아요.", answers, group, missing)
    refs += [f"input:{group}.{name}" for name in EVIDENCE]
    if remaining == "LIMITED_CHECKS":
        return _assessment(code, "CONFIRMED_GAP", "확인한 핵심 사용 조건은 시험했고 제한된 예외·추가 표본 점검이 남아 있어요.",
                           severity="LOW", refs=refs)
    return _assessment(code, "NO_GAP_FOUND", "사용자가 제시한 이번 단계의 시험 범위 안에서 남은 필수 미검증 항목을 확인하지 못했어요.",
                       refs=refs, limitations=["다른 기능·환경·단계까지 검증됐다는 뜻은 아니에요."])


def market(answers):
    code, group = "MARKET_VALIDATION_GAP", "market_validation"
    val = lambda name: answers.value(f"{group}.{name}")
    validated = val("validated")
    if validated is None:
        return _review(code, "검색 관심도·뉴스와 별개로 직접 고객 반응은 아직 확인하지 못했어요.",
                       answers, group, ["validated"])
    if validated is False:
        if val("remaining_gap") == "NONE":
            return _review(code, "고객 반응을 확인하지 않았다는 응답과 필수 검증을 마쳤다는 응답을 함께 확인해야 해요.",
                           answers, group, ["validated", "remaining_gap"])
        if answers.state(f"{group}.first_customer") == "NONE" and val("blocking_next_step") is True:
            return _assessment(code, "CONFIRMED_GAP", "첫 고객군을 정하지 못했고 직접 검증도 없어 다음 필수 검증을 시작할 수 없다고 답했어요.",
                               severity="HIGH", refs=["input:market_validation." + key for key in
                                                      ("validated", "first_customer", "blocking_next_step")])
        if answers.state(f"{group}.first_customer") == "NONE" and val("blocking_next_step") is None:
            return _review(code, "첫 고객군과 직접 반응이 없다는 답변을 받았어요. 다음 필수 검증에 미치는 영향이 더 필요해요.",
                           answers, group, ["blocking_next_step"])
        missing = [name for name in ("first_customer", "problem", "access_path") if val(name) is None]
        if missing:
            return _review(code, "고객 반응을 확인하지 않았다는 응답은 있지만 첫 고객군·문제·접근 경로가 더 필요해요.",
                           answers, group, missing)
        return _assessment(code, "CONFIRMED_GAP", "첫 고객군과 접근 경로는 정했지만 직접 수요 검증은 아직 하지 않았다고 답했어요.",
                           severity="MEDIUM", refs=["input:market_validation." + key for key in
                                                    ("validated", "first_customer", "problem", "access_path")])
    if val("remaining_gap") == "REQUIRED_VALIDATION":
        return _assessment(code, "CONFIRMED_GAP", "일부 고객 반응을 확인했지만 이번 단계의 필수 수요·가격 검증은 남아 있어요.",
                           severity="MEDIUM", refs=["input:market_validation.validated", "input:market_validation.remaining_gap"])
    required = ("first_customer", "problem", *EVIDENCE, "remaining_gap", "price_is_core")
    missing = [name for name in required if val(name) is None]
    if val("price_is_core") is True and val("price_validated") is None:
        missing.append("price_validated")
    if missing:
        return _review(code, "반응이 좋았다는 설명만으로 충분한 고객 검증이라고 판단하지 않아요.",
                       answers, group, missing)
    if val("blocking_next_step") is True and val("remaining_gap") == "NONE":
        return _review(code, "다음 검증이 중단됐다는 응답과 필수 검증을 마쳤다는 응답을 함께 확인해야 해요.",
                       answers, group, ["blocking_next_step", "remaining_gap"])
    refs = ["input:market_validation." + key for key in (*required, "price_validated")]
    if val("price_is_core") is True and val("price_validated") is False:
        return _assessment(code, "CONFIRMED_GAP", "가격이 핵심 가정이지만 지불 의향·가격 반응은 아직 확인하지 않았어요.",
                           severity="MEDIUM", refs=refs)
    if val("remaining_gap") == "LIMITED_CHECKS":
        return _assessment(code, "CONFIRMED_GAP", "현재 단계의 주요 수요 가정을 직접 확인했고 제한된 고객군·조건 점검이 남아 있어요.",
                           severity="LOW", refs=refs)
    return _assessment(code, "NO_GAP_FOUND", "직접 제시한 목표 고객·기간·검증 범위 안에서 남은 필수 검증을 확인하지 못했어요.",
                       refs=refs, limitations=["해당 고객 표본의 결과를 시장 전체로 일반화하지 않아요."])


def competition(handoff):
    code = "COMPETITION_OVERLAP"
    companies = {item["company_id"]: item for item in handoff["similar_companies"]}
    active = [c for c in companies.values() if c["operating_status"] == "ACTIVE" and c["similarity_score"] >= .72]
    uncertain = [c for c in companies.values() if c["operating_status"] == "UNKNOWN" and c["similarity_score"] >= .72]
    stopped = [c for c in companies.values() if c["case_category"] == "DISCONTINUED"]
    n = len(active)
    partial = handoff["processing_status"]["company_search"] != "ok"
    limitations = []
    if partial or uncertain:
        limitations.append("일부 기업 조회·운영 상태가 미확인이므로 확인된 운영 기업 수는 최소 건수예요.")
    if stopped:
        limitations.append("중단 사례는 운영 경쟁 수에 포함하지 않으며 사유·관련성은 별도 확인 대상이에요.")
    metrics = {"n_active": n, "company_ids": sorted(c["company_id"] for c in active),
               "discontinued_ids": sorted(c["company_id"] for c in stopped)}
    fact = f"전달된 Top-5 중 중복을 제거한 ACTIVE·최종 유사도 0.72 이상 기업은 {n}곳이에요."
    refs = sorted({c["source_ref"] for c in companies.values()})
    if n >= 3:
        state, severity = "CONFIRMED_GAP", "HIGH"
    elif partial or uncertain or (n < 2 and len(stopped) >= 2):
        state, severity = "NEEDS_REVIEW", None
    elif n == 2:
        state, severity = "CONFIRMED_GAP", "MEDIUM"
    else:
        state, severity = "NO_GAP_FOUND", None
    return _assessment(code, state, fact, severity=severity, refs=refs, metrics=metrics,
                       missing=["기업 조회·운영 상태 또는 중단 사례 관련성"] if state == "NEEDS_REVIEW" else (),
                       limitations=limitations)


def patents(handoff, reviews):
    code = "TECH_DIFF_REVIEW"
    search = handoff["patent_search"]
    related = [review for review in reviews.values() if review["status"] == "CONFIRMED_RELATED"]
    reviewed = sum(review["status"] != "UNREVIEWED" for review in reviews.values())
    n = len(related)
    total = search["total_unique_matches"]
    complete_lookup = (
        handoff["external_api_status"]["kipris"] in SUCCESS
        and bool(search["queries"]) and all(q["status"] in SUCCESS for q in search["queries"])
    )
    unresolved = None if total is None or not complete_lookup else max(0, total - reviewed)
    limitations = []
    if unresolved != 0:
        limitations.append("조회 실패·부분 전달·미검토 후보를 관련 없음이나 0건으로 바꾸지 않았어요.")
    if handoff["external_api_status"]["kipris"] == "local_fallback":
        limitations.append("로컬 보관 특허에서 확인한 범위이며 전체 특허 검색 결과가 아니에요.")
    if n >= 10:
        state, severity = "CONFIRMED_GAP", "HIGH"
    elif 3 <= n <= 9 and unresolved is not None and n + unresolved < 10:
        state, severity = "CONFIRMED_GAP", "MEDIUM"
    elif unresolved == 0:
        state, severity = ("CONFIRMED_GAP", "MEDIUM") if n >= 3 else ("NO_GAP_FOUND", None)
    else:
        state, severity = "NEEDS_REVIEW", None
    return _assessment(
        code, state, f"핵심 기능 대응·원문 인용·출처가 확인된 고유 특허는 {n}건이에요.",
        severity=severity, metrics={"related_unique_count": n, "reviewed_unique_count": reviewed,
                                   "search_unique_count": total, "unreviewed_count": unresolved},
        refs=sorted({ref for r in related for ref in r["source_refs"]}),
        missing=["특허 조회·전체 전달 범위·핵심 기능 관련성 검토"] if state == "NEEDS_REVIEW" else (),
        limitations=limitations + ["기능 차별화 검토이며 법적 침해 여부의 판단이 아니에요."],
    )


def diagnose_risks(track_a, version_input, *, patent_relevance=None, generated_at=None):
    """Return a private risk-only result for a trusted owner-checked saved version."""
    idea, responses = validate_input(track_a, version_input)
    reviews = validate_reviews(track_a, patent_relevance)
    stamp = generated_at or datetime.now(timezone.utc)
    require(isinstance(stamp, datetime) and stamp.utcoffset() is not None, "GENERATED_AT")
    answers = Answers(responses)
    assessments = [
        funding(answers), technical(answers), competition(track_a), patents(track_a, reviews), market(answers),
    ]
    confirmed = [item for item in assessments if item["status"] == "CONFIRMED_GAP"]
    confirmed.sort(key=lambda item: ({"HIGH": 0, "MEDIUM": 1, "LOW": 2}[item["severity"]], item["risk_type"]))
    gaps = [{
        "risk_type": item["risk_type"], "severity": item["severity"], "title": TITLES[item["risk_type"]],
        "evidence_fact": item["evidence_fact"],
        "hypothesis_detail": "확인한 준비 범위에 맞춰 남은 검증·비교·자원 확보 방법을 점검해요.",
        "priority_rank": rank,
    } for rank, item in enumerate(confirmed, 1)]
    safe_idea = {key: deepcopy(idea[key]) for key in IDEA_FIELDS}
    for key in ("has_mvp", "has_funding_need"):
        safe_idea[key] = answers.value(key)
    snapshot = {"idea": safe_idea, "responses": deepcopy(responses)}
    canonical = json.dumps(
        {"policy_version": POLICY_VERSION, "engine_version": ENGINE_VERSION,
         "track_a": track_a, "input": snapshot, "reviews": reviews},
        ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False,
    )
    offer = responses["program_opt_in"]
    show_offer = offer["answer_status"] == "UNANSWERED"
    return {
        "schema_version": "1.0-proposal", "engine_version": ENGINE_VERSION,
        **{key: track_a[key] for key in IDENTITY}, "policy_version": POLICY_VERSION,
        "generated_at": stamp.isoformat(), "track_a_generated_at": track_a["generated_at"],
        "input_fingerprint": sha256(canonical.encode("utf-8")).hexdigest(),
        "component_status": {"risk_diagnosis": "COMPLETED", "program_recommendations": "NOT_RUN", "final_report": "NOT_RUN"},
        "input_snapshot": snapshot, "risk_assessments": assessments, "risk_gaps": gaps,
        "sources": {ref: deepcopy(track_a["sources"][ref]) for ref in sorted({
            ref for item in assessments for ref in item["evidence_refs"] if not ref.startswith("input:")
        })},
        "patent_relevance": {"items": [reviews[key] for key in sorted(reviews)]},
        "support_program_offer": {
            "show_prompt": show_offer, "answer_status": offer["answer_status"], "selected": answers.value("program_opt_in"),
            "question": "지원사업에는 비용 지원 외에도 실증·멘토링 등이 있어요. 현재 준비에 도움이 되는 지원사업도 살펴볼까요?" if show_offer else None,
        },
        "analysis_limitations": list(dict.fromkeys(
            ["이 결과는 리스크 진단 단계이며 자격·맞춤 추천·종합 평가·보고서 저장은 실행하지 않았어요."]
            + [text for item in assessments for text in item["limitations"]]
            + [item["evidence_fact"] for item in assessments if item["status"] == "NEEDS_REVIEW"]
        )),
    }
