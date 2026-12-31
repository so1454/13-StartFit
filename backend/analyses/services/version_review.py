"""Deterministic cumulative Version Review (버전 변화 리뷰) builder for StartFit reports."""
from .evaluation import WEIGHTS

MAX_VISIBLE_VERSIONS = 4
MAX_STORED_HISTORY = 12

CRITERIA = (
    ("market", "시장성", WEIGHTS["market"]),
    ("differentiation", "차별성", WEIGHTS["differentiation"]),
    ("tech_readiness", "기술 준비도", WEIGHTS["tech_readiness"]),
    ("business_model", "사업모델 구체성", WEIGHTS["business_model"]),
    ("execution_readiness", "실행 준비도", WEIGHTS["execution_readiness"]),
)

TEXT_FIELDS = (
    ("revenue_model", "수익 모델"),
    ("target_customer", "목표 고객"),
    ("core_technology", "핵심 기술"),
    ("problem_statement", "고객 문제"),
    ("solution_summary", "솔루션"),
)

KEY_INPUT_ORDER = (
    ("has_mvp", "시제품"),
    ("technical_validation", "기술 검증"),
    ("market_validation", "고객 검증"),
    ("price_validation", "가격 반응"),
    ("funding", "자금·예산"),
)

INPUT_TO_CRITERIA = {
    "has_mvp": ("execution_readiness",),
    "technical_validation": ("tech_readiness",),
    "market_validation": ("market",),
    "price_validation": ("business_model", "market"),
    "funding": ("execution_readiness",),
}

NONE_FALSE_PATHS = {
    "has_mvp",
    "has_funding_need",
    "program_opt_in",
}

NONE_FALSE_SUFFIXES = (
    ".tested",
    ".validated",
    ".price_validated",
    ".blocking_next_step",
    ".test_path_ready",
)

UNVERIFIED_EXACT = {
    "미검증",
    "미보유",
    "미시험",
    "미시험 (필수 시험 필요)",
    "필수 시험 필요",
    "필수 검증 필요",
    "미확인",
}

PENDING_TIPS = {
    "market": "첫 고객 반응 확인 여부를",
    "differentiation": "남은 특허 후보와 경쟁 대안 비교를",
    "tech_readiness": "핵심 기능 시험 여부를",
    "business_model": "수익모델과 가격 검증 여부를",
    "execution_readiness": "시제품 보유 여부와 같은 기간의 예상 비용·예산을",
}


def _is_number(val):
    return isinstance(val, (int, float)) and not isinstance(val, bool)


def _round_num(val, digits=2):
    if not _is_number(val):
        return None
    rounded = round(float(val), digits)
    if rounded.is_integer():
        return int(rounded)
    return rounded


def _excerpt(value, size=38):
    text = " ".join(str(value or "").split())
    if not text:
        return "미입력"
    if len(text) > size:
        return text[: size - 1] + "…"
    return text


def _has_batchim(word):
    if not word:
        return False
    ch = word[-1]
    code = ord(ch)
    if 0xAC00 <= code <= 0xD7A3:
        return (code - 0xAC00) % 28 != 0
    return False


def _josa(word, with_batchim, without_batchim):
    return with_batchim if _has_batchim(word) else without_batchim


def _join_with_wa(labels):
    clean = [str(label).strip() for label in labels if str(label).strip()]
    if not clean:
        return ""
    if len(clean) == 1:
        return clean[0]
    first = clean[0]
    return f"{first}{_josa(first, '과', '와')} {clean[1]}"


def find_previous_completed_report(report):
    """Return latest completed report from a strictly lower version_no of the same idea."""
    if report is None:
        return None
    version = getattr(report, "idea_version", None)
    if version is None:
        return None
    from analyses.models import AnalysisReport

    return (
        AnalysisReport.objects.filter(
            idea_version__idea_id=version.idea_id,
            idea_version__version_no__lt=version.version_no,
            status=AnalysisReport.Status.COMPLETED,
            track_b_status=AnalysisReport.TrackBStatus.COMPLETED,
        )
        .select_related("idea_version")
        .order_by("-idea_version__version_no", "-created_at", "-pk")
        .first()
    )


