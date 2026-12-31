"""Useful resource discovery; eligibility remains an independent, conservative result."""
from copy import deepcopy
import re

from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

from .programs import deadline_score, stage_fit

PROGRAM_DISCOVERY_VERSION = "program-discovery-1.0"
# Ranking defaults, not eligibility cutoffs or success probabilities.
WEIGHTS = {"text_similarity": .40, "topic_overlap": .25, "support_fit": .20,
           "stage_fit": .10, "deadline_score": .05}
TOPICS = {
    "AI": r"(?<![a-z])ai(?![a-z])|인공지능",
    "소프트웨어": r"saas|소프트웨어|소프트웨어서비스",
    "데이터": r"데이터|빅데이터",
    "친환경": r"친환경|기후|탄소|그린|환경",
    "식품": r"식품|푸드|먹거리|식음료",
    "바이오·의료": r"바이오|의료|헬스|보건",
    "교육": r"교육|에듀|학습",
    "제조": r"제조|포장|소재|프린팅|하드웨어",
    "콘텐츠": r"콘텐츠|게임|영상|미디어",
    "보안": r"보안|인증|사이버",
}
NEEDS = {
    "시제품·기술 검증": (r"시제품|프로토타입|실증|성능|기능.{0,4}시험|테스트|기술.{0,4}검증", {"RND", "PROTOTYPE"}),
    "고객·시장 검증": (r"고객.{0,5}인터뷰|수요|시장.{0,4}검증|멘토|컨설팅", {"MENTORING"}),
    "자금·사업화": (r"자금|예산|비용|사업화|투자|융자", {"FUNDING"}),
    "해외 진출": (r"해외|글로벌|수출|국제", {"GLOBAL"}),
}
RISK_NEEDS = {"TECH_VALIDATION_GAP": "시제품·기술 검증",
              "MARKET_VALIDATION_GAP": "고객·시장 검증", "FUNDING_GAP": "자금·사업화"}
INSTITUTION_RECRUITMENT = re.compile(
    r"(?:주관|운영|수행|전담|협력)\s*기관.{0,18}(?:모집|선정)|"
    r"(?:모집|선정).{0,12}(?:주관|운영|수행)\s*기관|"
    r"대[·ㆍ/\s]?중견기업\s*모집|운영\s*제안.{0,10}모집"
)


def discovery_text_scores(idea_text, programs):
    """Character ngrams also recognize Korean inflections; never call a live model."""
    if not idea_text.strip():
        return [None] * len(programs)
    texts = [" ".join([p["title"], p["description"], *p["hashtags"]]) for p in programs]
    try:
        matrix = TfidfVectorizer(analyzer="char_wb", ngram_range=(2, 4),
                                 sublinear_tf=True).fit_transform([idea_text, *texts])
        values = cosine_similarity(matrix[:1], matrix[1:]).ravel()
        return [float(max(0., min(1., v))) if matrix[i+1].nnz else None for i, v in enumerate(values)]
    except ValueError:
        return [None] * len(programs)


def discovery_score(program, *, idea_text, similarity, stage, confirmed, now):
    if not idea_text.strip() or similarity is None:
        return None
    text = " ".join([program["title"], program["description"], *program["hashtags"]])
    query_topics = {key for key, regex in TOPICS.items() if re.search(regex, idea_text, re.I)}
    matched_topics = sorted(key for key in query_topics if re.search(TOPICS[key], text, re.I))
    needs = {key for key, (regex, _) in NEEDS.items() if re.search(regex, idea_text, re.I)}
    needs.update(RISK_NEEDS[code] for code in confirmed if code in RISK_NEEDS)
    matched_needs = sorted(key for key in needs if program["category"] in NEEDS[key][1]
                           and (key != "고객·시장 검증" or re.search(r"멘토|컨설팅|인터뷰|시장\s*검증|수요\s*검증", text)))
    topic_strength = sum(1. if re.search(TOPICS[key], program["title"], re.I) else .35 for key in matched_topics)
    # No deadline/stage-only suggestions, and no filling five slots with zero relevance.
    if similarity <= 0 and not matched_topics and not matched_needs:
        return None
    components = {
        "text_similarity": similarity,
        "topic_overlap": topic_strength / len(query_topics) if query_topics else None,
        "support_fit": len(matched_needs) / len(needs) if needs and program["category"] is not None else None,
        "stage_fit": stage_fit(stage, program["target_stage"]) if stage in {"PRE_STARTUP", "EARLY", "GROWTH"} else None,
        "deadline_score": deadline_score(program, now),
    }
    active = {key: WEIGHTS[key] for key, value in components.items() if value is not None}
    total = sum(active.values())
    score = sum(components[key] * weight for key, weight in active.items()) / total
    # An explicit sector in the title is stronger than incidental words in a service description.
    specialized = {"바이오·의료", "식품", "친환경", "콘텐츠", "보안", "제조"}
    focus = {key for key in specialized if re.search(TOPICS[key], program["title"], re.I)}
    conflict = bool(focus and query_topics and not focus.intersection(query_topics))
    if conflict:
        score *= .35
    components["sector_mismatch_penalty"] = .35 if conflict else 1.
    components.update(relevance_score=score, effective_weights={key: weight/total for key, weight in active.items()},
                      unknown_features=[key for key in WEIGHTS if components[key] is None])
    reasons = []
    if matched_topics:
        reasons.append("아이디어와 공고에 ‘" + "·".join(matched_topics) + "’ 키워드가 함께 나와요.")
    if matched_needs:
        reasons.append("준비에 필요한 ‘" + "·".join(matched_needs) + "’ 지원 유형이에요.")
    if not reasons:
        reasons.append("아이디어와 공고의 소개 문구가 유사해요. 지원 내용을 살펴보세요.")
    return {"score_components": components, "relevance_score": score,
            "matched_topics": matched_topics, "matched_support_needs": matched_needs,
            "match_reason": " ".join(reasons)}


