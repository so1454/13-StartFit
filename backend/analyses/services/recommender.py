from dataclasses import dataclass, field
import re

import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

from datasets.embeddings import SOURCE_PREFIX, load_embedding_matrix
from datasets.models import StartupCompany

from .ai_client import is_valid_embedding

CANONICAL_IT_TAGS = (
    "AI/ML",
    "SaaS/Cloud",
    "FinTech",
    "Commerce/Platform",
    "EdTech",
    "DevTools/Infra",
    "Security",
    "Data/Analytics",
    "Content/Media",
    "Digital Health",
)

TAG_KEYWORDS = {
    "AI/ML": (
        "ai/ml", "ai", "ml", "machine learning", "deep learning", "generative ai", "llm", "gpt",
        "nlp", "rag", "chatbot", "agent", "vision", "인공지능", "딥러닝", "머신러닝", "생성형",
        "챗봇", "자연어", "감성분석", "음성인식", "예측모델", "비전",
    ),
    "SaaS/Cloud": (
        "saas/cloud", "saas", "cloud", "b2b saas", "enterprise software", "workflow", "crm", "erp",
        "productivity", "subscription", "클라우드", "구독", "업무자동화", "협업툴", "솔루션",
    ),
    "FinTech": (
        "fintech", "finance", "payment", "payments", "billing", "banking", "insurance", "insurtech",
        "accounting", "tax", "crypto", "lending", "핀테크", "결제", "정산", "송금", "금융",
        "보험", "회계", "세무", "대출", "투자", "자산관리",
    ),
    "Commerce/Platform": (
        "commerce/platform", "e-commerce", "ecommerce", "commerce", "marketplace", "retail",
        "shopping", "seller", "merchant", "logistics", "delivery", "이커머스", "쇼핑몰", "커머스",
        "셀러", "소상공인", "유통", "물류", "마켓플레이스", "플랫폼", "리뷰", "고객문의", "cs",
    ),
    "EdTech": (
        "edtech", "education", "learning", "tutoring", "lms", "edutech", "coding education",
        "에듀테크", "교육", "학습", "강의", "튜터링", "코딩교육", "외국어",
    ),
    "DevTools/Infra": (
        "devtools/infra", "developer tools", "devtools", "api", "sdk", "devops", "infrastructure",
        "infra", "open source", "database", "testing", "ci/cd", "monitoring", "개발자", "인프라",
        "배포", "테스트", "모니터링", "데이터베이스", "서버", "자동화",
    ),
    "Security": (
        "security", "cybersecurity", "cyber", "auth", "authentication", "privacy", "encryption",
        "fraud", "compliance", "firewall", "vulnerability", "보안", "인증", "개인정보", "암호화",
        "취약점", "이상탐지", "사기방지",
    ),
    "Data/Analytics": (
        "data/analytics", "analytics", "data", "bi", "business intelligence", "dashboard",
        "etl", "pipeline", "big data", "데이터", "분석", "대시보드", "통계", "시각화",
    ),
    "Content/Media": (
        "content/media", "media", "content", "video", "audio", "streaming", "creator",
        "publishing", "gaming", "music", "콘텐츠", "미디어", "영상", "오디오", "크리에이터", "웹툰",
    ),
    "Digital Health": (
        "digital health", "healthcare", "health", "medical", "telemedicine", "biotech",
        "clinic", "patient", "wellness", "fitness", "헬스케어", "디지털 헬스", "의료", "건강",
        "병원", "환자", "진단", "웰니스", "피트니스",
    ),
}

# These descriptors refine local matching only. Keep the public ten-tag vocabulary intact.
SUBSECTORS = {
    "bakery": ("베이커리", "제과", "빵집", "bakery", "bakeries", "bread"),
    "cafe": ("카페", "커피", "cafe", "coffee"),
    "surplus": ("마감 할인", "마감할인", "식품 폐기", "surplus food", "food waste", "unsold food"),
    "support": ("고객 상담", "고객상담", "고객 문의", "고객문의", "고객 지원", "고객 응대",
                "customer support", "customer service", "helpdesk", "help desk"),
    "inspection": ("불량 검사", "외관 검사", "검사 자동화", "결함 검출", "비전 검사",
                   "visual inspection", "defect detection", "quality inspection"),
    "defects": ("불량 예측", "불량률 예측", "불량품", "제조 결함", "defect prediction"),
    "pcb": ("pcb", "회로 기판", "회로기판", "printed circuit board"),
    "food_service": ("카페", "커피", "빵집", "베이커리", "음식점", "식당", "레스토랑",
                     "restaurant", "restaurants", "cafe", "coffee", "bakery"),
    "orders": ("주문", "메뉴", "food orders", "digital menu", "online ordering"),
    "inventory": ("재고", "inventory", "stock management"),
    "booking": ("예약", "booking", "reservation"),
    "agriculture": ("농업", "농기계", "agriculture", "farming"),
    "gift_cards": ("상품권", "기프트카드", "gift card", "gift cards"),
    "tutoring": ("과외", "tutoring", "개인 교습"),
    "clinical": ("진료", "병원", "clinic", "hospital"),
    "payroll": ("급여", "payroll"),
}


