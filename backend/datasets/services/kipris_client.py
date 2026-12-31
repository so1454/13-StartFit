from datetime import date, timedelta
import logging
import os
import re
import xml.etree.ElementTree as ET

from django.db import transaction
from django.db.models import Q
from django.utils import timezone
import requests

from datasets.models import PatentRecord, PatentSearchCache, PatentSearchCacheItem

logger = logging.getLogger(__name__)

KIPRIS_WORD_SEARCH_URL = (
    "https://plus.kipris.or.kr/kipo-api/kipi/patUtiModInfoSearchSevice/getWordSearch"
)
CACHE_TTL_DAYS = 14


def _clean_text(value: str | None) -> str | None:
    if not isinstance(value, str):
        return None
    stripped = value.strip()
    return stripped or None


def _parse_kipris_date(raw_value: str | None) -> date | None:
    digits = re.sub(r"\D", "", raw_value or "")
    if len(digits) != 8:
        return None
    try:
        return date(int(digits[:4]), int(digits[4:6]), int(digits[6:8]))
    except ValueError:
        return None


def _parse_kipris_xml(xml_text: str) -> tuple[int, list[dict]]:
    root = ET.fromstring(xml_text)
    header = root.find(".//header")
    result_code = _clean_text(header.findtext("resultCode")) if header is not None else None
    success_yn = _clean_text(header.findtext("successYN")) if header is not None else None
    if result_code and result_code != "00":
        msg = _clean_text(header.findtext("resultMsg")) if header is not None else "KIPRIS error"
        raise ValueError(f"KIPRIS error ({result_code}): {msg}")
    if success_yn and success_yn.upper() == "N":
        raise ValueError("KIPRIS returned successYN=N")

    total_text = _clean_text(root.findtext(".//count/totalCount")) or _clean_text(
        root.findtext(".//totalCount")
    )
    items = []
    seen_app_nos = set()
    for node in root.findall(".//items/item"):
        app_no = _clean_text(node.findtext("applicationNumber"))
        title = _clean_text(node.findtext("inventionTitle"))
        if not app_no or not title or app_no in seen_app_nos:
            continue
        seen_app_nos.add(app_no)
        items.append(
            {
                "application_no": app_no[:50],
                "title": title[:300],
                "abstract": _clean_text(node.findtext("astrtCont")) or "",
                "ipc_code": (_clean_text(node.findtext("ipcNumber")) or "")[:50] or None,
                "applicant_name": (_clean_text(node.findtext("applicantName")) or "")[:150] or None,
                "application_date": _parse_kipris_date(node.findtext("applicationDate")),
                "legal_status": (_clean_text(node.findtext("registerStatus")) or "")[:30] or None,
            }
        )

    try:
        total_count = int(total_text) if total_text is not None else len(items)
    except ValueError:
        total_count = len(items)
    total_count = max(total_count, len(items)) if items else max(0, total_count)
    return total_count, items


def _local_patent_fallback(keyword: str, limit: int) -> list[PatentRecord]:
    return list(
        PatentRecord.objects.filter(
            Q(title__icontains=keyword) | Q(abstract__icontains=keyword)
        ).order_by("-application_date", "-pk")[:limit]
    )


