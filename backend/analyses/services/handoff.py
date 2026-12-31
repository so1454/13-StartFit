from django.utils import timezone

from .ai_client import DEFAULT_EMBEDDING_DIMENSIONS, DEFAULT_EMBEDDING_MODEL, is_valid_embedding
from .recommender import RecommendationResult, sanitize_http_url


def _non_empty(value):
    if not isinstance(value, str):
        return None
    stripped = value.strip()
    return stripped or None


def _normalize_structured_keywords(raw_kw):
    if not isinstance(raw_kw, dict):
        return None
    core_keywords = [str(x).strip() for x in raw_kw.get("core_keywords", []) if str(x).strip()]
    industry_tags = [str(x).strip() for x in raw_kw.get("industry_tags", []) if str(x).strip()]
    if not core_keywords and not industry_tags:
        return None

    allowed_customer = {"B2B", "B2C", "B2B2C", "B2G", "UNKNOWN", None}
    allowed_revenue = {"SUBSCRIPTION", "TRANSACTION", "LICENSE", "AD", "ETC", None}
    customer_type = raw_kw.get("target_customer_type")
    revenue_model = raw_kw.get("revenue_model")
    return {
        "core_keywords": core_keywords,
        "industry_tags": industry_tags,
        "target_customer_type": customer_type if customer_type in allowed_customer else None,
        "revenue_model": revenue_model if revenue_model in allowed_revenue else None,
    }


def _normalize_search_queries(raw_queries):
    if not isinstance(raw_queries, dict):
        return {"patent_queries": [], "trend_queries": []}
    return {
        "patent_queries": [str(x).strip() for x in raw_queries.get("patent_queries", []) if str(x).strip()],
        "trend_queries": [str(x).strip() for x in raw_queries.get("trend_queries", []) if str(x).strip()],
    }


def _normalize_missing_fields(raw_missing):
    if not isinstance(raw_missing, list):
        return []
    items = []
    for entry in raw_missing:
        if isinstance(entry, dict):
            field = _non_empty(entry.get("field"))
            question = _non_empty(entry.get("question"))
            if field and question:
                items.append({"field": field, "question": question})
    return items


