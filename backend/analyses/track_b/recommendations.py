"""Risk-to-resource plans only; no report/FK persistence or completion endpoint."""
from copy import deepcopy
from hashlib import sha256
import json

from .contracts import IDENTITY, require, json_safe
from .programs import (
    aware_time, check_program, parse_day,
    validate_applicant, validate_program, vector_similarity,
)
from .risks import TITLES
from .condition_reader import read_program_conditions
from .program_discovery import (
    PROGRAM_DISCOVERY_VERSION, INSTITUTION_RECRUITMENT, condition_summary,
    discovery_text_scores, discovery_score,
)

CATEGORY_RISKS = {
    "FUNDING": {"FUNDING_GAP"}, "RND": {"TECH_VALIDATION_GAP"},
    "PROTOTYPE": {"TECH_VALIDATION_GAP"}, "MENTORING": {"MARKET_VALIDATION_GAP"}, "GLOBAL": set(),
}
TEMPLATES = {
    "FUNDING_GAP": (
        "funding-budget", "BENCHMARK_TASK", "다음 준비의 비용·예산표 정리",
        "같은 준비 목표·기간·원화 기준으로 필요한 비용, 사용할 예산과 조정 가능한 지출을 정리해요.",
        ["준비 목표·기간·용도 명시", "비용·예산 또는 미확인 상태 기록", "필수 지출과 조정 가능한 지출 구분"],
    ),
    "TECH_VALIDATION_GAP": (
        "technical-validation", "BENCHMARK_TASK", "남은 핵심 기능·사용 조건 검증",
        "이미 확인한 시험은 재사용하고, 남은 핵심 기능·사용 조건의 자료·성공 기준·시험 방법과 결과를 기록해요.",
        ["남은 기능·사용 조건과 자료 출처 명시", "사전 성공 기준·방법 정리", "결과와 남은 한계 기록"],
    ),
    "COMPETITION_OVERLAP": (
        "competition-comparison", "BENCHMARK_TASK", "유사 기업과의 고객·문제·핵심 기능 비교",
        "전달된 기업 자료에서 공통점과 차이를 비교하고 직접 검증할 차별화 가설을 정리해요. 중단 사유는 확인된 출처만 사용해요.",
        ["비교 기업·출처 명시", "고객·문제·기능의 공통점과 차이 기록", "검증할 가설과 확인 방법 구분"],
    ),
    "TECH_DIFF_REVIEW": (
        "patent-comparison", "PATENT_REVIEW", "관련 특허의 원문·핵심 기능 대조",
        "출처가 있는 특허의 대응 기능·처리 방식·목적과 구현 차이를 정리해요. 관련성 검토와 법적 침해 판단은 구별해요.",
        ["원문·출원번호와 확인 범위 기록", "대응 기능·차이·검토 근거 정리", "미검토·추가 확인 사항 표시"],
    ),
    "MARKET_VALIDATION_GAP": (
        "customer-validation", "MARKET_VALIDATION", "목표 고객의 문제·수요·가격 가정 확인",
        "첫 고객군과 접근 방법을 정하고 현재 단계의 핵심 가정을 인터뷰·파일럿·사용 반응으로 확인해요. 이미 받은 반응은 재사용해요.",
        ["고객군·문제·접근 경로 명시", "확인할 가정·방법·성공 기준 정리", "반응·결과·한계와 필요한 가격 검증 기록"],
    ),
}
SEVERITY = {"HIGH": 0, "MEDIUM": 1, "LOW": 2, None: 3}
RESPONSE_GROUP = {"FUNDING_GAP": "funding", "TECH_VALIDATION_GAP": "technical_validation", "MARKET_VALIDATION_GAP": "market_validation"}


def _validate_risks(result):
    require(isinstance(result, dict), "RISK_RESULT")
    json_safe(result)
    for key in IDENTITY:
        require(type(result.get(key)) is int and result[key] > 0, "RISK_IDENTITY")
    require(isinstance(result.get("component_status"), dict) and
            result["component_status"].get("risk_diagnosis") == "COMPLETED", "RISK_PHASE")
    risks = result.get("risk_assessments")
    require(isinstance(risks, list) and len(risks) == 5, "RISK_ASSESSMENTS")
    seen = set()
    for item in risks:
        require(isinstance(item, dict) and type(item.get("risk_type")) is str and item["risk_type"] in TITLES and item["risk_type"] not in seen, "RISK_TYPE")
        seen.add(item["risk_type"])
        require(type(item.get("status")) is str and item["status"] in {"CONFIRMED_GAP", "NEEDS_REVIEW", "NO_GAP_FOUND"}, "RISK_STATUS")
        severity = item.get("severity")
        require((item["status"] == "CONFIRMED_GAP" and type(severity) is str and severity in {"HIGH", "MEDIUM", "LOW"})
                or (item["status"] != "CONFIRMED_GAP" and severity is None), "RISK_SEVERITY")
        require(type(item.get("evidence_fact")) is str, "RISK_EVIDENCE")
    return risks


