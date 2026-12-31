from ideas.revisions import check_revision, save_derived
from django.db import transaction
from django.shortcuts import get_object_or_404

from analyses.models import AnalysisReport, SimilarCompanyMatch
from analyses.track_b.storage import TrackBConflict, result_current

from .ai_client import (
    ANALYSIS_MODEL,
    DEFAULT_EMBEDDING_MODEL,
    get_text_embedding,
    is_valid_embedding,
)
from .comparator import enrich_company_comparisons
from .handoff import (
    _normalize_missing_fields,
    _normalize_search_queries,
    _normalize_structured_keywords,
    build_track_a_handoff,
)
from .parallel_fetcher import fetch_external_evidence
from .recommender import recommend_similar_companies
from .structurer import structure_idea_version


def _build_idea_embedding_input(idea_version) -> str:
    kw = idea_version.structured_keywords if isinstance(idea_version.structured_keywords, dict) else {}
    parts = [
        f"제목: {idea_version.idea.title}",
        f"문제: {idea_version.problem_statement}",
        f"솔루션: {idea_version.solution_summary}",
        f"목표 고객: {idea_version.target_customer}",
    ]
    if idea_version.core_technology:
        parts.append(f"핵심 기술: {idea_version.core_technology}")
    if idea_version.revenue_model:
        parts.append(f"수익 모델: {idea_version.revenue_model}")
    if kw.get("core_keywords"):
        parts.append("키워드: " + ", ".join(str(x) for x in kw["core_keywords"] if x))
    if kw.get("industry_tags"):
        parts.append("산업 태그: " + ", ".join(str(x) for x in kw["industry_tags"] if x))
    return "\n".join(parts)


def get_reusable_report(idea_version, *, resume=False) -> AnalysisReport | None:
    """Reuse the latest valid Track A output without promoting it to a final report."""
    existing = (
        AnalysisReport.objects.filter(
            idea_version=idea_version,
        )
        .order_by("-created_at", "-pk")
        .first()
    )
    if existing is None or existing.status not in (
        AnalysisReport.Status.TRACK_A_COMPLETED, AnalysisReport.Status.COMPLETED
    ):
        return None
    if existing.track_b_status == AnalysisReport.TrackBStatus.FAILED and not resume:
        return None

    handoff = existing.track_a_handoff if isinstance(existing.track_a_handoff, dict) else {}
    snapshot = handoff.get("idea") if isinstance(handoff.get("idea"), dict) else None

    if any(row.get("similarity_score", 0) < 0.35 for row in handoff.get("similar_companies", [])):
        return None  # Rebuild legacy backfilled candidates rather than passing them to Track B.

    current_kw = _normalize_structured_keywords(idea_version.structured_keywords)
    current_sq = _normalize_search_queries(idea_version.search_queries)

    if snapshot is None or handoff.get("schema_version") != "1.1":
        return None
    for key in ("has_mvp", "has_funding_need"):
        if key not in snapshot or snapshot[key] is not getattr(idea_version, key):
            return None
    if snapshot.get("title") != idea_version.idea.title:
        return None
    if snapshot.get("missing_fields", []) != _normalize_missing_fields(idea_version.missing_fields):
        return None
    if snapshot.get("structured_keywords") != current_kw:
        return None
    if snapshot.get("search_queries") != current_sq:
        return None

    if handoff.get("company_scoring_mode") == "hybrid" and not is_valid_embedding(
        idea_version.embedding_vector
    ):
        return None

    return existing


def final_report_ready(report):
    return bool(report and report.status == AnalysisReport.Status.COMPLETED and result_current(report))


