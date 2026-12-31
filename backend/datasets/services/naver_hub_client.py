from datetime import timedelta
from email.utils import parsedate_to_datetime
import html
import logging
import os
import re

import requests
from django.utils import timezone

logger = logging.getLogger(__name__)

NAVER_TREND_URL = "https://naverapihub.apigw.ntruss.com/search-trend/v1/search"
NAVER_NEWS_URL = "https://naverapihub.apigw.ntruss.com/search/v1/news"
TREND_NOTE = "절대 검색량이 아닌 기간 내 최댓값=100 기준 상대 검색 관심도 지수"


def _naver_headers():
    client_id = os.getenv("NAVER_CLIENT_ID", "").strip()
    client_secret = os.getenv("NAVER_CLIENT_SECRET", "").strip()
    if not client_id or not client_secret:
        return None
    return {
        "X-NCP-APIGW-API-KEY-ID": client_id,
        "X-NCP-APIGW-API-KEY": client_secret,
    }


def _strip_html(value: str | None) -> str:
    if not isinstance(value, str):
        return ""
    unescaped = html.unescape(value)
    return re.sub(r"<[^>]+>", "", unescaped).strip()


def _sanitize_http_url(url: str | None) -> str | None:
    if not isinstance(url, str):
        return None
    cleaned = url.strip()
    if re.match(r"^https?://[^/\s?#]+\S*$", cleaned):
        return cleaned
    return None


def _parse_pub_date(pub_date: str | None) -> str | None:
    if not isinstance(pub_date, str) or not pub_date.strip():
        return None
    try:
        return parsedate_to_datetime(pub_date.strip()).date().isoformat()
    except (TypeError, ValueError):
        return None


BROAD_TERMS = set("지역 상점 고객 서비스 플랫폼 시스템 기술 기반 시장 산업 트렌드 동향 관련 솔루션 관리 지원 개발 사업 온라인 모바일 사용자 앱 데이터 정보".split())


def search_terms(phrase):
    return [t for t in re.findall(r"[a-z0-9가-힣]+", phrase.casefold())
            if (len(t) >= 2 or t in {"빵", "약", "책", "차"}) and t not in BROAD_TERMS]


def _relax_trend_keywords(keywords: list[str]) -> list[str]:
    # Do not broaden an empty result to generic single words.
    return list(dict.fromkeys(t for phrase in keywords for t in search_terms(phrase)
                              if len(t) >= 2 and t not in {"할인", "예약", "마감", "ai"}))[:4]


def _query_naver_trend_raw(headers: dict, keywords: list[str], start_str: str, end_str: str, timeout: float):
    payload = {
        "startDate": start_str,
        "endDate": end_str,
        "timeUnit": "month",
        "keywordGroups": [
            {
                "groupName": keywords[0][:20],
                "keywords": keywords,
            }
        ],
    }
    resp = requests.post(NAVER_TREND_URL, headers=headers, json=payload, timeout=timeout)
    resp.raise_for_status()
    body = resp.json()
    results = body.get("results") or []
    raw_data = results[0].get("data", []) if results and isinstance(results[0], dict) else []
    series = []
    for point in raw_data:
        if not isinstance(point, dict):
            continue
        period = str(point.get("period", "")).strip()
        try:
            ratio = round(max(0.0, min(100.0, float(point.get("ratio", 0)))), 2)
        except (TypeError, ValueError):
            continue
        if re.match(r"^\d{4}-\d{2}-\d{2}$", period):
            series.append({"period": period, "ratio": ratio})
    return series