def matching_tags(industries, text, customer_type=None):
    tags = set(industries)
    lowered = text.casefold()
    for key, terms in SUBSECTORS.items():
        if any(_keyword_matches_text(t, lowered) for t in terms):
            tags.add("topic:" + key)
    if customer_type in {"B2B", "B2C", "B2B2C", "B2G"}:
        tags.add(customer_type)
    else:
        tags.update(re.findall(r"(?<![A-Z0-9])(?:B2B2C|B2B|B2C|B2G)(?![A-Z0-9])", text.upper()))
    return tags


BILINGUAL_BRIDGE = (
    (SUBSECTORS["support"], "customer support helpdesk 고객 상담"),
    (SUBSECTORS["inspection"], "visual inspection defect detection 불량 검사"),
    (SUBSECTORS["pcb"], "pcb printed circuit board"),
    (SUBSECTORS["defects"], "defect prediction 불량 예측"),
    (SUBSECTORS["surplus"], "surplus food food waste 마감 할인"),
    (("카페", "커피"), "cafe coffee"),
    (("빵집", "제과", "베이커리"), "bakery bread"),
    (("재고",), "inventory"),
    (("예약",), "booking reservation"),
    (("인공지능", "에이아이", "llm", "생성형", "챗봇", "감성분석", "자연어"), "ai ml llm nlp generative chatbot"),
    (("이커머스", "쇼핑몰", "셀러", "유통", "마켓플레이스", "커머스"), "ecommerce retail commerce seller merchant marketplace"),
    (("리뷰", "후기"), "review feedback sentiment"),
    (("고객문의", "cs", "고객응대", "상담"), "customer support cs service ticket"),
    (("자동화", "워크플로우"), "automation workflow"),
    (("구독", "사스", "클라우드"), "saas subscription cloud software"),
    (("핀테크", "결제", "정산", "송금", "금융", "회계", "세무", "보험"), "fintech payment billing settlement finance accounting"),
    (("소상공인", "자영업", "중소"), "smb small business merchant"),
    (("에듀테크", "교육", "학습", "코딩", "강의"), "edtech education learning coding tutoring"),
    (("보안", "인증", "취약점", "개인정보", "탐지"), "security cybersecurity auth privacy vulnerability"),
    (("개발자", "인프라", "배포", "테스트", "모니터링", "api"), "developer devtools infra api deployment testing"),
    (("데이터", "분석", "대시보드"), "data analytics dashboard"),
    (("헬스케어", "건강", "의료", "병원", "환자", "진단"), "healthcare digital health medical patient wellness"),
    (("콘텐츠", "미디어", "영상", "크리에이터"), "content media video creator"),
    (("기업", "b2b"), "b2b enterprise business"),
    (("소비자", "개인", "b2c"), "b2c consumer"),
)

AXIS_KEYS = ("customer", "problem", "technology", "business_model")


@dataclass
class CompanyRecommendationCandidate:
    company: StartupCompany
    similarity_score: float
    axis_scores: dict
    score_breakdown: dict
    case_category: str | None
    canonical_tags: set[str]
    recommendation_reason: str
    fact_summary_json: dict
    comparison_json: dict
    hypothesis_json: dict
    discontinuation_reason: dict | None = None
    rank_order: int = 0


@dataclass
class RecommendationResult:
    scoring_mode: str | None
    scored_count: int
    eligible_count: int
    matches: list[CompanyRecommendationCandidate]
    references: list[dict] = field(default_factory=list)