def _blocked(result, code):
    group = RESPONSE_GROUP.get(code)
    item = result.get("input_snapshot", {}).get("responses", {}).get(f"{group}.blocking_next_step", {})
    return item.get("value") if item.get("answer_status") == "ANSWERED" and type(item.get("value")) is bool else None


def _task(key, action_type, title, description, reason, conditions, *, risk_type=None, related=(),
          severity=None, blocked=None, program_id=None, score=None, deadline=None, prerequisites=()):
    return {
        "task_key": key, "action_type": action_type, "title": title, "description": description,
        "match_reason": reason, "completion_conditions": list(conditions), "risk_type": risk_type,
        "related_risk_types": sorted(set(related)), "severity": severity, "blocks_next_step": blocked,
        "support_program_id": program_id, "patent_id": None, "relevance_score": score,
        "official_deadline": deadline, "prerequisites": list(prerequisites),
        "is_completed": False, "completed_at": None,
    }


def order_tasks(tasks, today):
    """Merge identical work, then stable topological order and policy priority."""
    merged = {}
    for incoming in tasks:
        task = deepcopy(incoming)
        key = task["task_key"]
        if key in merged:
            prior = merged[key]
            require(prior["action_type"] == task["action_type"] and prior["support_program_id"] == task["support_program_id"]
                    and prior["patent_id"] == task["patent_id"],
                    "TASK_CONFLICT")
            prior["related_risk_types"] = sorted(set(prior["related_risk_types"]) | set(task["related_risk_types"]))
            prior["prerequisites"] = sorted(set(prior["prerequisites"]) | set(task["prerequisites"]))
            prior["completion_conditions"] = list(dict.fromkeys(prior["completion_conditions"] + task["completion_conditions"]))
            if task["match_reason"] not in prior["match_reason"]:
                prior["match_reason"] += " " + task["match_reason"]
            if SEVERITY[task["severity"]] < SEVERITY[prior["severity"]]:
                for name in ("severity", "risk_type"):
                    prior[name] = task[name]
            if task["blocks_next_step"] is True:
                prior["blocks_next_step"] = True
        else:
            merged[key] = task
    for key, task in merged.items():
        require(all(parent in merged and parent != key for parent in task["prerequisites"]), "TASK_PREREQUISITE")

    def priority(task):
        deadline = parse_day(task["official_deadline"])
        days = (deadline - today).days if deadline else None
        urgent = days is not None and 0 <= days < 7
        return (
            0 if task["blocks_next_step"] is True else 1,
            0 if urgent else 1, days if urgent else 0,
            SEVERITY[task["severity"]], task["risk_type"] or "", task["task_key"],
        )
    ordered, done = [], set()
    while len(done) < len(merged):
        available = [t for key, t in merged.items() if key not in done and set(t["prerequisites"]) <= done]
        require(bool(available), "TASK_CYCLE")
        task = min(available, key=priority)
        done.add(task["task_key"])
        task["priority_rank"] = len(ordered) + 1
        ordered.append(task)
    return ordered


