import { ABSENT, isExplicitAbsence } from "./answerMeaning.js";
// Keys match the saved Track B response contract. Never infer a negative from a skipped question.
const market = "market_validation.";
const tech = "technical_validation.";
const funding = "funding.";
const yesNo = { YES: "네", NO: "아니요" };
const hints = {
  market_validation: "고객 반응과 가격 검증은 따로 확인해요.",
  technical_validation: "시제품 보유와 실제 기능 시험은 구분해요.",
  funding: "같은 준비 단계와 기간을 기준으로 원화 금액을 비교해요.",
};
function field(key, label, question, choices, when, amount = false) {
  return {
    key,
    label,
    question,
    when,
    optional: true,
    evidence: true,
    amount,
    hint:
      (hints[key.split(".")[0]] || "추천과 신청 자격 확인은 별개예요.") +
      (key === "program_opt_in"
        ? ""
        : "\n아는 만큼 답해주세요. 아직 정하지 않은 내용은 나중에 보완할 수 있어요."),
    example: amount
      ? "예: 인건비 월 200만 원씩 3개월, 기자재 100만 원"
      : "아는 범위에서 적어주세요.",
    limit: amount ? 2000 : 500,
    choices: choices
      ? { ...choices, UNKNOWN: "잘 모르겠어요", SKIP: "건너뛰기" }
      : undefined,
  };
}
const gaps = {
  LIMITED_CHECKS: "일부 조건만 남았어요",
  NONE: "이번 단계의 검증을 마쳤어요",
};
const impact = { YES: "필수 준비가 멈춰요", NO: "계속 진행할 수 있어요" };
function evidence(group, when) {
  const test = group === tech;
  const prefix = test ? "기능 시험" : "고객 검증";
  return [
    [
      "data_source",
      "자료",
      test
        ? "어떤 데이터나 환경으로 시험했나요?"
        : "어떤 고객에게 반응을 확인했나요?",
    ],
    [
      "method",
      "방법",
      test
        ? "어떤 방식으로 시험했나요?"
        : "인터뷰나 파일럿 등 어떤 방식으로 확인했나요?",
    ],
    [
      "success_criterion",
      "성공 기준",
      "어떤 결과가 나오면 성공이라고 정했나요?",
    ],
    [
      "result",
      "결과",
      test
        ? "실제 측정 결과나 오류는 어땠나요?"
        : "어떤 반응이나 행동을 확인했나요?",
    ],
    [
      "scope",
      "범위",
      "언제, 얼마나 많은 대상을 확인했나요? 확인하지 못한 범위도 알려주세요.",
    ],
  ].map(([key, label, q]) =>
    field(group + key, prefix + " " + label, q, null, when),
  );
}
const customers = (d) => ["YES", "NO"].includes(d[market + "validated"]);
const tested = (d) => ["YES", "NO"].includes(d[tech + "tested"]);
const amounts = (d) =>
  d.funding_answer === "COVERED" || d.funding_answer === "NEEDED";
const fundingPlan = (d) => amounts(d) && d[funding + "step"] !== ABSENT;
const plannedCosts = (d) => fundingPlan(d) && d[funding + "purpose"] !== ABSENT;
const detailed = (group, d) =>
  ["NONE", "LIMITED_CHECKS"].includes(d[group + "remaining_gap"]);
