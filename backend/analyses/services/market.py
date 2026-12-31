"""Select market search phrases and keep only traceable, relevant news."""
import re
from difflib import SequenceMatcher

from datasets.services.naver_hub_client import search_terms


def _specific(phrase):
    return [t for t in search_terms(phrase) if t not in {"동네", "할인", "예약", "마감", "ai"}]


def _usable(phrase):
    return isinstance(phrase, str) and (_specific(phrase) or len(set(search_terms(phrase))) >= 2)


def market_queries(core, proposed):
    # A phrase like '마감 할인' is useful even when '할인' alone is too broad.
    core = list(dict.fromkeys(s.strip() for s in core if _usable(s)))
    anchors = {word for s in core for word in search_terms(s)}
    specific = [
        s.strip() for s in proposed if _usable(s)
        and (not anchors or anchors.intersection(search_terms(s)))
    ]
    return list(dict.fromkeys(specific[:1] + core + specific[1:]))[:3]


def news_queries(phrases):
    if not phrases:
        return []
    primary, *rest = phrases
    pairs = [f"{other} {primary}" for other in rest if other not in primary and primary not in other]
    return list(dict.fromkeys(pairs + [primary]))[:2]


def _compact(value):
    return re.sub(r"[^a-z0-9가-힣]", "", value.casefold())


def select_news(results, phrases):
    valid = [r for r in results if r["status"] == "ok"]
    if not valid:
        return {"status": results[0]["status"] if results else "not_requested", "items": [], "sources": {}}
    terms = set(word for phrase in phrases for word in search_terms(phrase))
    specific = {word for phrase in phrases for word in _specific(phrase)}
    compounds = {_compact(phrase) for phrase in phrases if len(set(search_terms(phrase))) >= 2}
    candidates = []
    for result in valid:
        for item in result["items"]:
            source = result["sources"].get(item["source_ref"])
            if not source or not source.get("source_url"):
                continue
            title = _compact(item["title"])
            body = title + " " + _compact(item.get("summary") or "")
            original = (item["title"] + " " + (item.get("summary") or "")).casefold()
            hits = {word for word in terms if word in body and (
                not word.isascii() or re.search(rf"(?<![a-z0-9]){word}(?![a-z0-9])", original)
            )}
            # Generic modifiers in separate sentences do not establish relevance.
            if specific and not hits.intersection(specific):
                continue
            if len(hits) >= 2 and len(hits & specific) < 2 and not any(p in body for p in compounds):
                continue
            in_title = sum(word in title for word in hits)
            if in_title and len(hits) >= min(2, len(terms)):
                candidates.append((2 * in_title + len(hits), title, item, source))

    items, sources, titles, links = [], {}, [], set()
    for _, title, item, source in sorted(candidates, key=lambda row: -row[0]):
        url = source["source_url"].split("#")[0]
        if url in links or any(SequenceMatcher(None, title, t).ratio() >= .86 for t in titles):
            continue
        ref = f"news:naver-{len(items) + 1}"
        items.append({**item, "source_ref": ref})
        sources[ref] = source
        titles.append(title)
        links.add(url)
        if len(items) == 5:
            break
    return {"status": "ok", "items": items, "sources": sources}