def build_recommendations(risk_result, applicant_snapshot, programs, *, programs_requested,
                          idea_text, condition_reviews=None, idea_embedding=None, now=None, limit=5):
    """Caller supplies a policy-respecting resource choice and trusted reviewed conditions."""
    risks = _validate_risks(risk_result)
    identity = {key: risk_result[key] for key in IDENTITY}
    facts = validate_applicant(applicant_snapshot, identity)
    require(type(programs_requested) is bool and type(idea_text) is str, "RECOMMENDATION_INPUT")
    require(type(limit) is int and 1 <= limit <= 100 and isinstance(programs, list), "RECOMMENDATION_LIMIT")
    auto_read = condition_reviews is None
    parsing = {}
    condition_reviews = {} if condition_reviews is None else condition_reviews
    require(isinstance(condition_reviews, dict) and all(type(key) is int and key > 0 for key in condition_reviews), "CONDITION_REVIEWS")
    stamp = aware_time(now)
    checks, ranked, unranked, tasks = [], [], [], []
    references, upcoming = [], []
    confirmed = {r["risk_type"]: r for r in risks if r["status"] == "CONFIRMED_GAP"}
    for risk in risks:
        if risk["status"] == "NO_GAP_FOUND":
            continue
        key, kind, title, description, completion = TEMPLATES[risk["risk_type"]]
        tasks.append(_task(
            key, kind, title, description, risk["evidence_fact"], completion,
            risk_type=risk["risk_type"] if risk["status"] == "CONFIRMED_GAP" else None,
            related=[risk["risk_type"]], severity=risk["severity"], blocked=_blocked(risk_result, risk["risk_type"]),
        ))
    if programs_requested:
        seen_pk, seen_source = set(), set()
        for program in programs:
            validate_program(program)
        ordered_programs = sorted(programs, key=lambda p: (p["source_name"], p["external_id"]))
        for program in ordered_programs:
            source_key = (program["source_name"], program["external_id"])
            require(program["id"] not in seen_pk and source_key not in seen_source, "DUPLICATE_PROGRAM")
            seen_pk.add(program["id"])
            seen_source.add(source_key)
        if auto_read:
            parsing = {p["id"]: read_program_conditions(p) for p in ordered_programs}
            condition_reviews = {key: value["review"] for key, value in parsing.items()}
        fallback_scores = discovery_text_scores(idea_text, ordered_programs)
        stage_answer = facts.get("startup_stage", {})
        stage = stage_answer.get("value") if stage_answer.get("answer_status") == "ANSWERED" else None
        for program, fallback in zip(ordered_programs, fallback_scores):
            check = check_program(program, facts, review=condition_reviews.get(program["id"]), now=stamp)
            if program["id"] in parsing:
                check["condition_extraction"] = parsing[program["id"]]
            checks.append(check)
            if check["eligibility_status"] == "INELIGIBLE":
                check["discovery_status"] = "EXCLUDED_INELIGIBLE"
                continue
            if INSTITUTION_RECRUITMENT.search(program["title"]):
                check["discovery_status"] = "EXCLUDED_INSTITUTION_RECRUITMENT"
                continue
            similarity = vector_similarity(idea_embedding, program.get("embedding"))
            mode = "embedding_cosine" if similarity is not None else "keyword_char_tfidf"
            similarity = fallback if similarity is None else similarity
            scoring_program = program
            target_origin = "STORED" if program["target_stage"] else "UNKNOWN"
            parsed = parsing.get(program["id"])
            if program["target_stage"] is None and parsed and parsed["review"]["status"] == "COMPLETE":
                values = parsed["stage_mapping"]["values"]
                if len(values) == 1 or set(values) == {"PRE_STARTUP", "EARLY", "GROWTH"}:
                    scoring_program = {**program, "target_stage": values[0] if len(values) == 1 else "ALL"}
                    target_origin = "EXTRACTED_LITERAL"
            score = discovery_score(scoring_program, idea_text=idea_text, similarity=similarity,
                                    stage=stage, confirmed=confirmed, now=stamp)
            if score is None:
                check["discovery_status"] = "NO_RELEVANCE_EVIDENCE"
                unranked.append({**check, "ranking_status": "NO_RELEVANCE_EVIDENCE",
                                 "ranking_reason": "아이디어와 연결할 문구·지원 유형 근거가 부족해요."})
                continue
            related = sorted(CATEGORY_RISKS.get(program["category"], set()) & set(confirmed))
            primary = min(related, key=lambda code: (SEVERITY[confirmed[code]["severity"]], code)) if related else None
            # Main cards carry a concise note; full questions appear after selection.
            card = {
                **{key: deepcopy(check[key]) for key in (
                    "support_program_id", "source_name", "external_id", "title",
                    "application_status", "eligibility_status", "source_url", "collected_at",
                    "content_fingerprint", "checked_at", "deadline_note",
                )},
                **score, "category": program["category"], "text_similarity_mode": mode,
                "support_summary": program["description"][:600],
                "application_target": program.get("qualification_sections", {}).get("aply_trgt_ctnt", "")[:800],
                "risk_type": primary, "related_risk_types": related, "target_stage_origin": target_origin,
                "deadline": program["end_date"], "start_date": program["start_date"],
                "condition_summary": condition_summary(check), "detail_available": True,
            }
            if check["application_status"] == "CLOSED":
                check["discovery_status"] = "REFERENCE_ONLY"
                references.append({**card, "recommendation_status": "REFERENCE_ONLY",
                                   "schedule_note": "지난 모집 참고 · 다음 모집 일정 미확인"})
            elif check["application_status"] == "SCHEDULED":
                check["discovery_status"] = "UPCOMING"
                upcoming.append({**card, "recommendation_status": "UPCOMING"})
            else:
                check["discovery_status"] = "RECOMMENDED"
                ranked.append({**card, "recommendation_status": "RECOMMENDED"})
        ranked.sort(key=lambda p: (-p["relevance_score"], p["source_name"], p["external_id"]))
        ranked = ranked[:limit]
        for pool in (references, upcoming):
            pool.sort(key=lambda p: (-p["relevance_score"], p["source_name"], p["external_id"]))
            del pool[limit:]
        for rank, program in enumerate(ranked, 1):
            program["rank_order"] = rank
            risk_type = program["risk_type"]
            prerequisites = ["funding-budget"] if risk_type == "FUNDING_GAP" and any(t["task_key"] == "funding-budget" for t in tasks) else []
            kind = "RND_PROGRAM" if program["category"] in {"RND", "PROTOTYPE"} else (
                "MARKET_VALIDATION" if program["category"] == "MENTORING" else "SUPPORT_PROGRAM"
            )
            tasks.append(_task(
                f"program:{program['source_name']}:{program['external_id']}", kind,
                f"{program['title'][:232]} " + ("신청 준비" if program["eligibility_status"] == "MATCHED" else "지원 내용 살펴보기"),
                ("최신 공식 원문에서 마감 시각·필수 서류·제외 조건을 확인하고 신청 자료를 준비해요."
                 if program["eligibility_status"] == "MATCHED" else
                 "관심 있는 지원인지 먼저 살펴보고, 신청을 원하면 이 공고에 필요한 조건만 확인해요."),
                program["match_reason"],
                (["공식 원문과 최신 신청 조건 확인", "필수 제출 자료와 준비 완료 여부 기록"]
                 if program["eligibility_status"] == "MATCHED" else
                 ["지원 내용과 아이디어에 도움이 되는 점 확인", "신청 관심 여부와 필요한 조건 확인 사항 기록"]),
                risk_type=risk_type, related=program["related_risk_types"],
                severity=confirmed[risk_type]["severity"] if risk_type else None,
                blocked=_blocked(risk_result, risk_type) if risk_type else None,
                program_id=program["support_program_id"], score=program["relevance_score"],
                deadline=program["deadline"], prerequisites=prerequisites,
            ))
    ordered_tasks = order_tasks(tasks, stamp.date())
    used_fields = {"startup_stage"} | {c["field"] for check in checks for c in check["condition_results"]}
    snapshot = {key: deepcopy(facts[key]) for key in sorted(used_fields & set(facts))}
    fingerprint = sha256(json.dumps(
        {"identity": identity, "risk_input": risk_result.get("input_fingerprint"), "facts": snapshot,
         "checks": checks, "ranked": ranked, "tasks": ordered_tasks},
        sort_keys=True, ensure_ascii=False, allow_nan=False, separators=(",", ":"),
    ).encode("utf-8")).hexdigest()
    return {
        "schema_version": "1.0-proposal", "engine_version": "program-rules-0.1", **identity,
        "program_discovery_version": PROGRAM_DISCOVERY_VERSION,
        "generated_at": stamp.isoformat(), "input_fingerprint": fingerprint,
        "component_status": {
            "program_recommendations": "COMPLETED" if programs_requested else "NOT_REQUESTED",
            "task_planning": "COMPLETED", "persistence": "NOT_RUN", "final_report": "NOT_RUN",
        },
        "applicant_snapshot": {"facts": snapshot}, "program_checks": checks,
        "condition_parsing": list(parsing.values()),
        "program_recommendations": ranked, "reference_programs": references, "upcoming_programs": upcoming,
        "program_discovery_summary": {
            "checked_count": len(checks), "recommended_count": len(ranked),
            "reference_count": len(references), "upcoming_count": len(upcoming),
            "excluded_ineligible_count": sum(c.get("discovery_status") == "EXCLUDED_INELIGIBLE" for c in checks),
            "excluded_institution_count": sum(c.get("discovery_status") == "EXCLUDED_INSTITUTION_RECRUITMENT" for c in checks),
            "eligibility_matched_count": sum(p["eligibility_status"] == "MATCHED" for p in ranked),
            "eligibility_pending_count": sum(p["eligibility_status"] == "NEEDS_REVIEW" for p in ranked),
        },
        "unranked_programs": unranked, "recommendations": ordered_tasks,
        "analysis_limitations": [
            "문자 규칙으로 해석하지 못한 복합 조건·예외·누락 원문은 추가 검토가 필요해요.",
            "추천 순위는 관련도이며 신청 자격·선정 가능성 점수가 아니에요. 조건 미확인은 추천 제외 사유가 아니에요.",
            "일반 과제는 적합도 수치를 만들지 않아 relevance_score가 null이에요. 기존 DB 저장 계약과 별도예요.",
            "과제 완료 상태·권한·보고서 저장 API는 실행하지 않았고 실제 신청을 대신하지 않아요.",
        ],
    }