def build_track_a_handoff(
    idea_version,
    recommendation_result: RecommendationResult,
    *,
    idea_embedding=None,
    external_evidence=None,
    company_comparison_status: str | None = None,
) -> dict:
    """Build a Track A -> Track B handoff payload conforming to docs/source/track-a-handoff.schema.json."""
    now_iso = timezone.localtime(timezone.now()).isoformat(timespec="seconds")
    idea = idea_version.idea
    context = idea_version.applicant_context

    structured_keywords = _normalize_structured_keywords(idea_version.structured_keywords)
    idea_structure_status = "ok" if structured_keywords is not None else "not_requested"

    if recommendation_result.scored_count > 0:
        company_search_status = "ok"
        scoring_mode = recommendation_result.scoring_mode
        search_summary = {
            "scored_count": recommendation_result.scored_count,
            "eligible_count": recommendation_result.eligible_count,
        }
    else:
        company_search_status = "not_requested"
        scoring_mode = None
        search_summary = None

    if company_comparison_status in {"ok", "partial", "error", "not_requested"}:
        comparison_status = company_comparison_status
    else:
        comparison_status = "partial" if recommendation_result.matches else "not_requested"

    raw_stage = context.get("startup_stage")
    startup_stage = raw_stage if raw_stage in {"PRE_STARTUP", "EARLY", "GROWTH", "ETC"} else None

    embedding_payload = None
    if is_valid_embedding(idea_embedding):
        embedding_payload = {
            "model": DEFAULT_EMBEDDING_MODEL,
            "dimensions": DEFAULT_EMBEDDING_DIMENSIONS,
            "values": [float(v) for v in idea_embedding],
        }

    sources = {}
    similar_companies_payload = []
    verified_facts = []

    for cand in recommendation_result.matches:
        comp = cand.company
        comp_ref = f"company:{comp.pk}"
        collected_iso = timezone.localtime(comp.collected_at).isoformat(timespec="seconds")
        sources[comp_ref] = {
            "source_name": comp.source_name,
            "source_url": sanitize_http_url(comp.source_url),
            "collected_at": collected_iso,
        }

        comp_signals = list(comp.signals.all())
        for sig in comp_signals:
            sig_ref = f"signal:{sig.pk}"
            if _non_empty(sig.title) and _non_empty(sig.summary):
                sources[sig_ref] = {
                    "source_name": _non_empty(sig.source_name) or comp.source_name,
                    "source_url": sanitize_http_url(sig.source_url),
                    "collected_at": timezone.localtime(sig.collected_at).isoformat(timespec="seconds"),
                }

        verified_signals = [
            sig for sig in comp_signals if sig.signal_type in ("NTS_STATUS", "DART_FINANCE")
        ]
        latest_verified_at = (
            timezone.localtime(max(sig.collected_at for sig in verified_signals)).isoformat(timespec="seconds")
            if verified_signals
            else None
        )

        comp_entry = {
            "company_id": comp.pk,
            "name": comp.company_name,
            "rank_order": cand.rank_order,
            "similarity_score": cand.similarity_score,
            "axis_scores": cand.axis_scores,
            "score_breakdown": cand.score_breakdown,
            "operating_status": comp.operating_status,
            "status_verified_at": latest_verified_at,
            "case_category": cand.case_category,
            "recommendation_reason": cand.recommendation_reason,
            "source_ref": comp_ref,
            "fact_summary_json": cand.fact_summary_json,
            "comparison_json": cand.comparison_json,
            "hypothesis_json": cand.hypothesis_json,
        }
        if cand.discontinuation_reason is not None:
            comp_entry["discontinuation_reason"] = cand.discontinuation_reason
        similar_companies_payload.append(comp_entry)

        fact_desc = _non_empty(comp.one_liner) or _non_empty(comp.summary_ko) or comp.company_name
        verified_facts.append(
            {
                "text": f"{comp.company_name}: {fact_desc}",
                "source_ref": comp_ref,
            }
        )

    if isinstance(external_evidence, dict):
        ext_status = dict(external_evidence.get("external_api_status") or {})
        sources.update(external_evidence.get("sources") or {})
        trend_snapshot = external_evidence.get("trend_snapshot")
        market_news = list(external_evidence.get("market_news") or [])
        patent_search = external_evidence.get("patent_search") or {
            "queries": [],
            "total_unique_matches": None,
            "items": [],
        }
    else:
        ext_status = {
            "naver_trend": "not_requested",
            "naver_news": "not_requested",
            "kipris": "not_requested",
        }
        trend_snapshot = None
        market_news = []
        patent_search = {
            "queries": [],
            "total_unique_matches": None,
            "items": [],
        }

    # Enforce schema invariants between external_api_status and payloads
    if ext_status.get("naver_trend") in {"timeout", "error", "not_requested"}:
        trend_snapshot = None
    if ext_status.get("naver_news") in {"timeout", "error", "not_requested"}:
        market_news = []
    if ext_status.get("kipris") in {"timeout", "error", "not_requested"}:
        patent_search = {
            "queries": [
                {"keyword": q.get("keyword", ""), "status": q.get("status", "error"), "match_count": None}
                for q in (patent_search.get("queries") or [])
                if q.get("keyword")
            ],
            "total_unique_matches": None,
            "items": [],
        }

    market_facts = []
    if trend_snapshot is not None:
        trend_fact = {
            "text": f"네이버 데이터랩 기준 최근 검색 관심도 추이가 수집되었습니다 (키워드: {', '.join(trend_snapshot['keywords'])}).",
            "source_ref": trend_snapshot["source_ref"],
        }
        verified_facts.append(trend_fact)
        market_facts.append(trend_fact)
    if market_news:
        news_fact = {
            "text": f"관련 시장 뉴스: {market_news[0]['title']}",
            "source_ref": market_news[0]["source_ref"],
        }
        verified_facts.append(news_fact)
        market_facts.append(news_fact)
    if patent_search.get("items"):
        top_patent = patent_search["items"][0]
        verified_facts.append(
            {
                "text": f"선행 특허 확인: {top_patent['title']} ({top_patent['application_no']})",
                "source_ref": top_patent["source_ref"],
            }
        )

    hypotheses = []
    if recommendation_result.matches:
        hypotheses.append(
            "유사 기업과의 비교는 공개 기업 소개 기반이며, 실제 경쟁 우위는 고객 인터뷰와 시제품 검증이 필요합니다."
        )

    limitations = []
    if external_evidence is None:
        limitations.append(
            "공개된 기업 소개를 기준으로 비교했습니다. 검색 관심도와 뉴스, 특허는 이번 검토에 포함되지 않았습니다."
        )
    else:
        if trend_snapshot is not None:
            limitations.append("검색 관심도는 상대 지표이며 실제 매출이나 고객 수요 검증을 대신할 수 없습니다.")
        elif ext_status.get("naver_trend") in {"timeout", "error"}:
            limitations.append("이 기간의 검색 관심도는 확인하지 못했습니다.")
        if ext_status.get("naver_news") in {"timeout", "error"}:
            limitations.append("최근 관련 기사를 확인하지 못했습니다.")
        elif not market_news:
            limitations.append("이번 조사에서 아이디어와 직접 연결할 기사를 확보하지 못했습니다.")
        if ext_status.get("kipris") in {"timeout", "error", "partial"}:
            limitations.append("특허 자료를 모두 확인하지 못해 검토 범위가 제한됩니다.")
    if scoring_mode == "tfidf_fallback":
        limitations.append("기업 소개의 표현과 분류를 중심으로 비교해 같은 의미의 다른 표현은 놓칠 수 있습니다.")
    if 0 < recommendation_result.scored_count and 0 < recommendation_result.eligible_count < 5:
        limitations.append(f"비교 기준을 충족한 기업은 {recommendation_result.eligible_count}곳입니다. 조사 범위 밖에도 경쟁사가 있을 수 있습니다.")
    if not limitations:
        limitations.append("분석 시점에 확인한 공개 자료를 기준으로 비교했습니다.")

    diff_evidence = (
        {
            "criterion": "differentiation",
            "status": "available",
            "facts": [verified_facts[0]],
            "missing_evidence": [],
        }
        if recommendation_result.matches
        else {
            "criterion": "differentiation",
            "status": "insufficient",
            "facts": [],
            "missing_evidence": ["유사 기업 후보가 확인되지 않아 차별화 근거가 부족합니다."],
        }
    )

    tech_evidence = (
        {
            "criterion": "tech_readiness",
            "status": "insufficient",
            "facts": [],
            "missing_evidence": [
                "MVP 보유 여부가 미확인입니다." if idea_version.has_mvp is None
                else "MVP 미보유로 기술 검증 지표가 부족합니다."
            ],
        }
        if idea_version.has_mvp is not True
        else {
            "criterion": "tech_readiness",
            "status": "not_assessed",
            "facts": [],
            "missing_evidence": [],
        }
    )

    market_evidence = (
        {
            "criterion": "market",
            "status": "available",
            "facts": market_facts,
            "missing_evidence": [],
        }
        if market_facts
        else {
            "criterion": "market",
            "status": "insufficient",
            "facts": [],
            "missing_evidence": ["네이버 트렌드·뉴스 등 실시간 시장 근거가 아직 조회되지 않았습니다."],
        }
    )

    evaluation_evidence = [
        market_evidence,
        diff_evidence,
        tech_evidence,
        {
            "criterion": "business_model",
            "status": "insufficient" if not _non_empty(idea_version.revenue_model) else "not_assessed",
            "facts": [],
            "missing_evidence": (
                ["수익 모델 및 가격 검증 자료가 필요합니다."]
                if not _non_empty(idea_version.revenue_model)
                else []
            ),
        },
        {
            "criterion": "execution_readiness",
            "status": "not_assessed",
            "facts": [],
            "missing_evidence": [],
        },
        {
            "criterion": "funding_fit",
            "status": "not_assessed",
            "facts": [],
            "missing_evidence": [],
        },
    ]

    return {
        "schema_version": "1.1",
        "idea_id": idea.pk,
        "idea_version_id": idea_version.pk,
        "version_no": idea_version.version_no,
        "generated_at": now_iso,
        "idea": {
            "title": idea.title,
            "problem_statement": idea_version.problem_statement,
            "solution_summary": idea_version.solution_summary,
            "target_customer": idea_version.target_customer,
            "core_technology": _non_empty(idea_version.core_technology),
            "revenue_model": _non_empty(idea_version.revenue_model),
            "preparation_stage": idea_version.preparation_stage,
            "has_funding_need": idea_version.has_funding_need,
            "has_mvp": idea_version.has_mvp,
            "structured_keywords": structured_keywords,
            "search_queries": _normalize_search_queries(idea_version.search_queries),
            "missing_fields": _normalize_missing_fields(idea_version.missing_fields),
        },
        "applicant_context": {
            "startup_stage": startup_stage,
            "business_region": context.get("business_region"),
            "founded_on": context.get("founded_on"),
            "team_size": context.get("team_size"),
        },
        "idea_embedding": embedding_payload,
        "processing_status": {
            "idea_structure": idea_structure_status,
            "company_search": company_search_status,
            "company_comparison": comparison_status,
        },
        "company_scoring_mode": scoring_mode,
        "company_search_summary": search_summary,
        "similar_companies": similar_companies_payload,
        "trend_snapshot": trend_snapshot,
        "market_news": market_news,
        "patent_search": patent_search,
        "market_tech_analysis": {
            "verified_facts": verified_facts,
            "analytical_hypotheses": hypotheses,
            "limitations": limitations,
        },
        "evaluation_evidence": evaluation_evidence,
        "external_api_status": {
            "naver_trend": ext_status.get("naver_trend", "not_requested"),
            "naver_news": ext_status.get("naver_news", "not_requested"),
            "kipris": ext_status.get("kipris", "not_requested"),
        },
        "sources": sources,
    }
