"""Deterministic startup positioning (embedding 4-quadrant) and answer fidelity scoring."""
from functools import lru_cache
import json
import math
from pathlib import Path

import numpy as np

from .ai_client import is_valid_embedding

ROOT = Path(__file__).resolve().parents[3]
DEFAULT_BUNDLE_DIR = ROOT / "data" / "processed" / "startups"

STATUS_BONUS = {"ACQUIRED": 1.0, "ACTIVE": 0.72, "UNKNOWN": 0.42, "INACTIVE": 0.15}
ARCHETYPES = {
    ("high", "high"): ("사업화 도약형", "차별화 여지와 실행 준비도가 모두 평균 이상인 구간입니다."),
    ("low", "high"): ("경쟁 돌파형", "준비도는 높지만 유사 기업이 밀집한 영역이라 뾰족한 차별화가 핵심입니다."),
    ("high", "low"): ("블루오션 탐색형", "경쟁 밀집도는 낮지만 고객·기술·자금 검증을 채워 실행력을 높여야 합니다."),
    ("low", "low"): ("기초 다지기형", "유사 서비스와 핵심 검증을 먼저 다지며 작은 실험부터 시작하는 구간입니다."),
}


@lru_cache(maxsize=1)
def _benchmark_context():
    npz_path = DEFAULT_BUNDLE_DIR / "company_embeddings.npz"
    json_path = DEFAULT_BUNDLE_DIR / "startups.json"
    if not npz_path.exists() or not json_path.exists():
        return None
    try:
        items = json.loads(json_path.read_text(encoding="utf-8"))
        with np.load(npz_path, allow_pickle=False) as archive:
            emb = archive["embeddings"].astype(np.float32)
        norms = np.linalg.norm(emb, axis=1, keepdims=True)
        emb_norm = emb / np.maximum(norms, 1e-8)
        sim = emb_norm @ emb_norm.T
        np.fill_diagonal(sim, -1.0)
        top5 = np.sort(sim, axis=1)[:, -5:].mean(axis=1)
        top5_mean = float(top5.mean())
        top5_std = float(top5.std()) or 0.05
        xs = np.clip(2.5 + (top5_mean - top5) / top5_std * 0.85, 0.4, 4.7)

        raw_y = []
        for row in items:
            fields = [
                str(row.get(k) or "").strip()
                for k in ("structured_customer", "structured_problem", "structured_tech", "structured_bm")
            ]
            present = sum(bool(f) for f in fields) / 4.0
            detail = min(math.log1p(sum(len(f) for f in fields)) / math.log1p(120), 1.0)
            maturity = STATUS_BONUS.get(row.get("operating_status"), 0.35)
            raw_y.append(0.35 * present + 0.30 * detail + 0.35 * maturity)
        raw_y = np.asarray(raw_y, dtype=np.float32)
        y_mean_raw = float(raw_y.mean())
        y_std_raw = float(raw_y.std()) or 0.15
        ys = np.clip(2.5 + (raw_y - y_mean_raw) / y_std_raw * 0.85, 0.4, 4.7)
        return {
            "emb_norm": emb_norm,
            "total": int(len(items)),
            "top5_mean": top5_mean,
            "top5_std": top5_std,
            "mean_x": round(float(xs.mean()), 2),
            "mean_y": round(float(ys.mean()), 2),
        }
    except Exception:
        return None


def _clip(value, low=0.4, high=4.7):
    return round(float(max(low, min(high, value))), 2)


