from concurrent.futures import ThreadPoolExecutor
import logging

from datasets.services.kipris_client import search_patents_multi
from datasets.services.naver_hub_client import fetch_naver_news, fetch_naver_trend

from .market import market_queries, news_queries, select_news

logger = logging.getLogger(__name__)


def _derive_queries(idea_version) -> tuple[list[str], list[str], list[str]]:
    sq = idea_version.search_queries if isinstance(idea_version.search_queries, dict) else {}
    kw = idea_version.structured_keywords if isinstance(idea_version.structured_keywords, dict) else {}

    core_keywords = [str(k).strip() for k in kw.get("core_keywords", []) if str(k).strip()]
    trend_queries = [str(k).strip() for k in sq.get("trend_queries", []) if str(k).strip()][:3]
    if not trend_queries:
        trend_queries = core_keywords[:3] or [idea_version.idea.title[:20]]

    patent_queries = [str(k).strip() for k in sq.get("patent_queries", []) if str(k).strip()][:3]
    if not patent_queries:
        fallback_tech = (idea_version.core_technology or "").strip()
        if fallback_tech:
            patent_queries = [fallback_tech[:30]]
        else:
            patent_queries = core_keywords[:2] or [idea_version.idea.title[:20]]

    trend_queries = market_queries(core_keywords, trend_queries)
    return trend_queries, patent_queries, news_queries(trend_queries)


def fetch_external_evidence(idea_version, *, timeout: float = 3.5) -> dict:
    """Fetch NAVER Trend, NAVER News, and KIPRIS patents concurrently with fault isolation."""
    trend_queries, patent_queries, news_query = _derive_queries(idea_version)

    trend_res = {"status": "error", "trend_snapshot": None, "sources": {}}
    news_res = {"status": "error", "items": [], "sources": {}}

    with ThreadPoolExecutor(max_workers=3) as executor:
        trend_future = executor.submit(fetch_naver_trend, trend_queries, timeout=timeout)
        news_futures = [executor.submit(fetch_naver_news, q, display=15, timeout=timeout) for q in news_query]

        # Execute KIPRIS DB-backed search on the main thread concurrently with NAVER HTTP calls
        try:
            patent_res = search_patents_multi(patent_queries, limit_per_query=5, timeout=timeout)
        except Exception as exc:
            logger.warning("KIPRIS multi-search raised unexpectedly: %s", exc)
            patent_res = {
                "status": "error",
                "patent_search": {"queries": [], "total_unique_matches": None, "items": []},
                "sources": {},
            }

        try:
            trend_res = trend_future.result()
        except Exception as exc:
            logger.warning("NAVER trend worker raised unexpectedly: %s", exc)

        news_results = []
        for future in news_futures:
            try:
                news_results.append(future.result())
            except Exception as exc:
                logger.warning("NAVER news worker failed: %s", type(exc).__name__)
                news_results.append({"status": "error"})
        news_res = select_news(news_results, trend_queries)

    merged_sources = {}
    merged_sources.update(trend_res.get("sources") or {})
    merged_sources.update(news_res.get("sources") or {})
    merged_sources.update(patent_res.get("sources") or {})

    return {
        "external_api_status": {
            "naver_trend": trend_res.get("status", "error"),
            "naver_news": news_res.get("status", "error"),
            "kipris": patent_res.get("status", "error"),
        },
        "trend_snapshot": trend_res.get("trend_snapshot"),
        "market_news": news_res.get("items") or [],
        "patent_search": patent_res.get("patent_search")
        or {"queries": [], "total_unique_matches": None, "items": []},
        "sources": merged_sources,
    }
