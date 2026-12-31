"""Source-bound patent review tasks. No search, AI, or database writes."""
from collections import defaultdict
from copy import deepcopy
from hashlib import sha256
import json

from .contracts import IDENTITY, require, validate_handoff, validate_reviews
from .recommendations import _task, _validate_risks, order_tasks

PATENT_PLAN_VERSION = "patent-tasks-0.1"
PATENT_TASK_LIMIT = 5
PATENT_FIELDS = (
    "patent_id", "source_ref", "application_no", "title", "abstract", "ipc_code",
    "applicant_name", "application_date", "legal_status",
)


def _digest(value):
    return sha256(json.dumps(value, ensure_ascii=False, sort_keys=True,
                             separators=(",", ":"), allow_nan=False).encode("utf-8")).hexdigest()


def patent_records(handoff):
    """Read identity fields only; report text and source metadata remain historical."""
    from datasets.models import PatentRecord
    ids = {p["patent_id"] for p in handoff["patent_search"]["items"]}
    return list(PatentRecord.objects.filter(pk__in=ids).values("id", "source_name", "application_no"))


def _identity_maps(handoff, records):
    require(isinstance(records, list), "PATENT_RECORDS")
    by_id = {}
    for row in records:
        require(isinstance(row, dict) and type(row.get("id")) is int and row["id"] > 0
                and row["id"] not in by_id and type(row.get("application_no")) is str
                and type(row.get("source_name")) is str, "PATENT_RECORDS")
        by_id[row["id"]] = row
    grouped, id_numbers = defaultdict(list), defaultdict(set)
    for item in handoff["patent_search"]["items"]:
        grouped[item["application_no"]].append(item)
        id_numbers[item["patent_id"]].add(item["application_no"])
    return by_id, grouped, id_numbers


def _link_status(items, by_id, id_numbers, source):
    first = items[0]
    signatures = {_digest({k: p[k] for k in PATENT_FIELDS}) for p in items}
    record = by_id.get(first["patent_id"])
    if len(signatures) != 1 or len(id_numbers[first["patent_id"]]) != 1:
        return "SOURCE_CONFLICT", "동일 출원번호·특허 ID의 전달 내용이 서로 달라 원본 확인이 필요해요."
    if record is None:
        return "MISSING_RECORD", "전달된 특허 레코드를 찾지 못해 원본 확인이 필요해요."
    if (record["application_no"] != first["application_no"] or record["source_name"] != "KIPRIS_PLUS"
            or source["source_name"] != record["source_name"]):
        return "IDENTITY_MISMATCH", "특허 ID·출원번호·출처가 일치하지 않아 연결을 보류했어요."
    return "LINKED", None


def bind_reviews_to_patents(handoff, reviews, records):
    """A grounded quote alone cannot confirm a source whose identity is unresolved."""
    normalized = validate_reviews(handoff, reviews)
    by_id, grouped, id_numbers = _identity_maps(handoff, records)
    for number, review in normalized.items():
        items = grouped[number]
        link, _ = _link_status(items, by_id, id_numbers, handoff["sources"][items[0]["source_ref"]])
        if link != "LINKED":
            review["status"] = "UNREVIEWED"
    return {"items": [normalized[key] for key in sorted(normalized)]}