def _answer(responses, path):
    if not isinstance(responses, dict):
        return None
    item = responses.get(path)
    if item is None and path == "funding.expected_cost":
        item = responses.get("funding.estimated_cost")
    if not isinstance(item, dict):
        return None
    status = item.get("answer_status")
    if status == "ANSWERED":
        return item.get("value")
    if status == "NONE":
        if path == "funding.available_budget":
            return 0
        if path in NONE_FALSE_PATHS or path.endswith(NONE_FALSE_SUFFIXES):
            return False
    return None


def _get_idea_snapshot(report):
    handoff = getattr(report, "track_a_handoff", None)
    snap = handoff.get("idea") if isinstance(handoff, dict) else None
    idea_snap = dict(snap) if isinstance(snap, dict) else {}
    version = getattr(report, "idea_version", None)
    if version is not None:
        for key in (
            "problem_statement",
            "solution_summary",
            "target_customer",
            "core_technology",
            "revenue_model",
            "preparation_stage",
            "has_mvp",
            "has_funding_need",
        ):
            if key not in idea_snap:
                idea_snap[key] = getattr(version, key, None)
    return idea_snap


def _get_responses_snapshot(report):
    track_b = getattr(report, "track_b_result", None)
    if isinstance(track_b, dict):
        snap = track_b.get("input_snapshot")
        if isinstance(snap, dict) and isinstance(snap.get("responses"), dict):
            return snap["responses"]
    version = getattr(report, "idea_version", None)
    supp = getattr(version, "supplemental_inputs", None) if version is not None else None
    if isinstance(supp, dict) and isinstance(supp.get("responses"), dict):
        return supp["responses"]
    return {}


def _get_risks(report, override_risks=None):
    if override_risks is not None:
        return list(override_risks)
    track_b = getattr(report, "track_b_result", None)
    if isinstance(track_b, dict) and isinstance(track_b.get("risk_assessments"), list):
        return list(track_b["risk_assessments"])
    return []