def run_idea_analysis(
    idea_version,
    *,
    force_refresh: bool = False,
    use_live_embedding: bool = True,
    use_external_apis: bool = True,
    use_ai_comparison: bool = True,
    progress=None,
) -> tuple[AnalysisReport, bool]:
    """Run AI-01 (if needed), Track A recommendation, parallel external APIs, AI-03, and handoff."""
    previous_id = idea_version.reports.order_by("-pk").values_list("pk", flat=True).first()
    if not force_refresh:
        existing = get_reusable_report(idea_version, resume=True)
        if existing is not None:
            if existing.status != AnalysisReport.Status.COMPLETED or final_report_ready(existing):
                return existing, True

    if not idea_version.structured_keywords or not idea_version.search_queries:
        structure_idea_version(idea_version, use_ai=use_live_embedding)

    if progress:
        progress("COMPANIES")
    idea_embedding = (
        idea_version.embedding_vector if is_valid_embedding(idea_version.embedding_vector) else None
    )
    if (idea_embedding is None or force_refresh) and use_live_embedding:
        fetched = get_text_embedding(_build_idea_embedding_input(idea_version))
        if is_valid_embedding(fetched):
            idea_embedding = fetched
            idea_version.embedding_vector = fetched
            save_derived(idea_version, ["embedding_vector"])

    recommendation_result = recommend_similar_companies(
        idea_version,
        idea_embedding=idea_embedding,
    )

    if progress:
        progress("MARKET")
    external_evidence = fetch_external_evidence(idea_version) if use_external_apis else None
    comparison_status = enrich_company_comparisons(
        idea_version,
        recommendation_result.matches,
        use_ai=use_ai_comparison,
    )

    handoff = build_track_a_handoff(
        idea_version,
        recommendation_result,
        idea_embedding=idea_embedding,
        external_evidence=external_evidence,
        company_comparison_status=comparison_status,
    )

    is_fallback = recommendation_result.scoring_mode != "hybrid"
    if recommendation_result.scoring_mode == "hybrid":
        model_used = (
            f"{DEFAULT_EMBEDDING_MODEL}+{ANALYSIS_MODEL}"
            if comparison_status == "ok"
            else DEFAULT_EMBEDDING_MODEL
        )
    elif recommendation_result.scoring_mode == "tfidf_fallback":
        model_used = "tfidf_fallback"
    else:
        model_used = ""

    data_sources_used = ["한국산업은행 KDB 넥스트라운드 CSV", "yc-oss/api"]
    ext_status = handoff["external_api_status"]
    if ext_status.get("naver_trend") == "ok" or ext_status.get("naver_news") == "ok":
        data_sources_used.append("NAVER API HUB")
    if ext_status.get("kipris") in {"ok", "cache_hit", "local_fallback", "partial"}:
        data_sources_used.append("KIPRIS Plus")

    match_count = len(recommendation_result.matches)
    executive_summary = (
        f"'{idea_version.idea.title}' v{idea_version.version_no}에 대해 "
        f"기업 데이터셋 {recommendation_result.scored_count}건을 비교해 유사 기업 {match_count}건을 선정했습니다."
    )

    with transaction.atomic():
        current = get_object_or_404(type(idea_version).objects.select_for_update(), pk=idea_version.pk)
        check_revision(current, idea_version.revision)
        # Two callers may finish external requests together. Only one may insert a new snapshot.
        if current.reports.order_by("-pk").values_list("pk", flat=True).first() != previous_id:
            raise TrackBConflict("같은 버전의 분석 결과가 갱신됐어요. 최신 보고서를 확인해주세요.")
        report = AnalysisReport.objects.create(
            idea_version=idea_version,
            status=AnalysisReport.Status.TRACK_A_COMPLETED,
            overall_score=None,
            score_breakdown={},
            executive_summary=executive_summary,
            market_tech_analysis={**handoff["market_tech_analysis"],
                                  "related_examples": recommendation_result.references},
            evaluation_rationale=[],
            trend_snapshot=handoff["trend_snapshot"],
            external_api_status=ext_status,
            roadmap_summary=[],
            data_sources_used=data_sources_used,
            analysis_limitations=" ".join(handoff["market_tech_analysis"]["limitations"]),
            track_a_handoff=handoff,
            ai_model_used=model_used,
            is_fallback=is_fallback,
        )

        SimilarCompanyMatch.objects.bulk_create(
            [
                SimilarCompanyMatch(
                    report=report,
                    company=cand.company,
                    similarity_score=cand.similarity_score,
                    axis_scores=cand.axis_scores,
                    score_breakdown=cand.score_breakdown,
                    case_category=cand.case_category,
                    recommendation_reason=cand.recommendation_reason,
                    fact_summary_json=cand.fact_summary_json,
                    comparison_json=cand.comparison_json,
                    hypothesis_json=cand.hypothesis_json,
                    rank_order=cand.rank_order,
                )
                for cand in recommendation_result.matches
            ]
        )

    return report, False