def search_patents(
    keyword: str,
    *,
    limit: int = 5,
    timeout: float = 3.5,
    use_cache: bool = True,
) -> dict:
    """Search patents for a single keyword with 14-day DB cache and local fallback."""
    cleaned = re.sub(r"\s+", " ", (keyword or "").strip())[:100]
    if not cleaned:
        return {
            "keyword": "",
            "status": "not_requested",
            "cache_hit": False,
            "match_count": None,
            "patents": [],
        }

    now = timezone.now()
    cached_count = 0
    if use_cache:
        cache = PatentSearchCache.objects.filter(
            query_keyword__iexact=cleaned, expires_at__gt=now
        ).first()
        if cache is not None:
            cached_items = list(
                cache.items.select_related("patent").order_by("rank_order", "pk")
            )
            cached_count = len(cached_items)
            expected_count = min(limit, cache.total_count) if cache.total_count is not None else limit
            if cached_count >= expected_count:
                return {
                    "keyword": cleaned,
                    "status": "cache_hit",
                    "cache_hit": True,
                    "match_count": cache.total_count,
                    "patents": [item.patent for item in cached_items[:limit]],
                }

    api_key = os.getenv("KIPRIS_API_KEY", "").strip()
    if not api_key:
        local = _local_patent_fallback(cleaned, limit)
        if local:
            return {
                "keyword": cleaned,
                "status": "local_fallback",
                "cache_hit": False,
                "match_count": len(local),
                "patents": local,
            }
        return {
            "keyword": cleaned,
            "status": "error",
            "cache_hit": False,
            "match_count": None,
            "patents": [],
        }

    num_of_rows = max(1, min(20, max(limit, cached_count)))
    try:
        resp = requests.get(
            KIPRIS_WORD_SEARCH_URL,
            params={
                "word": cleaned,
                "pageNo": 1,
                "numOfRows": num_of_rows,
                "ServiceKey": api_key,
            },
            timeout=timeout,
        )
        resp.raise_for_status()
        total_count, parsed_items = _parse_kipris_xml(resp.text)
    except requests.Timeout:
        logger.warning("KIPRIS API timed out for keyword=%s", cleaned)
        local = _local_patent_fallback(cleaned, limit)
        if local:
            return {
                "keyword": cleaned,
                "status": "local_fallback",
                "cache_hit": False,
                "match_count": len(local),
                "patents": local,
            }
        return {
            "keyword": cleaned,
            "status": "timeout",
            "cache_hit": False,
            "match_count": None,
            "patents": [],
        }
    except (requests.RequestException, ET.ParseError, ValueError) as exc:
        logger.warning("KIPRIS API failed for keyword=%s: %s", cleaned, type(exc).__name__)
        local = _local_patent_fallback(cleaned, limit)
        if local:
            return {
                "keyword": cleaned,
                "status": "local_fallback",
                "cache_hit": False,
                "match_count": len(local),
                "patents": local,
            }
        return {
            "keyword": cleaned,
            "status": "error",
            "cache_hit": False,
            "match_count": None,
            "patents": [],
        }

    try:
        with transaction.atomic():
            stored_patents = []
            for entry in parsed_items:
                patent, _ = PatentRecord.objects.update_or_create(
                    application_no=entry["application_no"],
                    defaults={
                        "source_name": "KIPRIS_PLUS",
                        "title": entry["title"],
                        "abstract": entry["abstract"],
                        "ipc_code": entry["ipc_code"],
                        "applicant_name": entry["applicant_name"],
                        "application_date": entry["application_date"],
                        "legal_status": entry["legal_status"],
                    },
                )
                stored_patents.append(patent)

            existing_cache = PatentSearchCache.objects.filter(query_keyword__iexact=cleaned).first()
            if existing_cache is not None:
                existing_cache.total_count = total_count
                existing_cache.cached_at = now
                existing_cache.expires_at = now + timedelta(days=CACHE_TTL_DAYS)
                existing_cache.save(update_fields=["total_count", "cached_at", "expires_at"])
                cache = existing_cache
            else:
                cache, _ = PatentSearchCache.objects.update_or_create(
                    query_keyword=cleaned,
                    defaults={
                        "total_count": total_count,
                        "cached_at": now,
                        "expires_at": now + timedelta(days=CACHE_TTL_DAYS),
                    },
                )
            cache.items.all().delete()
            PatentSearchCacheItem.objects.bulk_create(
                [
                    PatentSearchCacheItem(cache=cache, patent=patent, rank_order=rank)
                    for rank, patent in enumerate(stored_patents, start=1)
                ]
            )
    except Exception as exc:
        logger.warning("Failed to persist KIPRIS cache for keyword=%s: %s", cleaned, exc)
        local = _local_patent_fallback(cleaned, limit)
        if local:
            return {
                "keyword": cleaned,
                "status": "local_fallback",
                "cache_hit": False,
                "match_count": len(local),
                "patents": local,
            }
        return {
            "keyword": cleaned,
            "status": "error",
            "cache_hit": False,
            "match_count": None,
            "patents": [],
        }

    return {
        "keyword": cleaned,
        "status": "ok",
        "cache_hit": False,
        "match_count": total_count,
        "patents": stored_patents[:limit],
    }


