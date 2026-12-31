import json

from .ai_client import ANALYSIS_MODEL, chat_json

AI03_SYSTEM_PROMPT = """당신은 StartFit의 IT 스타트업 벤치마킹 분석가입니다.
제공된 사용자 아이디어(<user_idea_input>)와 [VERIFIED_FACT] 기반 유사 기업 목록(성장 사례 및 중단/인수 사례 포함)을 비교하십시오.
반드시 확인된 사실(Fact)과 전략적 가설(Hypothesis)을 분리하며, 기업 소개나 운영 상태만으로 실패·성공 원인을 단정 짓지 마십시오.
입력에 없는 투자금, 매출, 폐업 사유를 절대 지어내지 마십시오."""


def _non_empty_list(values, limit=3) -> list[str]:
    cleaned = []
    for item in values or []:
        text = str(item).strip()
        if text:
            cleaned.append(text)
        if len(cleaned) >= limit:
            break
    return cleaned


def enrich_company_comparisons(idea_version, candidates: list, *, use_ai: bool = True) -> str:
    """Enrich Top-K candidates via a single batched AI-03 call without altering Fact fields."""
    if not candidates:
        return "not_requested"
    if not use_ai:
        return "partial"

    idea_payload = {
        "title": idea_version.idea.title,
        "problem_statement": idea_version.problem_statement,
        "solution_summary": idea_version.solution_summary,
        "target_customer": idea_version.target_customer,
        "core_technology": idea_version.core_technology,
        "revenue_model": idea_version.revenue_model,
    }
    verified_companies = [
        {
            "company_id": cand.company.pk,
            "name": cand.company.company_name,
            "source_name": cand.company.source_name,
            "operating_status": cand.company.operating_status,
            "similarity_score": cand.similarity_score,
            "axis_scores": cand.axis_scores,
            "fact_summary": cand.fact_summary_json,
            "discontinuation_reason": cand.discontinuation_reason,
        }
        for cand in candidates
    ]

    user_prompt = (
        "<user_idea_input>\n"
        f"{json.dumps(idea_payload, ensure_ascii=False)}\n"
        "</user_idea_input>\n\n"
        "[VERIFIED_FACT: 유사 기업 Top-5 및 외부 시그널]\n"
        f"{json.dumps(verified_companies, ensure_ascii=False)}\n\n"
        "각 company_id 별로 아래 JSON 객체로만 응답하세요:\n"
        "{\n"
        '  "matches": [\n'
        "    {\n"
        '      "company_id": 1,\n'
        '      "recommendation_reason": "사업 모델·핵심 기술 측면의 추천 근거 1~2문장",\n'
        '      "comparison_json": {\n'
        '        "commonalities": ["공통점1"],\n'
        '        "differences": ["차이점1"],\n'
        '        "differentiation_factors": ["검토할 차별화 요소1"]\n'
        "      },\n"
        '      "hypothesis_json": {\n'
        '        "reference_strategy": "참고할 전략 (해석/제안)",\n'
        '        "validation_hypotheses": ["추가 검증이 필요한 가설1"]\n'
        "      }\n"
        "    }\n"
        "  ]\n"
        "}"
    )

    response = chat_json(
        AI03_SYSTEM_PROMPT,
        user_prompt,
        model=ANALYSIS_MODEL,
        max_tokens=1200,
        timeout=25.0,
    )
    if not isinstance(response, dict) or not isinstance(response.get("matches"), list):
        return "partial"

    by_id = {
        entry.get("company_id"): entry
        for entry in response["matches"]
        if isinstance(entry, dict) and isinstance(entry.get("company_id"), int)
    }

    enriched_count = 0
    for cand in candidates:
        entry = by_id.get(cand.company.pk)
        if not entry:
            continue

        updated = False
        reason = str(entry.get("recommendation_reason") or "").strip()
        if reason:
            cand.recommendation_reason = reason
            updated = True

        comp_raw = entry.get("comparison_json")
        if isinstance(comp_raw, dict):
            commonalities = _non_empty_list(comp_raw.get("commonalities"))
            differences = _non_empty_list(comp_raw.get("differences"))
            factors = _non_empty_list(comp_raw.get("differentiation_factors"))
            if commonalities or differences or factors:
                cand.comparison_json = {
                    "commonalities": commonalities or cand.comparison_json.get("commonalities", []),
                    "differences": differences or cand.comparison_json.get("differences", []),
                    "differentiation_factors": factors
                    or cand.comparison_json.get("differentiation_factors", []),
                }
                updated = True

        hyp_raw = entry.get("hypothesis_json")
        if isinstance(hyp_raw, dict):
            ref_strategy = str(hyp_raw.get("reference_strategy") or "").strip() or None
            val_hypotheses = _non_empty_list(hyp_raw.get("validation_hypotheses"))
            if ref_strategy or val_hypotheses:
                cand.hypothesis_json = {
                    "reference_strategy": ref_strategy
                    or cand.hypothesis_json.get("reference_strategy"),
                    "validation_hypotheses": val_hypotheses
                    or cand.hypothesis_json.get("validation_hypotheses", []),
                }
                updated = True

        if updated:
            enriched_count += 1

    return "ok" if enriched_count == len(candidates) else "partial"