def _extract_input_profile(report, *, risks=None):
    idea = _get_idea_snapshot(report)
    responses = _get_responses_snapshot(report)
    risk_rows = _get_risks(report, risks)
    risk_by_type = {
        row.get("risk_type"): row
        for row in risk_rows
        if isinstance(row, dict) and row.get("risk_type")
    }

    # 1. has_mvp
    mvp = _answer(responses, "has_mvp")
    if mvp is None and isinstance(idea.get("has_mvp"), bool):
        mvp = idea.get("has_mvp")
    stage = idea.get("preparation_stage")
    if mvp is True:
        mvp_text = "시제품 보유 (매출 발생)" if stage == "REVENUE" else "시제품 보유"
    elif mvp is False:
        mvp_text = "미보유"
    else:
        mvp_text = "미확인"

    # 2. technical_validation
    tested = _answer(responses, "technical_validation.tested")
    tech_blocking = _answer(responses, "technical_validation.blocking_next_step")
    tech_gap = _answer(responses, "technical_validation.remaining_gap")
    if tested is False:
        tech_text = "미시험 (필수 시험 필요)" if tech_blocking is True else "미시험"
    elif tested is True:
        if tech_gap == "NONE":
            tech_text = "이번 단계 시험 완료"
        elif tech_gap == "LIMITED_CHECKS":
            tech_text = "기본 시험 완료, 제한적 점검만 남음"
        elif tech_gap in ("CORE_UNTESTED", "REQUIRED_CONDITIONS") or tech_blocking is True:
            tech_text = "필수 시험 필요"
        else:
            tech_text = "초기 시험 진행"
    else:
        tech_text = "미확인"

    # 3. market_validation
    validated = _answer(responses, "market_validation.validated")
    market_gap = _answer(responses, "market_validation.remaining_gap")
    if validated is False:
        market_text = "미검증"
    elif validated is True:
        if market_gap == "NONE":
            market_text = "이번 단계 검증 완료"
        elif market_gap == "LIMITED_CHECKS":
            market_text = "초기 반응 확인, 일부 검증 남음"
        elif market_gap == "REQUIRED_VALIDATION":
            market_text = "필수 검증 필요"
        else:
            market_text = "초기 반응 확인"
    else:
        market_text = "미확인"

    # 4. price_validation
    price_core = _answer(responses, "market_validation.price_is_core")
    price_val = _answer(responses, "market_validation.price_validated")
    if price_core is False:
        price_text = "핵심 가정 아님"
    elif price_core is True and price_val is True:
        price_text = "가격 검증 완료"
    elif price_core is True and price_val is False:
        price_text = "미검증"
    elif price_val is True:
        price_text = "가격 검증 완료"
    elif price_val is False:
        price_text = "미검증"
    else:
        price_text = "미확인"

    # 5. funding
    funding_risk = risk_by_type.get("FUNDING_GAP") or {}
    funding_status = funding_risk.get("status")
    funding_metrics = funding_risk.get("metrics") if isinstance(funding_risk.get("metrics"), dict) else {}
    if funding_status == "NO_GAP_FOUND":
        funding_text = "가용 예산 내 준비 가능"
    elif funding_status == "CONFIRMED_GAP":
        shortfall = funding_metrics.get("shortfall_krw")
        if _is_number(shortfall) and shortfall > 0:
            funding_text = f"예산 부족 ({int(shortfall):,}원)"
        else:
            funding_text = "예산 부족"
    else:
        expected = _answer(responses, "funding.expected_cost")
        budget = _answer(responses, "funding.available_budget")
        has_need = _answer(responses, "has_funding_need")
        if has_need is None and isinstance(idea.get("has_funding_need"), bool):
            has_need = idea.get("has_funding_need")
        if _is_number(expected) and _is_number(budget):
            if expected <= budget:
                funding_text = "가용 예산 내 준비 가능"
            else:
                funding_text = f"예산 부족 ({int(expected - budget):,}원)"
        elif has_need is False:
            funding_text = "현재 예산으로 가능"
        elif has_need is True:
            funding_text = "자금 지원 필요 (금액 미산정)"
        else:
            funding_text = "미확인"

    key_inputs = {
        "has_mvp": mvp_text,
        "technical_validation": tech_text,
        "market_validation": market_text,
        "price_validation": price_text,
        "funding": funding_text,
    }
    text_inputs = {
        field: " ".join(str(idea.get(field) or "").split())
        for field, _ in TEXT_FIELDS
    }
    return key_inputs, text_inputs


def _snapshot_from_report(report, *, scores_override=None, overall_override=None, risks_override=None):
    score_map = scores_override if isinstance(scores_override, dict) else (
        report.score_breakdown if isinstance(report.score_breakdown, dict) else {}
    )
    raw_overall = (
        overall_override
        if overall_override is not None or scores_override is not None
        else report.overall_score
    )
    overall_val = _round_num(raw_overall, 0) if _is_number(raw_overall) else None
    key_inputs, text_inputs = _extract_input_profile(report, risks=risks_override)
    return {
        "version_no": report.idea_version.version_no,
        "report_id": report.pk,
        "overall_score": overall_val,
        "scores": {
            key: _round_num(score_map.get(key), 2) if _is_number(score_map.get(key)) else None
            for key, _, _ in CRITERIA
        },
        "inputs": key_inputs,
        "text_inputs": text_inputs,
    }


def _extract_persisted_snapshots(report):
    market = getattr(report, "market_tech_analysis", None)
    if not isinstance(market, dict):
        return []
    vr = market.get("version_review")
    if not isinstance(vr, dict):
        return []
    raw_list = vr.get("history")
    if not isinstance(raw_list, list):
        raw_list = vr.get("versions")
    if not isinstance(raw_list, list):
        return []
    result = []
    for item in raw_list:
        if (
            isinstance(item, dict)
            and isinstance(item.get("version_no"), int)
            and not isinstance(item.get("version_no"), bool)
            and isinstance(item.get("scores"), dict)
        ):
            result.append(
                {
                    "version_no": item["version_no"],
                    "report_id": item.get("report_id"),
                    "overall_score": _round_num(item.get("overall_score"), 0)
                    if _is_number(item.get("overall_score"))
                    else None,
                    "scores": {
                        key: _round_num(item["scores"].get(key), 2)
                        if _is_number(item["scores"].get(key))
                        else None
                        for key, _, _ in CRITERIA
                    },
                    "inputs": dict(item.get("inputs") or {}),
                    "text_inputs": dict(item.get("text_inputs") or {}),
                }
            )
    return result