def _related_examples(ranked, query_tags, topics_by_id):
    """When direct matches are absent, surface narrow functional overlaps outside scoring."""
    references = []
    if not query_tags & {"topic:support", "topic:inspection", "topic:defects",
                         "topic:food_service", "topic:surplus"}:
        return references
    for candidate in ranked:
        company = candidate.company
        if not topics_by_id[company.pk] & {"topic:support", "topic:inspection", "topic:defects",
                                           "topic:orders", "topic:surplus", "topic:food_service"}:
            continue
        text = " ".join(filter(None, (company.description, company.one_liner, company.summary_ko)))
        tags = matching_tags([], text)
        shared = query_tags & tags
        if "topic:support" in shared:
            reason = "고객 문의를 접수하거나 상담을 지원하는 방식을 비교해 보세요."
        elif "topic:inspection" in shared or "topic:defects" in shared:
            reason = "제품의 불량을 찾는 방식과 필요한 데이터를 비교해 보세요."
        elif "topic:defects" in query_tags and "topic:inspection" in tags:
            reason = "제품 검사 사례입니다. 불량을 예측하는 시점과 검사로 확인하는 시점을 비교해 보세요."
        elif "topic:food_service" in shared and "topic:orders" in tags and (
            query_tags & {"topic:orders", "topic:booking", "topic:surplus"}
        ):
            reason = "외식 매장의 메뉴 안내와 주문 접수 방식을 비교해 보세요."
        elif "topic:surplus" in query_tags and (
            "topic:surplus" in tags or re.search(r"unsold (?:at farms|produce)", text, re.I)
        ):
            reason = "팔리지 않은 식품의 유통 경로를 비교해 보세요."
        else:
            continue
        references.append({
            "company_id": company.pk, "name": company.company_name, "reason": reason,
            "source_name": company.source_name, "source_url": sanitize_http_url(company.source_url),
            "collected_at": company.collected_at.isoformat(),
        })
        if len(references) == 3:
            break
    return references


def _clean_text(value):
    if not isinstance(value, str):
        return None
    stripped = value.strip()
    return stripped or None


def sanitize_http_url(url):
    cleaned = _clean_text(url)
    if not cleaned:
        return None
    if re.match(r"^https?://[^/\s?#]+\S*$", cleaned):
        return cleaned
    return None


def _keyword_matches_text(kw: str, haystack: str) -> bool:
    if not kw or not haystack:
        return False
    if kw.isascii():
        return bool(re.search(rf"(?<![a-z0-9]){re.escape(kw)}(?![a-z0-9])", haystack))
    return kw in haystack


def expand_bilingual_tokens(text: str) -> str:
    base = (text or "").strip()
    if not base:
        return ""
    lowered = base.lower()
    expansions = [lowered]
    for triggers, bridge_terms in BILINGUAL_BRIDGE:
        if any(_keyword_matches_text(trigger, lowered) for trigger in triggers):
            expansions.append(bridge_terms)
    return " ".join(expansions)


def infer_canonical_tags(raw_tags=None, text: str = "") -> set[str]:
    matched = set()
    tokens = [str(t).strip().lower() for t in (raw_tags or []) if str(t).strip()]
    haystack = f"{' '.join(tokens)} {(text or '').lower()}"
    for canonical in CANONICAL_IT_TAGS:
        if canonical.lower() in tokens:
            matched.add(canonical)
            continue
        for kw in TAG_KEYWORDS[canonical]:
            if kw in tokens or _keyword_matches_text(kw, haystack):
                matched.add(canonical)
                break
    return matched


def map_case_category(operating_status: str) -> str | None:
    if operating_status in (
        StartupCompany.OperatingStatus.ACTIVE,
        StartupCompany.OperatingStatus.PUBLIC,
    ):
        return "GROWTH"
    if operating_status in (
        StartupCompany.OperatingStatus.INACTIVE,
        StartupCompany.OperatingStatus.CLOSED,
    ):
        return "DISCONTINUED"
    if operating_status == StartupCompany.OperatingStatus.ACQUIRED:
        return "ACQUIRED"
    return None