def compute_positioning(idea_version, scores, similar_companies=None):
    """Map an idea onto the 1,091-startup (differentiation, readiness) 0~5 quadrant."""
    ctx = _benchmark_context()
    mean_x = ctx["mean_x"] if ctx else 2.5
    mean_y = ctx["mean_y"] if ctx else 2.5
    sample_count = ctx["total"] if ctx else 0
    top5_mean = ctx["top5_mean"] if ctx else 0.5457
    top5_std = ctx["top5_std"] if ctx else 0.0456

    source = "fallback"
    vector = getattr(idea_version, "embedding_vector", None) if idea_version is not None else None
    if ctx is not None and is_valid_embedding(vector, expected_dim=ctx["emb_norm"].shape[1]):
        vec = np.asarray(vector, dtype=np.float32)
        vec = vec / max(float(np.linalg.norm(vec)), 1e-8)
        sims = ctx["emb_norm"] @ vec
        user_top5 = float(np.sort(sims)[-5:].mean())
        x = _clip(2.5 + (top5_mean - user_top5) / top5_std * 0.85)
        source = "embedding"
    else:
        sims = [
            float(c.get("similarity_score", 0.0))
            for c in (similar_companies or [])
            if isinstance(c, dict) and c.get("similarity_score") is not None
        ]
        if sims:
            max_sim = max(sims)
            # Higher similarity to existing companies lowers differentiation.
            x = _clip(4.2 - max_sim * 3.0)
        else:
            x = _clip(3.2)

    score_vals = []
    for key in ("market", "differentiation", "tech_readiness", "business_model", "execution_readiness"):
        v = (scores or {}).get(key)
        score_vals.append(float(v) if isinstance(v, (int, float)) else 35.0)
    avg_score = sum(score_vals) / len(score_vals) if score_vals else 35.0
    # Slight specificity bonus based on filled core idea fields.
    spec_fields = 0
    if idea_version is not None:
        for field in ("problem_statement", "solution_summary", "target_customer", "core_technology", "revenue_model"):
            if len(str(getattr(idea_version, field, "") or "").strip()) >= 8:
                spec_fields += 1
    y_raw = (avg_score / 100.0) * 3.9 + (spec_fields / 5.0) * 0.8
    y = _clip(y_raw)

    delta_x = round(x - mean_x, 1)
    delta_y = round(y - mean_y, 1)
    key = ("high" if x >= mean_x else "low", "high" if y >= mean_y else "low")
    archetype, archetype_desc = ARCHETYPES[key]
    return {
        "x": x,
        "y": y,
        "mean_x": mean_x,
        "mean_y": mean_y,
        "delta_x": delta_x,
        "delta_y": delta_y,
        "sample_count": sample_count,
        "archetype": archetype,
        "archetype_desc": archetype_desc,
        "source": source,
    }


def _text_score(text, full_len=40, mid_len=15):
    length = len(str(text or "").strip())
    if length >= full_len:
        return 20
    if length >= mid_len:
        return 14
    if length >= 5:
        return 8
    return 0


def _answered_count(responses, prefix):
    count = 0
    for k, v in (responses or {}).items():
        if k.startswith(prefix) and isinstance(v, dict) and v.get("answer_status") == "ANSWERED":
            count += 1
    return count


def compute_answer_fidelity(idea_fields, responses):
    """Score input specificity across 5 parts (0~20 each, total 0~100, threshold 60)."""
    idea = idea_fields or {}
    resp = responses or {}

    p_solution = _text_score(idea.get("solution_summary"), full_len=45, mid_len=20)
    p_customer = round(
        (_text_score(idea.get("target_customer"), full_len=18, mid_len=8)
         + _text_score(idea.get("problem_statement"), full_len=40, mid_len=15)) / 2
    )
    p_tech_bm = round(
        (_text_score(idea.get("core_technology"), full_len=20, mid_len=8)
         + _text_score(idea.get("revenue_model"), full_len=10, mid_len=5)) / 2
    )

    funding_n = _answered_count(resp, "funding.")
    mvp_answered = 1 if idea.get("has_mvp") is not None else 0
    p_exec = min(20, mvp_answered * 6 + min(funding_n, 4) * 3.5)
    p_exec = int(round(p_exec))

    val_n = _answered_count(resp, "market_validation.") + _answered_count(resp, "technical_validation.")
    p_val = min(20, val_n * 4)

    def _level(s):
        return "충실" if s >= 16 else "보통" if s >= 10 else "보완 필요"

    parts = [
        {"key": "solution", "label": "아이디어·솔루션", "score": p_solution, "max": 20, "level": _level(p_solution)},
        {"key": "customer", "label": "고객·문제", "score": p_customer, "max": 20, "level": _level(p_customer)},
        {"key": "tech_bm", "label": "핵심 기술·수익", "score": p_tech_bm, "max": 20, "level": _level(p_tech_bm)},
        {"key": "execution", "label": "자금·MVP 준비", "score": p_exec, "max": 20, "level": _level(p_exec)},
        {"key": "validation", "label": "시장·기술 검증", "score": p_val, "max": 20, "level": _level(p_val)},
    ]
    total = int(sum(p["score"] for p in parts))
    threshold = 60
    return {
        "score": total,
        "threshold": threshold,
        "low_confidence": total <= threshold,
        "parts": parts,
    }