def collect_prior_snapshots(report):
    """Collect ascending snapshots for all prior versions, preserving deleted ones from saved history."""
    if report is None:
        return []
    version = getattr(report, "idea_version", None)
    if version is None:
        return []
    from analyses.models import AnalysisReport

    curr_v = version.version_no
    prior_reports = list(
        AnalysisReport.objects.filter(
            idea_version__idea_id=version.idea_id,
            idea_version__version_no__lt=curr_v,
            status=AnalysisReport.Status.COMPLETED,
            track_b_status=AnalysisReport.TrackBStatus.COMPLETED,
        )
        .select_related("idea_version")
        .order_by("idea_version__version_no", "created_at", "pk")
    )
    live_by_no = {}
    for rep in prior_reports:
        live_by_no[rep.idea_version.version_no] = rep

    merged = {}
    # Seed from persisted history of the highest live prior report (preserves deleted earlier versions)
    if live_by_no:
        highest_prior = live_by_no[max(live_by_no)]
        for snap in _extract_persisted_snapshots(highest_prior):
            if snap["version_no"] < curr_v:
                merged[snap["version_no"]] = snap

    # Also seed from earlier completed reports of the same curr_version_no (preserves deleted v1 on force_refresh)
    same_ver_qs = (
        AnalysisReport.objects.filter(
            idea_version__idea_id=version.idea_id,
            idea_version__version_no=curr_v,
            status=AnalysisReport.Status.COMPLETED,
            track_b_status=AnalysisReport.TrackBStatus.COMPLETED,
        )
        .order_by("-created_at", "-pk")
    )
    if report.pk:
        same_ver_qs = same_ver_qs.exclude(pk=report.pk)
    prev_same_ver = same_ver_qs.first()
    if prev_same_ver is not None:
        for snap in _extract_persisted_snapshots(prev_same_ver):
            if snap["version_no"] < curr_v:
                merged.setdefault(snap["version_no"], snap)

    # Prefer live DB snapshots when present
    for v_no, rep in live_by_no.items():
        merged[v_no] = _snapshot_from_report(rep)

    return [merged[v_no] for v_no in sorted(merged)]


def _is_unverified_value(val):
    text = str(val or "")
    return text in UNVERIFIED_EXACT or text.startswith("예산 부족")


def _select_input_changes(visible_snaps, score_rows):
    n = len(visible_snaps)
    excerpt_len = 38 if n <= 2 else (28 if n == 3 else 22)
    rows = []

    # Priority 1: Key evaluation inputs that changed anywhere across visible_snaps
    for key, label in KEY_INPUT_ORDER:
        values = [str((snap.get("inputs") or {}).get(key) or "미확인") for snap in visible_snaps]
        if len(set(values)) > 1:
            rows.append(
                {
                    "key": key,
                    "label": label,
                    "values": values,
                    "before": values[0],
                    "after": values[-1],
                    "changed": True,
                }
            )

    # Priority 2: Core text idea fields that changed across visible_snaps (cap total at 5)
    for key, label in TEXT_FIELDS:
        if len(rows) >= 5:
            break
        raw_values = [" ".join(str((snap.get("text_inputs") or {}).get(key) or "").split()) for snap in visible_snaps]
        if len(set(raw_values)) > 1:
            values = [_excerpt(v, excerpt_len) for v in raw_values]
            rows.append(
                {
                    "key": key,
                    "label": label,
                    "values": values,
                    "before": values[0],
                    "after": values[-1],
                    "changed": True,
                }
            )

    # Priority 3: If fewer than 3 rows, include 1~2 unchanged limiting/unverified key inputs
    if len(rows) < 3:
        included = {row["key"] for row in rows}
        weak_criteria = {
            row["key"]
            for row in score_rows
            if row["curr"] is None or row["curr"] <= 50
        }
        candidates = []
        for idx, (key, label) in enumerate(KEY_INPUT_ORDER):
            if key in included:
                continue
            values = [str((snap.get("inputs") or {}).get(key) or "미확인") for snap in visible_snaps]
            curr_val = values[-1]
            if not _is_unverified_value(curr_val):
                continue
            linked_weak = any(c in weak_criteria for c in INPUT_TO_CRITERIA.get(key, ()))
            priority = (0 if linked_weak else 1, 0 if curr_val != "미확인" else 1, idx)
            candidates.append((priority, key, label, values))
        candidates.sort(key=lambda item: item[0])
        for _, key, label, values in candidates:
            if len(rows) >= 3:
                break
            rows.append(
                {
                    "key": key,
                    "label": label,
                    "values": values,
                    "before": values[0],
                    "after": values[-1],
                    "changed": False,
                }
            )
    return rows[:5]