export const evidenceFields = [
  field(
    market + "validated",
    "고객 반응 확인",
    "목표 고객에게 아이디어를 설명하거나 사용해 보게 한 적이 있나요?",
    yesNo,
  ),
  field(
    market + "first_customer",
    "첫 고객군",
    "목표 고객 중 가장 먼저 만나볼 고객은 누구인가요?",
    null,
    customers,
  ),
  field(
    market + "problem",
    "검증할 문제",
    "그 고객이 어떤 상황에서 겪는 문제를 확인하려고 하나요?",
    null,
    customers,
  ),
  field(
    market + "access_path",
    "고객 접근 방법",
    "그 고객을 어디에서 만날 수 있나요?",
    null,
    (d) => d[market + "validated"] === "NO",
  ),
  field(
    market + "remaining_gap",
    "남은 고객 검증",
    "이번 단계에 필요한 고객 검증이 얼마나 남았나요?",
    { REQUIRED_VALIDATION: "필수 검증이 남았어요", ...gaps },
    (d) => d[market + "validated"] === "YES",
  ),
  ...evidence(
    market,
    (d) => d[market + "validated"] === "YES" && detailed(market, d),
  ),
  field(
    market + "price_is_core",
    "가격 가정",
    "이 수익모델에서 고객이 지불할 가격이 중요한 가정인가요?",
    yesNo,
    (d) => !!d.revenue_model && d.revenue_model !== ABSENT,
  ),
  field(
    market + "price_validated",
    "가격 검증",
    "가격을 제안하고 실제 지불 의향이나 반응을 확인했나요?",
    yesNo,
    (d) => d[market + "price_is_core"] === "YES",
  ),
  field(
    tech + "tested",
    "핵심 기능 시험",
    "핵심 기능을 직접 시험하거나 사용해 본 적이 있나요?",
    yesNo,
  ),
  field(
    tech + "core_function",
    "시험 대상 기능",
    "이번 단계에서 작동 여부를 확인해야 하는 핵심 기능은 무엇인가요?",
    null,
    tested,
  ),
  field(
    tech + "blocking_next_step",
    "기술 문제 영향",
    "기능을 시험할 방법이 없어 다음 필수 준비가 멈추나요?",
    impact,
    tested,
  ),
  field(
    tech + "test_path_ready",
    "시험 경로",
    "지금 바로 시험에 쓸 환경과 자료, 방법이 준비되어 있나요?",
    yesNo,
    (d) => d[tech + "blocking_next_step"] === "YES",
  ),
  field(
    tech + "remaining_gap",
    "남은 기능 시험",
    "이번 단계에 필요한 기능 시험이 얼마나 남았나요?",
    {
      CORE_UNTESTED: "핵심 기능이 남았어요",
      REQUIRED_CONDITIONS: "실제 사용 조건이 남았어요",
      ...gaps,
    },
    (d) =>
      d[tech + "tested"] === "YES" && d[tech + "blocking_next_step"] !== "YES",
  ),
  ...evidence(tech, (d) => d[tech + "tested"] === "YES" && detailed(tech, d)),
  field(
    funding + "step",
    "다음 준비 목표",
    "다음으로 무엇을 준비할 예정인가요?",
    null,
    amounts,
  ),
  field(
    funding + "period",
    "예산 기간",
    "그 준비에 필요한 비용을 어느 기간으로 계산했나요?",
    null,
    fundingPlan,
  ),
  field(
    funding + "purpose",
    "비용 용도",
    "개발·시험·홍보 등 어떤 용도로 쓸 비용인가요?",
    null,
    fundingPlan,
  ),
  field(
    funding + "expected_cost",
    "예상 비용",
    "준비하면서 어떤 비용이 얼마나 들 것 같나요? 항목별로 편하게 적어주세요.",
    null,
    plannedCosts,
    true,
  ),
  field(
    funding + "available_budget",
    "가용 예산",
    "같은 준비 기간에 사용할 수 있는 예산을 알려주세요. 없다면 0원으로 적어주세요.",
    null,
    plannedCosts,
    true,
  ),
  field(
    funding + "blocking_next_step",
    "자금 부족 영향",
    "부족한 금액 때문에 다음 필수 준비가 멈추나요?",
    impact,
    (d) =>
      plannedCosts(d) &&
      !!d[funding + "available_budget"] &&
      Number(d[funding + "expected_cost"]) >
        (d[funding + "available_budget"] === ABSENT
          ? 0
          : Number(d[funding + "available_budget"])),
  ),
  field(
    "program_opt_in",
    "지원사업 추천",
    "아이디어와 관련된 지원사업도 찾아볼까요?",
    { YES: "추천받을게요", NO: "지금은 괜찮아요" },
  ),
];

export function toResponse(field, value) {
  if (!value || (field.choices && value === "SKIP"))
    return { answer_status: "UNANSWERED", value: null };
  if (value === "UNKNOWN") return { answer_status: "UNKNOWN", value: null };
  if (!field.choices && value === ABSENT)
    return { answer_status: "NONE", value: null };
  if (field.amount) return { answer_status: "ANSWERED", value: Number(value) };
  return {
    answer_status: "ANSWERED",
    value:
      field.choices && value === "YES"
        ? true
        : field.choices && value === "NO"
          ? false
          : value,
  };
}

export function restoreEvidence(row, field) {
  if (
    !field.choices &&
    row.answer_status === "ANSWERED" &&
    isExplicitAbsence(row.value)
  )
    return ABSENT;
  if (row.answer_status === "UNKNOWN") return "UNKNOWN";
  if (row.answer_status === "NONE") {
    if (!field.choices) return ABSENT;
    if ("NO" in field.choices) return "NO";
    if ("NONE" in field.choices) return "NONE";
  }
  if (row.answer_status !== "ANSWERED") return field.choices ? "SKIP" : "";
  if (typeof row.value === "boolean") return row.value ? "YES" : "NO";
  return String(row.value);
}

// Descendants follow their parents in interview order.
export function invalidateEvidence(key, draft, answered) {
  const affected = {
    target_customer: [market + "validated"],
    problem_statement: [market + "validated"],
    core_technology: [tech + "tested"],
    revenue_model: [market + "price_is_core"],
    preparation_stage: [funding + "step"],
    [market + "first_customer"]: [
      market + "problem",
      market + "access_path",
      market + "remaining_gap",
    ],
    [market + "problem"]: [market + "access_path", market + "remaining_gap"],
    [tech + "core_function"]: [
      tech + "blocking_next_step",
      tech + "remaining_gap",
    ],
    [funding + "step"]: [funding + "period", funding + "purpose"],
    [funding + "period"]: [
      funding + "expected_cost",
      funding + "available_budget",
    ],
    [funding + "purpose"]: [funding + "expected_cost"],
    [funding + "expected_cost"]: [funding + "blocking_next_step"],
    [funding + "available_budget"]: [funding + "blocking_next_step"],
  };
  const clear = new Set(affected[key]);
  for (const field of evidenceFields) {
    if (clear.has(field.key) || (field.when && !field.when(draft))) {
      clear.add(field.key);
      for (const child of affected[field.key] || []) clear.add(child);
      answered.delete(field.key);
      delete draft[field.key];
    }
  }
  return clear;
}