def _compute_tfidf_vector_cosines(query_text: str, docs: list[str]) -> list[float]:
    if not docs:
        return []
    q_norm = expand_bilingual_tokens(query_text)
    d_norms = [expand_bilingual_tokens(doc) for doc in docs]
    if not q_norm or not any(d_norms):
        return [0.0] * len(docs)
    try:
        vectorizer = TfidfVectorizer(
            ngram_range=(1, 2),
            sublinear_tf=True,
            token_pattern=r"(?u)\b\w+\b",
        )
        matrix = vectorizer.fit_transform([q_norm, *d_norms])
        sims = cosine_similarity(matrix[0:1], matrix[1:]).ravel()
        return [float(max(0.0, min(1.0, val))) for val in sims]
    except ValueError:
        return [0.0] * len(docs)


def _compute_axis_scores_matrix(idea_axes: dict, companies: list[StartupCompany]) -> list[dict]:
    per_company = [{axis: None for axis in AXIS_KEYS} for _ in companies]
    company_axis_getters = {
        "customer": lambda c: c.structured_customer,
        "problem": lambda c: c.structured_problem,
        "technology": lambda c: c.structured_tech,
        "business_model": lambda c: c.structured_bm,
    }

    for axis in AXIS_KEYS:
        idea_val = _clean_text(idea_axes.get(axis))
        if not idea_val:
            continue
        getter = company_axis_getters[axis]
        valid_indices = []
        valid_docs = []
        for idx, company in enumerate(companies):
            comp_val = _clean_text(getter(company))
            if comp_val:
                valid_indices.append(idx)
                valid_docs.append(comp_val)
        if not valid_docs:
            continue
        sims = _compute_tfidf_vector_cosines(idea_val, valid_docs)
        for comp_idx, sim in zip(valid_indices, sims):
            per_company[comp_idx][axis] = round(sim, 4)
    return per_company


def _compute_embedding_scores(idea_embedding, companies: list[StartupCompany]) -> tuple[str, list[float | None]]:
    if not is_valid_embedding(idea_embedding):
        return "tfidf_fallback", [None] * len(companies)

    idea_vec = np.asarray(idea_embedding, dtype=np.float32)
    idea_norm = float(np.linalg.norm(idea_vec))
    if idea_norm <= 0.0:
        return "tfidf_fallback", [None] * len(companies)
    idea_unit = idea_vec / idea_norm

    scores: list[float | None] = [None] * len(companies)
    by_artifact: dict[str, list[tuple[int, StartupCompany]]] = {}
    for idx, company in enumerate(companies):
        if company.embedding_artifact and company.embedding_index is not None:
            by_artifact.setdefault(company.embedding_artifact, []).append((idx, company))

    any_valid = False
    for artifact, items in by_artifact.items():
        try:
            matrix, source_ids = load_embedding_matrix(artifact)
        except (FileNotFoundError, ValueError):
            continue

        norms = np.linalg.norm(matrix, axis=1, keepdims=True)
        safe_norms = np.where(norms > 0, norms, 1.0)
        dots = (matrix / safe_norms) @ idea_unit

        for idx, company in items:
            emb_idx = company.embedding_index
            prefix = SOURCE_PREFIX.get(company.source_name)
            expected_id = f"{prefix}:{company.external_id}" if prefix else None
            if (
                expected_id
                and emb_idx is not None
                and 0 <= emb_idx < len(source_ids)
                and source_ids[emb_idx] == expected_id
            ):
                scores[idx] = float(max(0.0, min(1.0, float(dots[emb_idx]))))
                any_valid = True

    if not any_valid:
        return "tfidf_fallback", [None] * len(companies)
    return "hybrid", [0.0 if val is None else val for val in scores]


_UNCERTAIN_CLOSURE_RE = re.compile(
    r"예방|방지|철회|취소|부인|사실무근|오보|루머|검토|위기|가능성|미확정"
    r"|없|않|아니|아닌|안\s*(?:했|한|할)|못\s*했"
    r"|\b(?:not|never|no|denies|denied|avoid|prevent|rumor|rumour)\b"
)
_EXPLICIT_CLOSURE_RE = re.compile(
    r"(?:폐업|휴업|파산|청산|법인\s*해산|영업\s*정지"
    r"|(?:서비스(?:를)?|운영(?:을)?|사업(?:을)?)\s*(?:종료|중단))"
    r"\s*(?:했|하였|됐|되었|완료|확정|선고|공고|안내|결의|처리)"
    r"|\b(?:shut down|ceased operations|went bankrupt|went out of business)\b"
)