def _build_headline(first_v, curr_v, visible_count, overall_status, prev_score, curr_score, input_changes, contributions):
    changed_inputs = [row["label"] for row in input_changes if row["changed"]][:2]
    if changed_inputs:
        noun = _join_with_wa(changed_inputs)
        action = f"{noun}{_josa(changed_inputs[-1], '을', '를')} 보완해 "
    elif contributions:
        top_labels = [row["label"] for row in contributions[:2]]
        noun = _join_with_wa(top_labels)
        action = f"{noun} 변화로 "
    else:
        action = f"v{first_v} 대비 입력과 근거를 반영해 "

    span = f"v{first_v}에서 v{curr_v}까지 " if visible_count >= 3 else ""

    if overall_status == "UP":
        return f"{span}{action}종합점수가 {prev_score}점에서 {curr_score}점이 됐습니다."
    if overall_status == "DOWN":
        return f"{span}{action}종합점수가 {prev_score}점에서 {curr_score}점으로 조정됐습니다."
    if overall_status == "SAME":
        return f"{span or f'v{first_v} 대비 '}종합점수가 {curr_score}점으로 유지됐습니다."
    if overall_status == "NEWLY_SCORED":
        return f"{span}{action}종합점수가 {curr_score}점으로 처음 산출됐습니다."
    if overall_status == "BECAME_PENDING":
        return f"{span}일부 검증 근거가 비어 종합점수가 {prev_score}점에서 보류로 전환됐습니다."
    return f"{span}일부 입력을 보완했지만 필수 근거가 남아 종합점수가 보류 중입니다."


def _build_subcopy(visible_snaps, omitted_version_nos, prev_overall, curr_overall):
    chain_label = " → ".join(f"v{s['version_no']}" for s in visible_snaps)
    omitted_count = len(omitted_version_nos)
    if omitted_count > 0:
        if omitted_count <= 2:
            omitted_labels = "·".join(f"v{v}" for v in omitted_version_nos)
            prefix = f"앞 {omitted_count}개 버전({omitted_labels})"
        else:
            prefix = f"앞 {omitted_count}개 버전"
        return (
            f"{prefix}을 생략하고 최근 {len(visible_snaps)}개 버전({chain_label})의 "
            "누적 변화를 비교했습니다."
        )
    if len(visible_snaps) >= 3:
        return (
            f"{chain_label} 누적 변화를 한눈에 비교했습니다. "
            "버전이 올라갈수록 어떤 영역의 변화가 종합점수에 반영됐는지 확인할 수 있습니다."
        )
    first_v, curr_v = visible_snaps[0]["version_no"], visible_snaps[-1]["version_no"]
    if prev_overall is not None and curr_overall is not None:
        return (
            f"v{first_v}과 v{curr_v}가 모두 평가를 마친 결과입니다. "
            "두 보고서의 영역별 점수를 비교하면 어떤 변화가 종합점수에 반영됐는지 알 수 있습니다."
        )
    return (
        f"v{first_v}과 v{curr_v}의 영역별 점수 및 입력 변화를 비교했습니다. "
        "보류된 영역의 근거를 채우면 종합점수 변화를 확인할 수 있습니다."
    )


