import { friendlyFact, reading, riskAction } from "./reading.js";
import { riskNames, reportDate } from "../data/report.js";
import { reportCompanies } from "../data/companies.js";
import { normalizeVersionReview } from "./versionReview.js";

export const criteria = [
  ["market", "시장성", 25],
  ["differentiation", "차별성", 25],
  ["tech_readiness", "기술 준비도", 15],
  ["business_model", "사업모델 구체성", 15],
  ["execution_readiness", "실행 준비도", 20],
];
export const scoring = [
  "시장성·차별성 각 25%, 기술 준비도·사업모델 구체성 각 15%, 실행 준비도 20%를 반영하는 시범 평가입니다. 필수 근거가 부족하면 종합점수를 보류합니다.",
  "확인된 공백 없음 100점, 낮음 75점, 중간 50점, 높음 25점입니다. 차별성은 경쟁 중복과 수집한 특허 검토 점수의 평균입니다.",
  "사업모델은 수익모델 명시와 가격 검증에 각각 50점을 배정합니다. 가격이 핵심 가정이 아니면 검증 요건을 충족합니다. 실행 준비도는 MVP 보유 여부(보유 100점, 미보유 50점)와 자금 준비 점수의 평균입니다.",
];
const yesNo = (v) => (v == null ? "미확인" : v ? "예" : "아니요");
export function evidenceText(row) {
  if (row.criterion === "business_model" && "price_is_core" in row)
    return [
      row.fact || "수익모델 미확인",
      "가격이 핵심 가정인가요? " + yesNo(row.price_is_core),
      row.price_is_core === true
        ? "가격 검증 · " + yesNo(row.price_validated)
        : null,
    ]
      .filter(Boolean)
      .join(" · ");
  if ("has_mvp" in row) return "MVP 보유 · " + yesNo(row.has_mvp);
  return row.fact;
}
const scale = [
  ["HIGH", "높음", "#111111"],
  ["MEDIUM", "중간", "#343434"],
  ["LOW", "낮음", "#797979"],
  ["NO_GAP_FOUND", "확인된 공백 없음", "#b2b2b2"],
  ["REVIEW", "확인 필요", "#dedede"],
];
function bucket(r) {
  if (r.status === "NO_GAP_FOUND") return r.status;
  if (
    r.status === "CONFIRMED_GAP" &&
    ["HIGH", "MEDIUM", "LOW"].includes(r.severity)
  )
    return r.severity;
  return "REVIEW";
}
function profile(risks) {
  const arcs = [],
    legend = [];
  for (const [key, label, color] of scale) {
    const count = risks.filter((r) => bucket(r) === key).length;
    if (!count) continue;
    legend.push({ key, label, color, count });
    const angle = (2 * Math.PI) / risks.length;
    const point = (a) =>
      [80 + 65 * Math.sin(a), 80 - 65 * Math.cos(a)].join(" ");
    for (let i = 0; i < count; i++) {
      const start = arcs.length * angle;
      arcs.push({
        color,
        path:
          "M" +
          point(start + 0.021) +
          " A65 65 0 " +
          (angle > Math.PI ? 1 : 0) +
          " 1 " +
          point(start + angle - 0.021),
      });
    }
  }
  return { arcs, legend };
}
export function reportModel(r, authorNickname = "") {
  const a = r.track_a_handoff || {},
    idea = a.idea || {};
  const risks = r.result_available ? r.risk_assessments || [] : [];
  const scores = criteria.map(([key, label, weight]) => ({
    key,
    label,
    weight,
    value: r.score_breakdown?.[key] ?? null,
    proof: (r.evaluation_rationale || []).filter((x) => x.criterion === key),
  }));
  const trend = r.trend_snapshot;
  const series = (trend?.series || []).filter(
    (x) => Number.isFinite(x.ratio) && x.ratio >= 0 && x.ratio <= 100,
  );
  const companies = reportCompanies(r);
  const flags = [];
  if (r.result_is_current === false)
    flags.push("저장 당시의 분석 결과예요. 현재 입력과 다를 수 있어요.");
  if (r.is_fallback)
    flags.push("일부 항목은 대체 자료나 정해진 기준으로 평가했습니다.");
  const coverage = a.company_search_summary;
  const examples =
    !companies.length && coverage?.eligible_count === 0
      ? r.market_tech_analysis?.related_examples || []
      : [];
  const sampleNote =
    companies.length > 0 && companies.length <= 2
      ? "비교 기업이 " +
        companies.length +
        "곳뿐이므로 시장 전체의 경쟁 상황으로 확대해 해석하기 어렵습니다."
      : "";
  const caveat =
    coverage?.scored_count > 0 && coverage.eligible_count === 0
      ? coverage.scored_count.toLocaleString("ko-KR") +
        "곳을 조사했지만 직접 비교할 기업을 찾지 못했습니다. 고객이 현재 쓰는 대안부터 비교하세요."
      : "";
  const pending = scores.filter((x) => x.value === null).map((x) => x.label);
  const total =
    r.overall_score == null
      ? "종합점수 보류"
      : "종합점수 " + r.overall_score + "점";
  const reason =
    r.overall_score == null && pending.length
      ? pending.join(" · ") + " 평가에 필요한 근거를 추가로 확인하세요."
      : "";
  const summaryStatus = r.market_tech_analysis?.ai04_status;
  const tasks = r.result_available
    ? (r.recommendations || []).map((t) => {
        const plan = r.roadmap_summary?.find((s) => s.task_key === t.task_key);
        const advice = plan?.ai_suggestion;
        return {
          ...t,
          phase: plan?.phase || "일정 미정",
          suggestion: advice?.method && advice.observe ? advice : null,
        };
      })
    : [];
  const coreTasks = tasks.filter((t) => !t.support_program_id);
  const effectiveCoreTasks = coreTasks.length ? coreTasks : tasks;
  const programTaskCount = coreTasks.length
    ? tasks.length - coreTasks.length
    : 0;
  const model = {
    versionReview: normalizeVersionReview(r),
    summaryLabel:
      summaryStatus === "ok"
        ? "분석 요약"
        : summaryStatus === "fallback"
          ? "기본 요약 · 맞춤 요약을 생성하지 못해 진단 결과로 작성했습니다."
          : "저장된 요약",
    idea,
    flags,
    series,
    trend,
    companies,
    examples,
    sampleNote,
    coverage,
    caveat,
    scores,
    total,
    reason,
    tasks,
    coreTasks: effectiveCoreTasks,
    programTaskCount,
    priority: tasks[0]?.support_program_id
      ? "추천 공고를 검토하기 전에 서비스 업종과 신청 자격이 맞는지 확인하세요."
      : tasks[0]?.title,
    title: r.idea_title || idea.title || "사업화 가능성 진단 보고서",
    authorNickname: r.author_nickname || authorNickname || "예비창업자",
    date: reportDate(r.created_at),
    profile: profile(risks),
    risks: risks.map((x) => ({
      ...x,
      action: riskAction(x, r.market_tech_analysis?.risk_actions),
      display_fact: friendlyFact(x),
      evidence_fact:
        x.risk_type === "FUNDING_GAP" &&
        x.status === "CONFIRMED_GAP" &&
        x.metrics?.shortfall_krw > 0
          ? "계획한 기간에 필요한 비용이 가용 예산보다 " +
            x.metrics.shortfall_krw.toLocaleString("ko-KR") +
            "원 많습니다."
          : x.evidence_fact,
      name: riskNames[x.risk_type] || "기타",
      label: scale.find((s) => s[0] === bucket(x))[1],
    })),
    programs: r.result_available ? r.program_recommendations || [] : [],
    patents: r.patent_recommendations || [],
    sources:
      (r.data_sources_used || [])
        .map(
          (x) =>
            ({
              "NAVER API HUB": "네이버 데이터랩·뉴스",
              "yc-oss/api": "Y Combinator 기업 자료",
            })[x] || x,
        )
        .join(" · ") || "출처 미확인",
  };
  const raw = scores.every((s) => Number.isFinite(s.value))
    ? scores.reduce((sum, s) => sum + s.value * s.weight, 0) / 100
    : null;
  model.calculation =
    raw !== null && Math.round(raw) === r.overall_score
      ? Number(raw.toFixed(4)) + "점 (소수 첫째 자리에서 반올림)"
      : null;
  return { ...model, ...reading(r, model) };
}