def _has_closure_evidence(sig, summary: str) -> bool:
    combined = f"{sig.title or ''} {summary}".lower()
    if sig.signal_type == "NTS_STATUS":
        code = sig.raw_payload.get("b_stt_cd") if isinstance(sig.raw_payload, dict) else None
        return str(code).strip() in {"02", "03"}
    # A headline can repeat a claim that the article explicitly denies.
    return not _UNCERTAIN_CLOSURE_RE.search(combined) and bool(_EXPLICIT_CLOSURE_RE.search(combined))


def _build_discontinuation_reason(company: StartupCompany, signals) -> dict | None:
    if company.operating_status not in (
        StartupCompany.OperatingStatus.CLOSED,
        StartupCompany.OperatingStatus.INACTIVE,
    ):
        return None

    for sig in signals:
        summary = _clean_text(sig.summary)
        if not summary or not _has_closure_evidence(sig, summary):
            continue
        if sig.signal_type in ("DART_FINANCE", "NTS_STATUS"):
            return {
                "status": "documented",
                "summary": summary,
                "evidence_type": "public_filing",
                "source_refs": [f"signal:{sig.pk}"],
            }
        if sig.signal_type == "NAVER_NEWS":
            return {
                "status": "documented",
                "summary": summary,
                "evidence_type": "news_report",
                "source_refs": [f"signal:{sig.pk}"],
            }

    return {
        "status": "unverified",
        "summary": None,
        "evidence_type": None,
        "source_refs": [],
    }


def _build_grounded_narratives(
    company: StartupCompany,
    idea_version,
    idea_tags: set[str],
    company_tags: set[str],
    axis_scores: dict,
    signals: list,
):
    shared_tags = sorted(idea_tags & company_tags)
    scored_axes = [(k, v) for k, v in axis_scores.items() if v is not None]
    axis_labels = {
        "customer": "고객",
        "problem": "문제",
        "technology": "기술",
        "business_model": "수익모델",
    }

    reason_parts = []
    if shared_tags:
        reason_parts.append(f"{'·'.join(shared_tags[:3])} 분야가 겹침")
    if scored_axes and max(value for _, value in scored_axes) > 0:
        best_axis, best_val = max(scored_axes, key=lambda item: item[1])
        reason_parts.append(f"{axis_labels[best_axis]} 축 유사도 {best_val:.2f}")
    recommendation_reason = " · ".join(reason_parts) or "공개된 사업 소개를 바탕으로 선정한 비교 사례입니다."

    commonalities = []
    if shared_tags:
        commonalities.append(f"공통 산업 영역으로 {', '.join(shared_tags)} 태그가 확인됩니다.")
    if company.structured_customer and idea_version.target_customer:
        commonalities.append(f"목표 고객 관점에서 '{company.structured_customer}' 사례와 비교할 수 있습니다.")
    if not commonalities:
        commonalities.append(f"'{company.company_name}'의 공개 사업 소개와 아이디어 설명 간 텍스트 연관성이 확인됩니다.")

    differences = []
    extra_tags = sorted(company_tags - idea_tags)
    if extra_tags:
        differences.append(f"해당 기업은 {', '.join(extra_tags[:3])} 영역을 추가로 포함합니다.")
    if company.source_name == StartupCompany.Source.YC_OSS:
        differences.append("해외(YC) 시장 기반 사례로 국내 시장 규제·고객 맥락 차이가 있습니다.")
    if not _clean_text(company.structured_bm):
        differences.append("공개 자료에서 수익모델 정보가 명확히 확인되지 않았습니다.")
    if not differences:
        differences.append("세부 실행 단계와 목표 시장 범위는 추가 대조가 필요합니다.")

    differentiation_factors = [
        f"'{company.company_name}' 대비 {idea_version.target_customer}의 지불 의향과 도입 장벽을 구체화할 필요가 있습니다."
    ]
    if _clean_text(idea_version.core_technology):
        differentiation_factors.append(f"핵심 기술('{idea_version.core_technology}')의 성능·구현 차별점을 수치로 검증해야 합니다.")

    reference_strategy = (
        f"'{company.company_name}'의 공개 서비스 소개와 고객 구성을 참고해 초기 포지셔닝을 검토할 수 있습니다."
    )
    hypotheses = [
        "유사 사례의 실제 고객 획득 채널과 이탈 원인은 공개 기사·고객 인터뷰로 추가 검증이 필요합니다."
    ]
    if company.operating_status in (
        StartupCompany.OperatingStatus.INACTIVE,
        StartupCompany.OperatingStatus.CLOSED,
    ):
        hypotheses.append("비활성·중단 사례로 확인되므로 사업 지속성과 유료 전환 가설을 우선 점검해야 합니다.")

    serialized_signals = [
        {
            "source_ref": f"signal:{sig.pk}",
            "signal_type": sig.signal_type,
            "title": sig.title,
            "summary": sig.summary,
            "published_at": sig.published_at.isoformat() if sig.published_at else None,
        }
        for sig in signals
        if _clean_text(sig.title) and _clean_text(sig.summary)
    ]

    fact_summary = {
        "one_liner": _clean_text(company.one_liner),
        "homepage_url": sanitize_http_url(company.homepage_url),
        "industry_tags": sorted(company_tags) if company_tags else list(company.industry_tags or []),
        "structured_customer": _clean_text(company.structured_customer),
        "structured_problem": _clean_text(company.structured_problem),
        "structured_tech": _clean_text(company.structured_tech),
        "structured_bm": _clean_text(company.structured_bm),
        "signals": serialized_signals,
    }
    comparison = {
        "commonalities": commonalities,
        "differences": differences,
        "differentiation_factors": differentiation_factors,
    }
    hypothesis = {
        "reference_strategy": reference_strategy,
        "validation_hypotheses": hypotheses,
    }
    return recommendation_reason, fact_summary, comparison, hypothesis