def _build_unchanged_note(score_rows, curr_key):
    pending = [row for row in score_rows if row["curr"] is None]
    if pending:
        labels = "·".join(row["label"] for row in pending)
        tips = [PENDING_TIPS[row["key"]] for row in pending if row["key"] in PENDING_TIPS]
        tip_text = " ".join(tips[:2])
        if tip_text:
            body = f"{labels} 영역의 필수 근거가 아직 비어 있어 점수가 보류됐습니다. 다음 버전에는 {tip_text} 함께 남겨 주세요."
        else:
            body = f"{labels} 영역의 필수 근거가 아직 비어 있어 점수가 보류됐습니다. 빠진 검증 내용을 채워 다시 분석해 보세요."
        return {"title": "아직 바뀌지 않은 부분", "body": body}

    stalled_low = [
        row
        for row in score_rows
        if row["status"] == "SAME" and _is_number(row["curr"]) and row["curr"] <= 50
    ]
    if stalled_low:
        target = stalled_low[0]
        if len(stalled_low) == 1:
            score_text = f"{target['label']} 영역은 {target['curr']}점으로 유지됐습니다."
        else:
            names = _join_with_wa([r["label"] for r in stalled_low[:2]])
            same_score = all(r["curr"] == target["curr"] for r in stalled_low[:2])
            if same_score:
                score_text = f"{names} 영역은 각각 {target['curr']}점으로 유지됐습니다."
            else:
                parts = ", ".join(f"{r['label']} {r['curr']}점" for r in stalled_low[:2])
                score_text = f"{parts}으로 낮은 수준이 유지됐습니다."

        if any(r["key"] == "business_model" for r in stalled_low) and curr_key.get("price_validation") == "미검증":
            return {
                "title": "아직 바뀌지 않은 부분",
                "body": f"가격 반응을 확인하지 않아 {score_text} 다음 버전에는 가격을 제시한 상황과 고객 답변을 남기세요.",
            }
        if any(r["key"] == "market" for r in stalled_low) and curr_key.get("market_validation") in ("미검증", "미확인", "필수 검증 필요"):
            return {
                "title": "아직 바뀌지 않은 부분",
                "body": f"고객 수요 검증이 완료되지 않아 {score_text} 다음 버전에는 첫 고객에게 제안한 방식과 실제 반응을 남겨 보세요.",
            }
        if any(r["key"] == "tech_readiness" for r in stalled_low):
            return {
                "title": "아직 바뀌지 않은 부분",
                "body": f"핵심 기능 시험 근거가 부족해 {score_text} 다음 버전에는 시험 환경과 측정 결과를 구체적으로 남겨 보세요.",
            }
        if any(r["key"] == "execution_readiness" for r in stalled_low):
            return {
                "title": "아직 바뀌지 않은 부분",
                "body": f"시제품이나 같은 기간의 예산 검증이 비어 {score_text} 다음 버전에는 MVP 진행 상황과 예상 비용·가용 예산을 보완해 보세요.",
            }
        return {
            "title": "아직 바뀌지 않은 부분",
            "body": f"{score_text} 다음 버전에서 관련 근거와 검증 결과를 추가해 변화를 비교해 보세요.",
        }

    scored = [row for row in score_rows if _is_number(row["curr"])]
    min_val = min(row["curr"] for row in scored) if scored else 100
    if min_val < 100:
        weakest = [row for row in scored if row["curr"] == min_val]
        names = "·".join(row["label"] for row in weakest[:2])
        return {
            "title": "아직 바뀌지 않은 부분",
            "body": f"현재 가장 낮은 영역은 {names}({min_val}점)입니다. 다음 버전에서 해당 영역의 검증 자료를 보완하면 종합점수를 더 높일 수 있습니다.",
        }

    return {
        "title": "아직 바뀌지 않은 부분",
        "body": "5개 준비 영역이 모두 100점에 도달했습니다. 다음 단계에서는 실제 고객 결제와 반복 이용 지표로 사업 성과를 확인해 보세요.",
    }