def build_patent_plan(handoff, result, records):
    validate_handoff(handoff)
    assessments = _validate_risks(result)
    require(all(type(result.get(k)) is int and result[k] == handoff[k] for k in IDENTITY), "PATENT_PLAN_VERSION")
    bound = bind_reviews_to_patents(handoff, result.get("patent_relevance"), records)
    reviews = {item["application_no"]: item for item in bound["items"]}
    by_id, grouped, id_numbers = _identity_maps(handoff, records)
    risk = next(r for r in assessments if r["risk_type"] == "TECH_DIFF_REVIEW")
    checks, candidates = [], []
    for number, items in sorted(grouped.items()):
        first = items[0]
        snapshot = {k: deepcopy(first[k]) for k in PATENT_FIELDS}
        snapshot["source"] = deepcopy(handoff["sources"][first["source_ref"]])
        snapshot["matched_queries"] = sorted({q for item in items for q in item["matched_queries"]})
        review = reviews.get(number, {
            "application_no": number, "status": "UNREVIEWED", "core_function": "",
            "evidence_quote": "", "comparison_basis": "", "source_refs": [],
        })
        link, reason = _link_status(items, by_id, id_numbers, snapshot["source"])
        check = {
            "application_no": number, "source_patent_id": first["patent_id"],
            "patent_id": first["patent_id"] if link == "LINKED" else None,
            "linkage_status": link, "review_status": review["status"],
            "source_refs": sorted({p["source_ref"] for p in items}),
            "patent_snapshot": snapshot, "review": deepcopy(review),
            "reason": reason, "task_status": "NEEDS_SOURCE_CONFIRMATION" if link != "LINKED" else "NOT_RELATED",
        }
        checks.append(check)
        if link != "LINKED" or review["status"] == "NOT_RELATED":
            continue
        related = review["status"] == "CONFIRMED_RELATED"
        confirmed = related and risk["status"] == "CONFIRMED_GAP"
        key = "patent:" + sha256(number.encode("utf-8")).hexdigest()
        title = ("참고 특허 기능 비교: " if related else "특허 관련성 확인: ") + first["title"]
        description = (
            "확인된 대응 기능을 원문과 비교하고, 구현 차이와 추가 시험으로 확인할 범위를 기록해요."
            if related else
            "검색으로 찾은 후보예요. 원문에서 우리 핵심 기능에 대응하는 부분이 있는지 확인하고 관련 여부·근거를 기록해요."
        )
        reason = (review["comparison_basis"] if related else
                  "이 버전의 기술 검색 결과에 포함됐지만 핵심 기능 관련성은 아직 확인하지 않았어요.")
        task = _task(
            key, "PATENT_REVIEW", title[:250], description, reason,
            ["출원번호·원문·확인 범위 기록", "대응 기능과 원문 인용·비교 근거 기록", "추가 검증할 구현 차이·남은 한계 기록"],
            risk_type="TECH_DIFF_REVIEW" if confirmed else None, related=["TECH_DIFF_REVIEW"],
            severity=risk["severity"] if confirmed else None,
        )
        task.update(patent_id=first["patent_id"], patent_snapshot=snapshot,
                    patent_review=deepcopy(review), patent_review_status=review["status"],
                    patent_evidence_fingerprint=_digest({
                        "patent": {k: snapshot[k] for k in PATENT_FIELDS}, "review": review,
                    }))
        check["task_status"] = "DEFERRED"
        candidates.append((0 if related else 1, number, task, check))
    candidates.sort(key=lambda row: (row[0], row[1]))
    selected = candidates[:PATENT_TASK_LIMIT]
    resources, tasks = [], []
    for _, number, task, check in selected:
        check["task_status"] = "CREATED"
        resources.append({
            "patent_id": task["patent_id"], "application_no": number, "task_key": task["task_key"],
            "review_status": task["patent_review_status"], "risk_type": task["risk_type"],
            "match_reason": task["match_reason"], "patent_snapshot": deepcopy(task["patent_snapshot"]),
            "review": deepcopy(task["patent_review"]),
            "patent_evidence_fingerprint": task["patent_evidence_fingerprint"],
        })
        tasks.append(task)
    search = handoff["patent_search"]
    lookup = handoff["external_api_status"]["kipris"]
    full_lookup = (lookup in {"ok", "cache_hit"} and bool(search["queries"])
                   and all(q["status"] in {"ok", "cache_hit"} for q in search["queries"])
                   and search["total_unique_matches"] == len(grouped))
    if lookup == "not_requested":
        coverage = "NOT_REQUESTED"
    elif lookup in {"timeout", "error"} and not grouped:
        coverage = "UNAVAILABLE"
    elif full_lookup and all(c["linkage_status"] == "LINKED" for c in checks):
        coverage = "COMPLETE"
    else:
        coverage = "PARTIAL"
    reviewed = sum(c["review_status"] != "UNREVIEWED" for c in checks)
    return {
        "patent_plan_version": PATENT_PLAN_VERSION, "patent_checks": checks,
        "patent_recommendations": resources, "tasks": tasks,
        "patent_review_summary": {
            "lookup_status": lookup, "source_coverage_status": coverage,
            "search_unique_count": search["total_unique_matches"], "delivered_unique_count": len(grouped),
            "reviewed_unique_count": reviewed,
            "related_unique_count": sum(c["review_status"] == "CONFIRMED_RELATED" for c in checks),
            "linked_unique_count": sum(c["linkage_status"] == "LINKED" for c in checks),
            "task_count": len(tasks), "deferred_task_count": len(candidates) - len(tasks),
            "relevance_review_status": (
                "COMPLETE" if coverage == "COMPLETE" and reviewed == len(grouped)
                else "PARTIAL" if reviewed else "NOT_STARTED"
            ),
        },
    }


def attach_patent_tasks(result, handoff, records, *, now):
    plan = build_patent_plan(handoff, result, records)
    combined = deepcopy(result)
    tasks = combined["recommendations"]
    summary = plan["patent_review_summary"]
    if plan["tasks"]:
        if summary["source_coverage_status"] == "COMPLETE" and summary["deferred_task_count"] == 0:
            tasks = [t for t in tasks if t["task_key"] != "patent-comparison"]
        else:
            for task in tasks:
                if task["task_key"] == "patent-comparison":
                    task.update(
                        title="특허 검색 범위·남은 근거 확인",
                        description="조회 실패·부분 전달·원본 연결 보류 또는 아직 과제로 다루지 않은 특허를 확인해요.",
                        completion_conditions=["검색어·조회 상태·확인 범위 기록", "미전달·연결 보류·남은 특허 근거 확인"],
                    )
    combined.update({k: v for k, v in plan.items() if k != "tasks"})
    combined["recommendations"] = order_tasks(tasks + plan["tasks"], now.date())
    combined["component_status"]["patent_recommendations"] = "COMPLETED"
    combined["recommendation_fingerprint"] = _digest({
        "resources": result["recommendation_fingerprint"], "patent_plan": plan,
        "tasks": combined["recommendations"],
    })
    combined["analysis_limitations"] = list(dict.fromkeys(combined["analysis_limitations"] + [
        "검색 후보의 관련성은 미확인으로 유지해요. 참고 특허의 기능 비교와 권리 범위 판단은 구별해요.",
        "특허 원문·조회 범위·법적 상태는 분석 당시의 스냅샷이며 최신 확인이 필요해요.",
    ]))
    return combined
