"""Evidence selection for the five F16 dimensions. Keep missing observations distinct from zero."""
DIMENSIONS = {
    "market": ("MARKET_VALIDATION_GAP",),
    "differentiation": ("COMPETITION_OVERLAP", "TECH_DIFF_REVIEW"),
    "tech_readiness": ("TECH_VALIDATION_GAP",),
    "business_model": (),
    "execution_readiness": ("FUNDING_GAP",),
}


WEIGHTS = dict(zip(DIMENSIONS, (25, 25, 15, 15, 20)))
SEVERITY = {"LOW": 75, "MEDIUM": 50, "HIGH": 25}


def _risk(row):
    if row["status"] == "NO_GAP_FOUND":
        return 100
    if row["status"] == "CONFIRMED_GAP":
        return SEVERITY[row["severity"]]
    return None


def _mean(left, right):
    if left is None or right is None:
        return None
    return (left + right) / 2


def evaluate(a, b):
    assessments = {row["risk_type"]: row for row in b["risk_assessments"]}
    scores = dict.fromkeys(DIMENSIONS)
    evidence = []
    for key, codes in DIMENSIONS.items():
        for code in codes:
            row = assessments[code]
            evidence.append({
                "criterion": key, "risk_type": code, "status": row["status"],
                "fact": row["evidence_fact"], "missing_evidence": row["missing_evidence"],
                "evidence_refs": row["evidence_refs"],
            })
    model = a["idea"]["revenue_model"]
    responses = b["input_snapshot"]["responses"]

    def answer(key):
        row = responses.get(key, {})
        if row.get("answer_status") == "NONE" and key in ("has_mvp", "market_validation.price_validated"):
            return False
        return row.get("value") if row.get("answer_status") == "ANSWERED" else None

    price_core = answer("market_validation.price_is_core")
    price = answer("market_validation.price_validated")
    mvp = answer("has_mvp")
    scores["market"] = _risk(assessments["MARKET_VALIDATION_GAP"])
    scores["differentiation"] = _mean(
        _risk(assessments["COMPETITION_OVERLAP"]), _risk(assessments["TECH_DIFF_REVIEW"])
    )
    scores["tech_readiness"] = _risk(assessments["TECH_VALIDATION_GAP"])
    # A declared non-price model needs no price validation. Missing is never a negative answer.
    if model and price_core is not None:
        if price_core is False or price is True:
            scores["business_model"] = 100
        elif price is False:
            scores["business_model"] = 50
    if mvp is not None:
        scores["execution_readiness"] = _mean(100 if mvp else 50, _risk(assessments["FUNDING_GAP"]))
    evidence.extend([
        {"criterion": "business_model", "fact": model, "price_is_core": price_core,
         "price_validated": price, "evidence_refs": ["input:revenue_model",
         "input:market_validation.price_is_core", "input:market_validation.price_validated"],
         "missing_evidence": (["수익 모델"] if not model else []) +
            (["가격 가정 여부"] if price_core is None else
             ["가격 검증 여부"] if price_core and price is None else [])},
        {"criterion": "execution_readiness", "has_mvp": mvp, "evidence_refs": ["input:has_mvp"],
         "missing_evidence": ["MVP 보유 여부"] if mvp is None else []},
    ])
    total = None
    if None not in scores.values():
        total = int(sum(scores[key] * weight for key, weight in WEIGHTS.items()) / 100 + 0.5)
    return scores, total, evidence