def _compose_version_review(all_snaps):
    if len(all_snaps) < 2:
        return None
    omitted_snaps = all_snaps[:-MAX_VISIBLE_VERSIONS] if len(all_snaps) > MAX_VISIBLE_VERSIONS else []
    visible_snaps = all_snaps[-MAX_VISIBLE_VERSIONS:]
    omitted_version_nos = [s["version_no"] for s in omitted_snaps]

    base_snap = visible_snaps[0]
    curr_snap = visible_snaps[-1]
    prev_v = base_snap["version_no"]
    curr_v = curr_snap["version_no"]
    immediate_prev_snap = visible_snaps[-2]

    score_rows = []
    for key, label, weight in CRITERIA:
        points = [
            {
                "version_no": s["version_no"],
                "score": _round_num((s.get("scores") or {}).get(key), 2)
                if _is_number((s.get("scores") or {}).get(key))
                else None,
            }
            for s in visible_snaps
        ]
        prev_val = points[0]["score"]
        curr_val = points[-1]["score"]
        if prev_val is not None and curr_val is not None:
            delta = _round_num(curr_val - prev_val, 2)
            weighted_delta = _round_num((delta * weight) / 100.0, 2)
            status = "UP" if delta > 0 else ("DOWN" if delta < 0 else "SAME")
        elif prev_val is None and curr_val is not None:
            delta = None
            weighted_delta = None
            status = "NEWLY_SCORED"
        elif prev_val is not None and curr_val is None:
            delta = None
            weighted_delta = None
            status = "BECAME_PENDING"
        else:
            delta = None
            weighted_delta = None
            status = "STILL_PENDING"
        score_rows.append(
            {
                "key": key,
                "label": label,
                "weight": weight,
                "points": points,
                "prev": prev_val,
                "curr": curr_val,
                "delta": delta,
                "weighted_delta": weighted_delta,
                "status": status,
            }
        )

    prev_overall = base_snap["overall_score"]
    curr_overall = curr_snap["overall_score"]
    if prev_overall is not None and curr_overall is not None:
        score_delta = int(curr_overall - prev_overall)
        overall_status = "UP" if score_delta > 0 else ("DOWN" if score_delta < 0 else "SAME")
    elif prev_overall is None and curr_overall is not None:
        score_delta = None
        overall_status = "NEWLY_SCORED"
    elif prev_overall is not None and curr_overall is None:
        score_delta = None
        overall_status = "BECAME_PENDING"
    else:
        score_delta = None
        overall_status = "STILL_PENDING"

    if all(_is_number(row["weighted_delta"]) for row in score_rows):
        weighted_total = _round_num(sum(row["weighted_delta"] for row in score_rows), 2)
    else:
        weighted_total = None

    imm_prev_overall = immediate_prev_snap["overall_score"]
    immediate_score_delta = (
        int(curr_overall - imm_prev_overall)
        if len(visible_snaps) >= 3 and imm_prev_overall is not None and curr_overall is not None
        else None
    )

    changed_numeric = [
        (idx, row)
        for idx, row in enumerate(score_rows)
        if _is_number(row["delta"]) and row["delta"] != 0
    ]
    changed_numeric.sort(key=lambda item: (-abs(item[1]["weighted_delta"]), item[0]))

    contributions = [
        {
            "key": row["key"],
            "label": row["label"],
            "weight": row["weight"],
            "prev": row["prev"],
            "curr": row["curr"],
            "delta": row["delta"],
            "weighted_delta": row["weighted_delta"],
            "status": row["status"],
        }
        for _, row in changed_numeric[:2]
    ]
    if len(contributions) < 2:
        newly_scored_rows = [row for row in score_rows if row["status"] == "NEWLY_SCORED"]
        for row in newly_scored_rows:
            if len(contributions) >= 2:
                break
            contributions.append(
                {
                    "key": row["key"],
                    "label": row["label"],
                    "weight": row["weight"],
                    "prev": None,
                    "curr": row["curr"],
                    "delta": None,
                    "weighted_delta": _round_num((row["curr"] * row["weight"]) / 100.0, 2),
                    "status": row["status"],
                    "newly_scored": True,
                }
            )
    numeric_contrib_count = sum(1 for c in contributions if not c.get("newly_scored"))
    other_changed_count = max(0, len(changed_numeric) - numeric_contrib_count)

    input_changes = _select_input_changes(visible_snaps, score_rows)
    headline = _build_headline(
        prev_v,
        curr_v,
        len(visible_snaps),
        overall_status,
        prev_overall,
        curr_overall,
        input_changes,
        contributions,
    )
    subcopy = _build_subcopy(visible_snaps, omitted_version_nos, prev_overall, curr_overall)
    unchanged_note = _build_unchanged_note(score_rows, curr_snap.get("inputs") or {})

    return {
        "max_visible": MAX_VISIBLE_VERSIONS,
        "total_version_count": len(all_snaps),
        "omitted_count": len(omitted_version_nos),
        "omitted_version_nos": omitted_version_nos,
        "versions": visible_snaps,
        "history": all_snaps[-MAX_STORED_HISTORY:],
        "prev_version_no": prev_v,
        "immediate_prev_version_no": immediate_prev_snap["version_no"],
        "curr_version_no": curr_v,
        "prev_report_id": base_snap.get("report_id"),
        "headline": headline,
        "subcopy": subcopy,
        "overall": {
            "prev_score": prev_overall,
            "curr_score": curr_overall,
            "score_delta": score_delta,
            "weighted_delta": weighted_total,
            "immediate_prev_score": imm_prev_overall,
            "immediate_score_delta": immediate_score_delta,
            "status": overall_status,
        },
        "scores": score_rows,
        "contributions": contributions,
        "other_changed_count": other_changed_count,
        "input_changes": input_changes,
        "unchanged_note": unchanged_note,
    }


