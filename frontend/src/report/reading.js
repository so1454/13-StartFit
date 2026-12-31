// The report interprets the saved evaluation. It never decides eligibility or assigns scores.
import { BENCHMARK_STATS } from "./startupBenchmark.js";

export function excerpt(value, size = 105) {
  const text = String(value ?? "")
    .replace(/\s+/g, " ")
    .trim();
  const chars = Array.from(text);
  return chars.length > size ? chars.slice(0, size - 1).join("") + "…" : text;
}
export function programCopy(p) {
  const topics = p.matched_topics?.join(" · ");
  return {
    summary:
      excerpt(p.support_summary, 110) || "지원 내용은 원문에서 확인하세요.",
    reason:
      p.match_reason ||
      (topics
        ? "아이디어와 공고의 공통 주제는 " + topics + "입니다."
        : "추천 근거가 저장되지 않았습니다."),
    target: excerpt(p.application_target, 90) || "원문 확인 필요",
  };
}
const actions = {
  FUNDING_GAP:
    "앱·설비 전체를 만들기 전에 오픈채팅·폼 등 수동 운영으로 비용을 아끼고 핵심 지출부터 우선 집행해 보세요.",
  MARKET_VALIDATION_GAP:
    "설문 대신 실제 결제나 예약 제안을 첫 고객 몇 곳에게 먼저 건네 반응과 거절 이유를 들어보세요.",
  TECH_VALIDATION_GAP:
    "전체를 다 만들기 전에 가장 실패하기 쉬운 사용 조건만 작게 시범 테스트해 보세요.",
  COMPETITION_OVERLAP:
    "고객이 지금 쓰는 대안보다 시간·비용·편의 중 한 가지가 확실히 나은지 직접 비교해 보세요.",
  TECH_DIFF_REVIEW:
    "겹치는 특허 단계는 피하고 고객이 체감하는 서비스 흐름에서 차별 포인트를 만들어 보세요.",
};
export function friendlyFact(row) {
  if (
    row.risk_type === "FUNDING_GAP" &&
    row.status === "CONFIRMED_GAP" &&
    row.metrics?.shortfall_krw > 0
  )
    return (
      "계획한 기간에 필요한 비용이 가용 예산보다 " +
      row.metrics.shortfall_krw.toLocaleString("ko-KR") +
      "원 많습니다."
    );
  const raw = String(row.evidence_fact || "").trim();
  const map = {
    "시험 여부만으로 검증 완료나 심각도 완화를 판단하지 않아요.":
      "기본 동작은 확인했지만, 실제 사용 환경과 예외 상황 검증이 더 필요합니다.",
    "반응이 좋았다는 설명만으로 충분한 고객 검증이라고 판단하지 않아요.":
      "인터뷰 반응은 확인했지만, 실제 결제나 반복 이용 여부는 아직 검증 전입니다.",
    "고객 반응을 확인하지 않았다는 응답은 있지만 첫 고객군·문제·접근 경로가 더 필요해요.":
      "아직 실제 고객 반응을 확인하기 전입니다. 첫 타깃 고객과 만날 경로를 먼저 좁혀 보세요.",
    "현재 단계에 필요한 핵심 기능의 범위를 확인해야 해요.":
      "실제 환경 시험 전 단계입니다. 꼭 필요한 최소 기능부터 좁혀 보세요.",
    "조사 범위에서 유사도가 높은 운영 기업은 확인되지 않았습니다. 다른 경쟁사가 있을 수 있습니다.":
      "현재 기업 DB에서 핵심 기능이 크게 겹치는 운영 기업은 찾지 못했습니다. 실제 시장의 대안 서비스와 직접 비교해 보세요.",
  };
  if (map[raw]) return map[raw];
  return raw
    .replace(/\s*기능 차별화 검토이며 법적 침해 여부의 판단이 아니에요\.?/g, "")
    .trim();
}
export function riskAction(row, suggestions) {
  if (row.status === "NO_GAP_FOUND") return "";
  const advice = suggestions?.[row.risk_type];
  if (advice?.method && advice.observe)
    return advice.method + " " + advice.observe;
  if (row.status !== "CONFIRMED_GAP")
    return row.risk_type === "TECH_DIFF_REVIEW"
      ? "검토가 끝나지 않은 특허 후보와 조회 범위를 먼저 확인하세요."
      : "빠진 자료를 확인한 뒤 새 버전에서 다시 평가하세요.";
  return actions[row.risk_type] || "실행 계획에서 다음 과제를 확인하세요.";
}
// Keep the analysis snapshot intact. Extract only complete prose sentences;
// never strip embedded product names, numeric conditions or technical acronyms.
function koreanExcerpt(value) {
  if (typeof value !== "string" || !/[가-힣]/u.test(value)) return value;
  const parts = value.split(/(?<=[.!?])\s+|\n+/u);
  const selected = parts.filter(
    (part) =>
      !(
        /^[A-Za-z][A-Za-z ,'-]+[.!?]$/u.test(part.trim()) &&
        (part.match(/\b[a-z]{2,}\b/g) || []).length >= 3
      ),
  );
  return selected.length === parts.length ? value : selected.join(" ");
}

function textFidelity(text, fullLen = 40, midLen = 15) {
  const len = String(text || "").trim().length;
  if (len >= fullLen) return 20;
  if (len >= midLen) return 14;
  if (len >= 5) return 8;
  return 0;
}

export function buildFidelity(r, m) {
  const saved = r.market_tech_analysis?.answer_fidelity;
  if (saved && Array.isArray(saved.parts) && typeof saved.score === "number") {
    return saved;
  }
  const idea = m.idea || {};
  const pSolution = textFidelity(idea.solution_summary, 45, 20);
  const pCustomer = Math.round(
    (textFidelity(idea.target_customer, 18, 8) +
      textFidelity(idea.problem_statement, 40, 15)) /
      2,
  );
  const pTechBm = Math.round(
    (textFidelity(idea.core_technology, 20, 8) +
      textFidelity(idea.revenue_model, 10, 5)) /
      2,
  );
  const funding = m.risks.find((x) => x.risk_type === "FUNDING_GAP");
  const pExec =
    (idea.has_mvp != null ? 8 : 0) +
    (funding && funding.status !== "NEEDS_REVIEW" ? 12 : 4);
  const market = m.risks.find((x) => x.risk_type === "MARKET_VALIDATION_GAP");
  const tech = m.risks.find((x) => x.risk_type === "TECH_VALIDATION_GAP");
  const pVal =
    (market && market.status !== "NEEDS_REVIEW" ? 10 : 4) +
    (tech && tech.status !== "NEEDS_REVIEW" ? 10 : 4);
  const level = (s) => (s >= 16 ? "충실" : s >= 10 ? "보통" : "보완 필요");
  const parts = [
    { key: "solution", label: "아이디어·솔루션", score: pSolution, max: 20, level: level(pSolution) },
    { key: "customer", label: "고객·문제", score: pCustomer, max: 20, level: level(pCustomer) },
    { key: "tech_bm", label: "핵심 기술·수익", score: pTechBm, max: 20, level: level(pTechBm) },
    { key: "execution", label: "자금·MVP 준비", score: pExec, max: 20, level: level(pExec) },
    { key: "validation", label: "시장·기술 검증", score: pVal, max: 20, level: level(pVal) },
  ];
  const score = parts.reduce((sum, p) => sum + p.score, 0);
  const threshold = 60;
  return { score, threshold, low_confidence: score <= threshold, parts };
}

const ARCHETYPES = {
  "high:high": ["사업화 도약형", "차별화 여지와 실행 준비도가 모두 평균 이상인 구간입니다."],
  "low:high": ["경쟁 돌파형", "준비도는 높지만 유사 기업이 밀집한 영역이라 뾰족한 차별화가 핵심입니다."],
  "high:low": ["블루오션 탐색형", "경쟁 밀집도는 낮지만 고객·기술·자금 검증을 채워 실행력을 높여야 합니다."],
  "low:low": ["기초 다지기형", "유사 서비스와 핵심 검증을 먼저 다지며 작은 실험부터 시작하는 구간입니다."],
};

export function buildPositioning(r, m) {
  const saved = r.market_tech_analysis?.positioning;
  if (
    saved &&
    Number.isFinite(saved.x) &&
    Number.isFinite(saved.y) &&
    saved.archetype
  ) {
    return saved;
  }
  const meanX = BENCHMARK_STATS.meanX || 2.5;
  const meanY = BENCHMARK_STATS.meanY || 2.5;
  const clip = (v) => Math.round(Math.max(0.4, Math.min(4.7, v)) * 100) / 100;
  const sims = (m.companies || [])
    .map((c) => Number(c.similarity_score))
    .filter((v) => Number.isFinite(v));
  const x = sims.length ? clip(4.2 - Math.max(...sims) * 3.0) : 3.2;
  const avgScore =
    m.scores.reduce((sum, s) => sum + (s.value ?? 35), 0) / m.scores.length;
  const specFields = [
    m.idea.problem_statement,
    m.idea.solution_summary,
    m.idea.target_customer,
    m.idea.core_technology,
    m.idea.revenue_model,
  ].filter((v) => String(v || "").trim().length >= 8).length;
  const y = clip((avgScore / 100) * 3.9 + (specFields / 5) * 0.8);
  const delta_x = Math.round((x - meanX) * 10) / 10;
  const delta_y = Math.round((y - meanY) * 10) / 10;
  const key = (x >= meanX ? "high" : "low") + ":" + (y >= meanY ? "high" : "low");
  const [archetype, archetype_desc] = ARCHETYPES[key];
  return {
    x,
    y,
    mean_x: meanX,
    mean_y: meanY,
    delta_x,
    delta_y,
    sample_count: BENCHMARK_STATS.total,
    archetype,
    archetype_desc,
    source: "fallback",
  };
}

function buildBmMetrics(r, m, displayIdea) {
  const saved = r.market_tech_analysis?.bm_metrics || {};
  const sol = excerpt(displayIdea.solution_summary, 30);
  const cus = excerpt(displayIdea.target_customer, 26);
  const prob = excerpt(displayIdea.problem_statement, 30);
  const rev = excerpt(displayIdea.revenue_model, 24);
  return {
    solution:
      saved.solution ||
      (sol
        ? "'" + sol + "'의 핵심 기능을 실제 사용자가 번거로움 없이 반복해서 쓰는지 확인해 봐야 합니다."
        : "핵심 기능을 실제 사용자가 번거로움 없이 반복해서 쓰는지 확인해 봐야 합니다."),
    target_customer:
      saved.target_customer ||
      (cus
        ? "'" + cus + "'에게 직접 제안했을 때 실제로 체험이나 문의를 신청하는지 살펴봐야 합니다."
        : "첫 타깃 고객에게 직접 제안했을 때 실제로 체험이나 문의를 신청하는지 살펴봐야 합니다."),
    problem:
      saved.problem ||
      (prob
        ? "고객이 '" + prob + "' 문제를 실제로 자주 겪어 비용을 쓸 만큼 절박한지 알아봐야 합니다."
        : "제시한 고객 문제가 일회성이 아니라 자주 반복되어 해결 의지가 있는지 알아봐야 합니다."),
    revenue_model:
      saved.revenue_model ||
      (rev
        ? "제안한 '" + rev + "' 조건을 요금 부담자에게 그대로 말했을 때 실제 결제로 이어지는지 검증해야 합니다."
        : "수익모델의 요금 부담자가 실제 금액을 지불할 의사가 있는지 먼저 검증해야 합니다."),
  };
}

function buildBmSummary(r, m, market, displayIdea) {
  const saved = r.market_tech_analysis?.bm_summary;
  if (saved) return saved;
  const rev = excerpt(displayIdea.revenue_model, 28);
  const cus = excerpt(displayIdea.target_customer, 28);
  const parts = [];
  if (cus && rev) {
    parts.push(
      cus + "을 대상으로 '" + rev + "' 구조는 명확하지만, 초기 고객이 실제로 지갑을 여는지가 핵심 검증 포인트입니다.",
    );
  }
  parts.push(market);
  return parts.join(" ");
}

function buildPageSummaries(r, m, market, conclusion, program) {
  const saved = r.market_tech_analysis?.page_summaries || {};
  const firstTask = m.coreTasks?.[0] || m.tasks[0];
  return {
    market:
      saved.market ||
      (m.scores[0]?.value == null
        ? "시장성 검증을 마치기 전에는 규모를 키우기보다 첫 고객의 실제 결제 반응을 먼저 확인하는 편이 안전합니다."
        : market),
    landscape:
      saved.landscape ||
      (m.companies.length
        ? "비교 기업 " +
          m.companies.length +
          "곳과 차별 포인트를 선명하게 긋고, 특허 후보의 중복 기능은 피해 설계해 보세요."
        : "내부 DB에서 직접 비교 기업은 찾지 못했지만, 고객이 지금 쓰는 대안 서비스와의 차이를 꼭 점검해 보세요."),
    risks:
      saved.risks ||
      (firstTask?.suggestion?.method
        ? "지금 가장 먼저 해볼 일은 '" +
          excerpt(firstTask.title, 24) +
          "'입니다. " +
          firstTask.suggestion.method
        : "확인된 리스크부터 가장 적은 비용으로 작게 검증하고, 결과가 나오면 다음 버전으로 업데이트해 보세요."),
    programs:
      saved.programs ||
      (m.programs.length
        ? "현재 추천된 " +
          m.programs.length +
          "개 공고 중 내 지역·업력·사업 유형과 맞는 공고부터 골라 마감일 전에 공식 원문과 자격 요건을 확인해 보세요."
        : program),
  };
}

export function friendlyEvidence(scoreItem, r, m) {
  const bm = scoreItem.key === "business_model";
  const exec = scoreItem.key === "execution_readiness";
  const diff = scoreItem.key === "differentiation";
  const rawList = scoreItem.proof || [];
  if (bm) {
    const row = rawList.find((x) => "price_is_core" in x);
    if (row) {
      const rawRev = String(row.fact || m.idea.revenue_model || "").trim();
      const hasRev = rawRev && rawRev !== "수익모델" && rawRev !== "수익모델 미확인";
      if (!hasRev) {
        return row.price_is_core === true && row.price_validated === true
          ? "핵심 가격 가정 검증은 확인됐지만 수익모델 설명이 아직 입력되지 않았습니다."
          : "수익모델이 아직 입력되지 않았고, 가격 검증 필요 여부도 확인되지 않았습니다.";
      }
      const rev = rawRev;
      if (row.price_is_core === true) {
        return row.price_validated === true
          ? "제시한 '" + rev + "' 구조와 핵심 가격 가정이 실제 검증을 통과했습니다."
          : "수익모델('" + rev + "')은 분명하지만, 핵심 가정인 가격 수용도에 대한 실제 고객 검증이 남아 있습니다.";
      }
      if (row.price_is_core === false) {
        return "수익모델('" + rev + "')이 명확하며 가격이 핵심 리스크 가정이 아니므로 사업모델 구체성 기준을 충족했습니다.";
      }
      return "수익모델('" + rev + "')은 입력됐지만 가격 검증 필요 여부는 아직 확인되지 않았습니다.";
    }
  }
  if (exec) {
    const funding = m.risks.find((x) => x.risk_type === "FUNDING_GAP");
    const mvpRow = rawList.find((x) => "has_mvp" in x);
    const pieces = [];
    if (mvpRow) {
      pieces.push(
        mvpRow.has_mvp === true
          ? "시제품(MVP)을 보유한 상태입니다."
          : mvpRow.has_mvp === false
            ? "아직 시제품(MVP) 제작 전 단계입니다."
            : "시제품(MVP) 보유 여부가 아직 확인되지 않았습니다.",
      );
    }
    if (funding) pieces.push(funding.display_fact || funding.evidence_fact);
    if (pieces.length) return pieces.join(" ");
  }
  if (diff) {
    const compText = m.companies.length
      ? "비교 가능한 운영 기업 " + m.companies.length + "곳의 중복 수준을 반영했습니다."
      : "내부 기업 DB에서 직접 겹치는 운영 기업은 확인되지 않았습니다.";
    const rel = r.patent_review_summary?.related_unique_count;
    const patText =
      rel != null
        ? "수집된 특허 초록 중 핵심 기능과 맞닿은 특허는 " + rel + "건입니다."
        : "특허 검토 결과가 아직 확정되지 않았습니다.";
    return compText + " " + patText;
  }
  const unique = [
    ...new Set(
      rawList
        .map((x) => friendlyFact({ evidence_fact: x.fact || "" }))
        .filter(Boolean),
    ),
  ];
  return unique.join(" · ") || "저장된 판단 근거를 확인하지 못했습니다.";
}

export function pendingExplanation(r, m) {
  if (r.overall_score != null) {
    return "현재 점수는 분석 시점의 준비 수준을 나타냅니다. 가장 점수가 낮은 영역부터 작은 실험으로 보완하고, 새 버전에서 변화 폭을 비교해 보세요.";
  }
  const pending = m.scores.filter((s) => s.value === null);
  const tips = [];
  for (const s of pending) {
    if (s.key === "market")
      tips.push("시장성(누구를 먼저 만나 어떤 반응을 확인했는지)");
    else if (s.key === "tech_readiness")
      tips.push("기술 준비도(핵심 기능을 어떤 조건으로 시험했는지)");
    else if (s.key === "differentiation")
      tips.push("차별성(남은 특허 후보 검토 및 경쟁 대안 비교)");
    else if (s.key === "business_model")
      tips.push("사업모델(수익 방식과 가격 검증 여부)");
    else if (s.key === "execution_readiness")
      tips.push("실행 준비도(MVP 보유 여부와 같은 기간의 예상 비용·예산)");
  }
  if (!tips.length)
    return "아직 평가에 필요한 일부 정보가 비어 있어 종합점수를 보류했습니다. 새 버전에서 빠진 항목을 보완한 뒤 다시 분석해 보세요.";
  return (
    "점수가 보류된 이유는 아직 확인되지 않은 핵심 영역이 있기 때문입니다. " +
    "다음 버전에서 " +
    tips.join(", ") +
    " 내용을 채워 다시 분석하면 종합점수를 바로 받아볼 수 있습니다."
  );
}

function hasBatchim(word) {
  const text = String(word || "").trim();
  if (!text) return false;
  const code = text.charCodeAt(text.length - 1);
  if (code >= 0xac00 && code <= 0xd7a3) return (code - 0xac00) % 28 !== 0;
  return false;
}

function josa(word, withBatchim, withoutBatchim) {
  return hasBatchim(word) ? withBatchim : withoutBatchim;
}

function trimScore(v) {
  const rounded = Number(Number(v).toFixed(2));
  return Number.isInteger(rounded) ? String(rounded) : String(rounded);
}

const shortCriterion = (label) =>
  String(label || "").replace(" 구체성", "").replace(" 준비도", "");

function buildPageHeadlines(r, m, { focus, related, pending, firstRatio, lastRatio }) {
  const scored = (m.scores || []).filter((s) => Number.isFinite(s.value));
  const pendingScores = (m.scores || []).filter((s) => s.value == null);

  // 01 종합 요약
  let overview;
  if (r.overall_score == null) {
    const names = pendingScores.map((s) => shortCriterion(s.label)).slice(0, 2).join("·");
    overview = names
      ? names + " 근거를 채우면 종합점수가 산출됩니다."
      : "핵심 검증 근거를 채우면 종합점수가 산출됩니다.";
  } else if (scored.length) {
    const max = Math.max(...scored.map((s) => s.value));
    const min = Math.min(...scored.map((s) => s.value));
    const best = shortCriterion(scored.find((s) => s.value === max)?.label);
    const weak = shortCriterion(scored.find((s) => s.value === min)?.label);
    if (max === min && max >= 75) {
      overview = "5개 영역이 모두 " + max + "점으로 고르게 준비됐습니다.";
    } else if (max >= 75 && min < max) {
      overview = best + josa(best, "은", "는") + " 갖춰졌지만, " + weak + " 보완이 먼저입니다.";
    } else {
      overview = "현재 종합점수는 " + r.overall_score + "점으로, " + weak + " 검증부터 시작해야 합니다.";
    }
  } else {
    overview = "현재 종합점수는 " + r.overall_score + "점입니다.";
  }

  // 02 시장과 고객
  const marketScore = m.scores?.[0]?.value ?? null;
  const bmScore = m.scores?.[3]?.value ?? null;
  const rising = m.series.length >= 2 && Number.isFinite(firstRatio) && Number.isFinite(lastRatio) && lastRatio > firstRatio;
  const falling = m.series.length >= 2 && Number.isFinite(firstRatio) && Number.isFinite(lastRatio) && lastRatio < firstRatio;
  let market;
  if (marketScore == null) {
    market = "검색 추이는 참고용이며, 첫 고객에게 직접 물어보는 것이 먼저입니다.";
  } else if (rising && bmScore != null && bmScore >= 100) {
    market = "검색 관심도는 올라가고 있고, 이제 반복 이용 확인이 남았습니다.";
  } else if (rising && (bmScore == null || bmScore < 100)) {
    market = "검색 관심도는 올라가고 있지만, 실제 가격 검증이 먼저입니다.";
  } else if (falling) {
    market = "검색 관심도가 주춤해 첫 고객의 실제 수요 확인이 중요합니다.";
  } else if (marketScore >= 75) {
    market = "초기 고객 반응은 확인했고, 이제 꾸준한 재구매를 볼 차례입니다.";
  } else {
    market = "아이디어 구조는 잡혔지만, 첫 고객의 실제 결제 반응이 필요합니다.";
  }

  // 03 경쟁 환경과 선행 특허
  const compCount = m.companies.length;
  let landscape;
  if (pending > 0) {
    landscape = "특허 후보 " + pending + "건의 검토가 남아 차별성 판단을 보류했습니다.";
  } else if (compCount > 0 && related != null && related > 0) {
    landscape = "유사 기업 " + compCount + "곳과 관련 특허 " + related + "건이 있어 차별화가 핵심입니다.";
  } else if (compCount > 0 && related === 0) {
    landscape = "유사 기업 " + compCount + "곳은 있지만, 겹치는 핵심 특허는 없었습니다.";
  } else if (compCount === 0 && related != null && related > 0) {
    landscape = "직접 겹치는 기업은 적지만, 관련 특허 " + related + "건은 피해 가야 합니다.";
  } else if (compCount === 0 && related === 0) {
    landscape = "직접 겹치는 기업과 특허는 적어, 기존 일상 대안과 비교해 보세요.";
  } else {
    landscape = "비교 기업과 선행 특허를 함께 보고 차별 포인트를 좁혀야 합니다.";
  }

  // 04 리스크와 실행 계획
  const highCount = m.risks.filter((x) => x.status === "CONFIRMED_GAP" && x.severity === "HIGH").length;
  const medCount = m.risks.filter((x) => x.status === "CONFIRMED_GAP" && x.severity === "MEDIUM").length;
  const lowCount = m.risks.filter((x) => x.status === "CONFIRMED_GAP" && x.severity === "LOW").length;
  const reviewCount = m.risks.filter((x) => x.status !== "NO_GAP_FOUND" && x.status !== "CONFIRMED_GAP").length;
  const focusName = focus?.name || "핵심 과제";
  let risks;
  if (highCount > 0) {
    risks = "고위험 리스크 " + highCount + "건이 있어 " + focusName + "부터 풀어야 합니다.";
  } else if (medCount > 0) {
    risks = "중간 리스크 " + medCount + "건이 확인돼 " + focusName + "부터 작게 검증해야 합니다.";
  } else if (lowCount > 0) {
    risks = "큰 위험은 줄었고, 남은 " + lowCount + "개 항목을 현장 실험으로 채울 단계입니다.";
  } else if (reviewCount > 0) {
    risks = "확인이 필요한 항목 " + reviewCount + "건의 근거부터 채워야 합니다.";
  } else {
    risks = "확인된 주요 리스크는 없고, 이제 현장 실행에 집중할 차례입니다.";
  }

  // 05 추천 지원사업
  const progCount = m.programs.length;
  const checked = r.program_discovery_summary?.checked_count;
  const recommended = r.program_discovery_summary?.recommended_count;
  let programs;
  if (progCount > 0) {
    programs = "지금 단계에 맞는 지원사업 " + progCount + "건을 추렸으니 조건부터 확인해 보세요.";
  } else if (r.program_discovery_summary?.status === "NOT_REQUESTED") {
    programs = "지원사업 추천은 건너뛰어, 필요할 때 새 버전에서 켤 수 있습니다.";
  } else if (checked > 0 && recommended === 0) {
    programs = "공고 " + checked + "건을 검토했지만 지금 조건에 맞는 모집 공고는 없었습니다.";
  } else {
    programs = "현재 추천된 지원사업이 없어 웹에서 조건과 요청 상태를 확인해 보세요.";
  }

  // 06/07 평가 방법과 자료 출처
  let method;
  if (r.overall_score == null) {
    method = pendingScores.length
      ? "필수 근거가 비어 있는 " + pendingScores.length + "개 영역 때문에 종합점수를 보류했습니다."
      : "필수 근거가 일부 비어 있어 종합점수 산출을 보류했습니다.";
  } else if (scored.length) {
    const withLost = scored.map((s) => ({
      label: s.label,
      lost: Number((((100 - s.value) * s.weight) / 100).toFixed(2)),
    }));
    const maxLost = Math.max(...withLost.map((x) => x.lost));
    if (maxLost === 0) {
      method = "5개 평가 영역 모두 만점으로 종합점수는 100점입니다.";
    } else {
      const top = withLost.filter((x) => x.lost === maxLost);
      if (top.length >= 2) {
        const a = top[0].label;
        const b = top[1].label;
        method = a + josa(a, "과", "와") + " " + b + "에서 각각 " + trimScore(maxLost) + "점의 격차가 생겼습니다.";
      } else {
        method = top[0].label + "에서 " + trimScore(maxLost) + "점의 격차가 생겨 종합점수는 " + r.overall_score + "점입니다.";
      }
    }
  } else {
    method = "평가 비중과 자료 출처를 바탕으로 점수를 산출했습니다.";
  }

  return { overview, market, landscape, risks, programs, method };
}

export function reading(r, m) {
  const displayIdea = { ...m.idea };
  const fields = ["solution_summary", "problem_statement", "core_technology"];
  for (const field of fields) displayIdea[field] = koreanExcerpt(m.idea[field]);
  const hasExtract = fields.some(
    (field) => displayIdea[field] !== m.idea[field],
  );
  const risk = (k) => m.risks.find((x) => x.risk_type === k);
  const review = r.patent_review_summary;
  const count = review?.reviewed_unique_count,
    related = review?.related_unique_count;
  const pending =
    review?.search_unique_count != null && count != null
      ? Math.max(0, review.search_unique_count - count)
      : null;
  const patent =
    count == null
      ? "특허 검토 건수를 확인하지 못했습니다."
      : "특허 초록 " +
        count +
        "건을 검토했습니다. " +
        (related == null
          ? "관련 건수는 미확인입니다."
          : "핵심 기능과 관련된 특허는 " + related + "건입니다.") +
        (pending ? " 미검토 " + pending + "건이 남았습니다." : "");
  const competition = risk("COMPETITION_OVERLAP");
  const tech = risk("TECH_DIFF_REVIEW");
  const compared = m.companies.length
    ? "비교 대상은 " +
      m.companies.length +
      "곳입니다. " +
      excerpt(
        m.companies
          .slice(0, 2)
          .map((c) => c.name)
          .join(", "),
        55,
      ) +
      "의 제공 기능을 살펴보세요."
    : m.caveat || "비교 기업 자료를 확인하지 못했습니다.";
  const diff = m.scores.find((x) => x.key === "differentiation");
  const missing = m.scores
    .filter((s) => s.value == null)
    .flatMap((s) => s.proof.flatMap((p) => p.missing_evidence || []));
  const missingItems = [
    ...new Set(
      missing.filter((v) => !pending || !v.includes("특허 조회·전체 전달")),
    ),
  ];
  const pendingLabels = m.scores
    .filter((x) => x.value === null)
    .map((x) => x.label);
  const shortReason =
    r.overall_score == null
      ? pendingLabels.length
        ? pendingLabels.join(" · ") + " 검증 후 종합점수가 산출됩니다."
        : "핵심 검증 자료가 채워지면 종합점수가 산출됩니다."
      : "";
  const reason =
    r.overall_score == null
      ? [
          m.reason || "종합점수를 산출할 평가 자료가 충분하지 않습니다.",
          pending && diff.value == null
            ? "특허 후보 " +
              review.search_unique_count +
              "건 중 " +
              pending +
              "건의 검토가 남았습니다."
            : "",
          missingItems.length ? "추가 확인 · " + missingItems.join(" · ") : "",
        ]
          .filter(Boolean)
          .join(" ")
      : "";
  const conclusion =
    diff.value == null
      ? pending
        ? "특허 검토가 끝나지 않아 차별성 판단을 보류했습니다."
        : "기업과 특허 비교에 필요한 근거를 추가로 확인하세요."
      : !m.companies.length
        ? "직접 비교할 기업이 없어 차별성 점수만으로 경쟁 우위를 판단하기 어렵습니다. 고객이 현재 쓰는 대안과 비용이나 이용 시간을 비교하세요."
        : competition?.status === "NO_GAP_FOUND" &&
            tech?.status === "NO_GAP_FOUND"
          ? "조사한 운영 기업 중 핵심 기능이 크게 겹치는 곳은 없었습니다. " +
            (related != null
              ? "관련 특허 " +
                related +
                "건도 추가 검토 기준에 이르지 않았습니다. "
              : "특허 비교에서도 추가 위험을 확인하지 못했습니다. ") +
            "두 항목을 반영한 차별성은 " +
            diff.value +
            "점입니다. 경쟁 우위는 고객이 선택한 이유로 검증하세요."
          : [
              competition?.evidence_fact,
              tech?.evidence_fact,
              "기업과의 경쟁 중복과 특허에 나타난 기능의 유사성을 같은 비중으로 반영해 차별성은 " +
                diff.value +
                "점입니다.",
            ]
              .filter(Boolean)
              .join(" ");
  const peak = m.series.reduce(
    (a, b) => (!a || b.ratio > a.ratio ? b : a),
    null,
  );
  const firstRatio = m.series[0]?.ratio;
  const lastRatio = m.series.at(-1)?.ratio;
  const trendCue =
    m.series.length >= 2 &&
    Number.isFinite(firstRatio) &&
    Number.isFinite(lastRatio)
      ? lastRatio > firstRatio
        ? "최근 검색 관심도가 올라가는 흐름입니다."
        : lastRatio < firstRatio
          ? "최근 검색 관심도가 다소 내려가는 흐름입니다."
          : "조회 기간 검색 관심도가 비슷하게 유지되고 있습니다."
      : "";
  const market =
    peak && peak.ratio > 0
      ? [
          trendCue ||
            "조회 기간 최고 검색 시점은 " + (peak.period || "기간 미상") + "입니다.",
          "검색량은 참고 지표일 뿐이니, 실제 고객의 문의나 결제 의향으로 수요를 확인하세요.",
        ].join(" ")
      : peak
        ? "조회 기간의 검색 지수가 모두 0입니다. 검색어만으로 수요가 없다고 단정할 수는 없으니 고객에게 직접 물어보세요."
        : "검색 추이를 확인하지 못했습니다. 첫 고객 인터뷰와 체험 신청으로 수요를 가늠해 보세요.";
  const focus =
    ["HIGH", "MEDIUM", "LOW"]
      .map((level) =>
        m.risks.find(
          (x) => x.status === "CONFIRMED_GAP" && x.severity === level,
        ),
      )
      .find(Boolean) || m.risks.find((x) => x.status !== "NO_GAP_FOUND");
  const findings = [
    {
      title: focus ? focus.name + "부터 확인하세요" : "고객 반응을 확인하세요",
      text:
        excerpt(focus?.evidence_fact, 115) ||
        risk("MARKET_VALIDATION_GAP")?.evidence_fact ||
        market,
    },
    { title: "경쟁 서비스와의 차이", text: compared },
    { title: "선행 기술 검토", text: patent },
  ];
  const program = m.programs.length
    ? "분석 당시 추천한 " +
      m.programs.length +
      "건 중 지역과 업력 조건에 맞는 공고부터 원문을 확인하세요. 추천은 신청 자격 확정을 뜻하지 않습니다."
    : !r.result_available
      ? "저장된 추천 결과를 확인할 수 없습니다."
      : r.program_discovery_summary?.status === "NOT_REQUESTED"
        ? "지원사업 추천을 요청하지 않았습니다."
        : r.program_discovery_summary?.checked_count > 0 &&
            r.program_discovery_summary?.recommended_count === 0
          ? "분석 당시 공고 " +
            r.program_discovery_summary.checked_count +
            "건을 검토했으며 추천된 공고는 없습니다."
          : "추천 결과를 확인할 수 없습니다. 웹에서 요청 여부와 조회 상태를 확인하세요.";
  const focusTask = m.coreTasks?.[0] || m.tasks[0];
  const fidelity = buildFidelity(r, m);
  const positioning = buildPositioning(r, m);
  const bmMetrics = buildBmMetrics(r, m, displayIdea);
  const bmSummary = buildBmSummary(r, m, market, displayIdea);
  const pageSummaries = buildPageSummaries(r, m, market, conclusion, program);
  const pendingExplain = pendingExplanation(r, m);
  const friendlyScores = m.scores.map((s) => ({
    ...s,
    friendlyProof: friendlyEvidence(s, r, m),
  }));
  const pageHeadlines = buildPageHeadlines(r, m, {
    focus,
    related,
    pending,
    firstRatio,
    lastRatio,
  });
  return {
    displayIdea,
    hasExtract,
    lead: excerpt(displayIdea.solution_summary?.split(/(?<=[.!?])\s/)[0], 135),
    reason,
    shortReason,
    findings,
    patent,
    conclusion,
    market,
    program,
    fidelity,
    positioning,
    bmMetrics,
    bmSummary,
    pageSummaries,
    pageHeadlines,
    pendingExplain,
    friendlyScores,
    firstCriteria: m.tasks[0]?.completion_conditions?.join(" · "),
    focusTitle:
      focusTask?.title || (focus ? focus.name + " 점검" : "다음 단계"),
    focusNext: focusTask?.suggestion
      ? focusTask.suggestion.method
      : focus?.action ||
        focusTask?.description ||
        m.priority ||
        "이번 주에 검증할 목표 한 가지를 정해 작게 실행해 보세요.",
    next: m.tasks[0]?.suggestion
      ? "권장 행동 · " + m.tasks[0].suggestion.method
      : m.tasks[0]?.description ||
        focus?.action ||
        m.priority ||
        "다음 검증 목표와 기한을 정하세요.",
  };
}