def search_patents_multi(
    keywords: list[str],
    *,
    limit_per_query: int = 5,
    timeout: float = 3.5,
) -> dict:
    """Query up to 3 patent keywords and return schema-compliant patent_search + status + sources."""
    unique_keywords = list(dict.fromkeys(str(k).strip() for k in (keywords or []) if str(k).strip()))[:3]
    if not unique_keywords:
        return {
            "status": "not_requested",
            "patent_search": {
                "queries": [],
                "total_unique_matches": None,
                "items": [],
            },
            "sources": {},
        }

    queries = []
    statuses = []
    by_app_no: dict[str, dict] = {}
    empty_success_seen = False

    for kw in unique_keywords:
        res = search_patents(kw, limit=limit_per_query, timeout=timeout)
        queries.append(
            {
                "keyword": res["keyword"],
                "status": res["status"],
                "match_count": res["match_count"],
            }
        )
        statuses.append(res["status"])
        if res["status"] in ("ok", "cache_hit", "local_fallback") and res["match_count"] == 0:
            empty_success_seen = True
        for patent in res["patents"]:
            entry = by_app_no.get(patent.application_no)
            if entry is None:
                by_app_no[patent.application_no] = {
                    "patent": patent,
                    "matched_queries": [res["keyword"]],
                }
            elif res["keyword"] not in entry["matched_queries"]:
                entry["matched_queries"].append(res["keyword"])

    # If all successful queries returned 0 and there is a broader backup keyword left?
    # Note: callers already pass up to 3 keywords ordered specific -> general, so all 3 are checked.
    _ = empty_success_seen

    success_statuses = {"ok", "cache_hit", "local_fallback"}
    failure_statuses = {"timeout", "error"}
    succeeded_count = sum(1 for st in statuses if st in success_statuses)
    failed_count = sum(1 for st in statuses if st in failure_statuses)

    if succeeded_count == 0:
        overall_status = "timeout" if all(st == "timeout" for st in statuses) else "error"
        return {
            "status": overall_status,
            "patent_search": {
                "queries": queries,
                "total_unique_matches": None,
                "items": [],
            },
            "sources": {},
        }

    if failed_count > 0:
        overall_status = "partial"
    elif all(st == "cache_hit" for st in statuses):
        overall_status = "cache_hit"
    elif any(st == "local_fallback" for st in statuses):
        overall_status = "local_fallback"
    else:
        overall_status = "ok"

    sources = {}
    items = []
    for entry in by_app_no.values():
        patent = entry["patent"]
        source_ref = f"patent:{patent.pk}"
        sources[source_ref] = {
            "source_name": patent.source_name,
            "source_url": patent.detail_url,
            "collected_at": timezone.localtime(patent.updated_at).isoformat(timespec="seconds"),
        }
        items.append(
            {
                "patent_id": patent.pk,
                "source_ref": source_ref,
                "application_no": patent.application_no,
                "title": patent.title,
                "abstract": _clean_text(patent.abstract),
                "ipc_code": _clean_text(patent.ipc_code),
                "applicant_name": _clean_text(patent.applicant_name),
                "application_date": patent.application_date.isoformat() if patent.application_date else None,
                "legal_status": _clean_text(patent.legal_status),
                "matched_queries": entry["matched_queries"],
            }
        )

    total_unique = len(items)
    return {
        "status": overall_status,
        "patent_search": {
            "queries": queries,
            "total_unique_matches": total_unique,
            "items": items,
        },
        "sources": sources,
    }