def build_cumulative_version_review(
    curr_report,
    *,
    curr_scores=None,
    curr_overall=None,
    curr_risks=None,
):
    """Build cumulative version review comparing all retained prior versions up to curr_report."""
    prior_snaps = collect_prior_snapshots(curr_report)
    if not prior_snaps:
        return None
    curr_snap = _snapshot_from_report(
        curr_report,
        scores_override=curr_scores,
        overall_override=curr_overall,
        risks_override=curr_risks,
    )
    return _compose_version_review(prior_snaps + [curr_snap])


def build_version_review(
    curr_report,
    prev_report,
    *,
    curr_scores=None,
    curr_overall=None,
    curr_risks=None,
):
    """Build deterministic version-over-version review dict comparing prev_report -> curr_report."""
    if curr_report is None or prev_report is None:
        return None
    prev_snap = _snapshot_from_report(prev_report)
    curr_snap = _snapshot_from_report(
        curr_report,
        scores_override=curr_scores,
        overall_override=curr_overall,
        risks_override=curr_risks,
    )
    return _compose_version_review([prev_snap, curr_snap])


def resolve_version_review(report):
    """Return persisted cumulative snapshot or compute fallback for pre-existing v2+ reports."""
    from analyses.models import AnalysisReport

    if (
        report is None
        or report.status != AnalysisReport.Status.COMPLETED
        or report.track_b_status != AnalysisReport.TrackBStatus.COMPLETED
    ):
        return None
    market = report.market_tech_analysis
    saved = market.get("version_review") if isinstance(market, dict) else None
    if (
        isinstance(saved, dict)
        and isinstance(saved.get("versions"), list)
        and len(saved["versions"]) >= 2
        and "scores" in saved
        and "overall" in saved
    ):
        return saved
    computed = build_cumulative_version_review(report)
    if computed is not None:
        return computed
    if isinstance(saved, dict) and "scores" in saved and "overall" in saved:
        return saved
    return None