def recommend_similar_companies(
    idea_version,
    *,
    idea_embedding=None,
    top_k: int = 5,
    candidate_threshold: float = 0.35,
    companies_qs=None,
) -> RecommendationResult:
    """Rank startups via hybrid similarity (or TF-IDF fallback) and apply balanced Top-K reranking."""
    qs = companies_qs if companies_qs is not None else StartupCompany.objects.all()
    companies = list(qs.prefetch_related("signals").order_by("pk"))
    if not companies:
        return RecommendationResult(
            scoring_mode=None,
            scored_count=0,
            eligible_count=0,
            matches=[],
        )

    kw = idea_version.structured_keywords if isinstance(idea_version.structured_keywords, dict) else {}
    idea_text = " ".join(
        part
        for part in (
            idea_version.idea.title,
            idea_version.problem_statement,
            idea_version.solution_summary,
            idea_version.target_customer,
            idea_version.core_technology or "",
            idea_version.revenue_model or "",
            " ".join(str(x) for x in kw.get("core_keywords", []) if x),
            " ".join(str(x) for x in kw.get("industry_tags", []) if x),
        )
        if part
    )
    idea_tags = infer_canonical_tags(kw.get("industry_tags", []), idea_text)

    query_tags = matching_tags(idea_tags, idea_text, kw.get("target_customer_type"))
    company_docs = []
    company_tags_list = []
    for company in companies:
        doc = " ".join(
            part
            for part in (
                company.company_name,
                company.summary_ko or "",
                company.one_liner or "",
                company.description,
                company.structured_customer or "",
                company.structured_problem or "",
                company.structured_tech or "",
                company.structured_bm or "",
                " ".join(str(t) for t in (company.industry_tags or []) if t),
            )
            if part
        )
        company_docs.append(doc)
        company_tags_list.append(infer_canonical_tags(company.industry_tags, doc))

    tfidf_scores = _compute_tfidf_vector_cosines(idea_text, company_docs)
    scoring_mode, emb_scores = _compute_embedding_scores(idea_embedding, companies)
    idea_axes = {
        "customer": idea_version.target_customer,
        "problem": idea_version.problem_statement,
        "technology": idea_version.core_technology,
        "business_model": idea_version.revenue_model,
    }
    axis_scores_list = _compute_axis_scores_matrix(idea_axes, companies)

    ranked: list[CompanyRecommendationCandidate] = []
    topics_by_id = {}
    for idx, company in enumerate(companies):
        c_tags = company_tags_list[idx]
        candidate_tags = matching_tags(c_tags, company_docs[idx])
        topics_by_id[company.pk] = candidate_tags
        if query_tags and candidate_tags:
            tag_score = len(query_tags & candidate_tags) / len(query_tags | candidate_tags)
        else:
            tag_score = 0.0

        axes = axis_scores_list[idx]
        non_null_axes = [v for v in axes.values() if v is not None]
        model_stage = round(sum(non_null_axes) / len(non_null_axes), 4) if non_null_axes else None

        tfidf_val = round(tfidf_scores[idx], 4)
        tag_val = round(tag_score, 4)

        if scoring_mode == "hybrid":
            emb_val = round(emb_scores[idx], 4)
            if model_stage is not None:
                final_score = 0.45 * emb_val + 0.25 * tfidf_val + 0.15 * tag_val + 0.15 * model_stage
            else:
                final_score = (0.45 * emb_val + 0.25 * tfidf_val + 0.15 * tag_val) / 0.85
            breakdown = {
                "embedding": emb_val,
                "tfidf": tfidf_val,
                "industry_jaccard": tag_val,
                "model_stage": model_stage,
            }
        else:
            if model_stage is not None:
                final_score = 0.60 * tfidf_val + 0.25 * tag_val + 0.15 * model_stage
            else:
                final_score = (0.60 * tfidf_val + 0.25 * tag_val) / 0.85
            breakdown = {
                "embedding": None,
                "tfidf": tfidf_val,
                "industry_jaccard": tag_val,
                "model_stage": model_stage,
            }

        final_score = round(max(0.0, min(1.0, final_score)), 4)
        signals = list(company.signals.all())
        reason, fact_summary, comparison, hypothesis = _build_grounded_narratives(
            company, idea_version, idea_tags, c_tags, axes, signals
        )
        discontinuation_reason = _build_discontinuation_reason(company, signals)

        ranked.append(
            CompanyRecommendationCandidate(
                company=company,
                similarity_score=final_score,
                axis_scores=axes,
                score_breakdown=breakdown,
                case_category=map_case_category(company.operating_status),
                canonical_tags=c_tags,
                recommendation_reason=reason,
                fact_summary_json=fact_summary,
                comparison_json=comparison,
                hypothesis_json=hypothesis,
                discontinuation_reason=discontinuation_reason,
            )
        )

    ranked.sort(key=lambda item: (-item.similarity_score, item.company.pk))
    eligible = [c for c in ranked if c.similarity_score >= candidate_threshold]
    eligible_count = len(eligible)

    pool = list(eligible[:20])
    selected: list[CompanyRecommendationCandidate] = []
    seen_ids: set[int] = set()

    def add_candidate(cand: CompanyRecommendationCandidate | None):
        if cand is not None and cand.company.pk not in seen_ids and len(selected) < top_k:
            selected.append(cand)
            seen_ids.add(cand.company.pk)

    if pool:
        add_candidate(pool[0])

        # Ensure at least 1 discontinued case (from pool, or top-50 matching canonical tag)
        disc_in_pool = next(
            (c for c in pool if c.company.pk not in seen_ids and c.case_category == "DISCONTINUED"),
            None,
        )
        if disc_in_pool is not None:
            add_candidate(disc_in_pool)
        else:
            min_disc_score = candidate_threshold
            disc_fallback = next(
                (
                    c
                    for c in eligible[:50]
                    if c.company.pk not in seen_ids
                    and c.case_category == "DISCONTINUED"
                    and c.similarity_score >= min_disc_score
                    and (not idea_tags or bool(idea_tags & c.canonical_tags))
                ),
                None,
            )
            add_candidate(disc_fallback)

        # Ensure at least 1 active/growth case if present in pool
        if not any(c.case_category == "GROWTH" for c in selected):
            add_candidate(
                next(
                    (c for c in pool if c.company.pk not in seen_ids and c.case_category == "GROWTH"),
                    None,
                )
            )

        # Ensure at least 1 domestic KDB case if present in pool
        if not any(c.company.source_name == StartupCompany.Source.KDB_NEXTROUND for c in selected):
            add_candidate(
                next(
                    (
                        c
                        for c in pool
                        if c.company.pk not in seen_ids
                        and c.company.source_name == StartupCompany.Source.KDB_NEXTROUND
                    ),
                    None,
                )
            )

        for cand in pool:
            if len(selected) >= top_k:
                break
            add_candidate(cand)

    selected.sort(key=lambda item: (-item.similarity_score, item.company.pk))
    for order, cand in enumerate(selected, start=1):
        cand.rank_order = order

    return RecommendationResult(
        scoring_mode=scoring_mode,
        scored_count=len(companies),
        eligible_count=eligible_count,
        matches=selected,
        references=[] if eligible else _related_examples(ranked, query_tags, topics_by_id),
    )