def fetch_naver_trend(keywords: list[str], *, months: int = 3, timeout: float = 3.5) -> dict:
    """Query NAVER API HUB Search Trend with query relaxation and return schema-ready trend_snapshot."""
    cleaned = list(dict.fromkeys(str(k).strip() for k in (keywords or []) if str(k).strip()))[:3]
    if not cleaned:
        return {"status": "not_requested", "trend_snapshot": None, "sources": {}}

    headers = _naver_headers()
    if headers is None:
        return {"status": "error", "trend_snapshot": None, "sources": {}}

    end_dt = timezone.localdate()
    months_clamped = max(1, int(months))
    month_index = (end_dt.year * 12 + (end_dt.month - 1)) - (months_clamped - 1)
    start_year, start_month_zero = divmod(month_index, 12)
    start_dt = end_dt.replace(year=start_year, month=start_month_zero + 1, day=1)
    start_str = start_dt.isoformat()
    end_str = end_dt.isoformat()

    active_keywords = cleaned
    try:
        series = _query_naver_trend_raw(headers, active_keywords, start_str, end_str, timeout)
        if not series:
            relaxed = _relax_trend_keywords(cleaned)
            if relaxed and relaxed != cleaned:
                active_keywords = relaxed
                series = _query_naver_trend_raw(headers, active_keywords, start_str, end_str, timeout)
    except requests.Timeout:
        logger.warning("NAVER trend API timed out.")
        return {"status": "timeout", "trend_snapshot": None, "sources": {}}
    except (requests.RequestException, ValueError) as exc:
        logger.warning("NAVER trend API error: %s", exc)
        return {"status": "error", "trend_snapshot": None, "sources": {}}

    if not series:
        return {"status": "error", "trend_snapshot": None, "sources": {}}

    now_iso = timezone.localtime(timezone.now()).isoformat(timespec="seconds")
    source_ref = "trend:naver-datalab"
    return {
        "status": "ok",
        "trend_snapshot": {
            "source": "NAVER_DATALAB",
            "source_ref": source_ref,
            "note": TREND_NOTE,
            "keywords": active_keywords,
            "start_date": start_str,
            "end_date": end_str,
            "time_unit": "month",
            "series": series,
        },
        "sources": {
            source_ref: {
                "source_name": "NAVER_DATALAB",
                "source_url": "https://api.ncloud-docs.com/docs/naver-api-hub-search-trend",
                "collected_at": now_iso,
            }
        },
    }


def fetch_naver_news(query: str, *, display: int = 5, timeout: float = 3.5) -> dict:
    """Query NAVER API HUB News Search and return normalized news items + sources."""
    cleaned_query = (query or "").strip()
    if not cleaned_query:
        return {"status": "not_requested", "items": [], "sources": {}}

    headers = _naver_headers()
    if headers is None:
        return {"status": "error", "items": [], "sources": {}}

    try:
        resp = requests.get(
            NAVER_NEWS_URL,
            headers=headers,
            params={"query": cleaned_query, "display": max(1, min(20, display)), "format": "json"},
            timeout=timeout,
        )
        resp.raise_for_status()
        body = resp.json()
    except requests.Timeout:
        logger.warning("NAVER news API timed out.")
        return {"status": "timeout", "items": [], "sources": {}}
    except (requests.RequestException, ValueError) as exc:
        logger.warning("NAVER news API error: %s", exc)
        return {"status": "error", "items": [], "sources": {}}

    now_iso = timezone.localtime(timezone.now()).isoformat(timespec="seconds")
    items = []
    sources = {}
    for idx, raw_item in enumerate(body.get("items") or [], start=1):
        if not isinstance(raw_item, dict):
            continue
        title = _strip_html(raw_item.get("title"))
        if not title:
            continue
        summary = _strip_html(raw_item.get("description")) or None
        published_at = _parse_pub_date(raw_item.get("pubDate"))
        link = _sanitize_http_url(raw_item.get("originallink")) or _sanitize_http_url(raw_item.get("link"))
        source_ref = f"news:naver-{idx}"
        items.append(
            {
                "source_ref": source_ref,
                "title": title,
                "summary": summary,
                "published_at": published_at,
            }
        )
        sources[source_ref] = {
            "source_name": "NAVER_NEWS",
            "source_url": link,
            "collected_at": now_iso,
        }

    return {"status": "ok", "items": items, "sources": sources}