def condition_summary(check):
    fields = check["missing_evidence"]
    user_fields = [field for field in fields if not field.startswith("program.")]
    source_fields = [field for field in fields if field.startswith("program.")]
    if check["eligibility_status"] == "MATCHED":
        message = "확인한 신청 조건이 맞아요. 신청 전 최신 원문을 확인해 주세요."
    elif check["application_status"] == "CLOSED":
        message = "지난 모집 참고 · 다음 모집 일정은 확인되지 않았어요."
    elif check["application_status"] == "SCHEDULED":
        message = "공식 접수 시작 전이에요."
    else:
        message = "관심 있는 공고라면 신청 조건을 확인해 보세요."
    return {"status": check["eligibility_status"], "message": message,
            "applicant_fields_to_check": user_fields, "source_fields_to_check": source_fields,
            "question_count": len(check["questions"]), "questions_on_selection": True}


def selected_program_detail(result, program_id):
    """Only saved, owner-authorized report data; never recompute or change a profile."""
    pools = [result.get(key, []) for key in ("program_recommendations", "reference_programs", "upcoming_programs")]
    card = next((p for pool in pools for p in pool if p["support_program_id"] == program_id), None)
    if card is None:
        return None
    check = next(p for p in result["program_checks"] if p["support_program_id"] == program_id)
    missing = {key for key in check["missing_evidence"] if not key.startswith("program.")}
    questions, seen = [], set()
    for row in check["condition_results"]:
        field = row["field"]
        if field not in missing or field in seen:
            continue
        # UNKNOWN/NONE is an explicit response, not a request to ask again.
        fact = result["applicant_snapshot"]["facts"].get(field, {})
        if fact.get("answer_status", "UNANSWERED") != "UNANSWERED":
            continue
        seen.add(field)
        question = {
             "field": field, "save_path": "applicant_context." + field if field in {"business_region", "founded_on", "team_size"} else None,
            "scope": "SHARED_APPLICANT_FACT",
            "input_type": ("date" if field == "founded_on" else "boolean" if type(row.get("expected")) is bool
                           else "number" if type(row.get("expected")) is int else "text"),
            "options": row.get("expected") if row.get("op") == "IN" else None,
             "response_key": "applicant_context." + field,
            "response_path": "supplemental_inputs.responses",
            "label": row.get("label", field),
            "why_needed": "이 공고의 신청 조건과 비교하는 데 사용해요.",
            "answer_statuses": ["ANSWERED", "UNKNOWN", "NONE"],
            "evidence_quote": row.get("evidence_quote"),
        }
        questions.append(question)
    return {
        "program": deepcopy(card), "eligibility_status": check["eligibility_status"],
        "condition_summary": condition_summary(check), "questions": questions,
        "question_messages": deepcopy(check["questions"]),
        "source_items_to_verify": [f for f in check["missing_evidence"] if f.startswith("program.")],
        "source_note": "원문의 복합 조건·예외는 공식 공고에서 확인해 주세요. 사용자 응답만으로 확정하지 않아요.",
        "answer_flow": "기존 아이디어 버전 API에 응답을 저장한 뒤 새 버전으로 재분석해요.",
        "condition_results": deepcopy(check["condition_results"]),
    }
