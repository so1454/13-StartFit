import { ABSENT, isExplicitAbsence } from "./answerMeaning.js";
// Reuse confirmed context. Brackets are writing placeholders, never invented facts.
const quote = (value, limit = 100) => {
  if (value === ABSENT || isExplicitAbsence(value)) return "";
  const text = String(value || "")
    .trim()
    .replace(/\s+/g, " ");
  return text.length > limit ? text.slice(0, limit) + "…" : text;
};
export function contextualExample(field, draft, personalized = "") {
  if (personalized) return personalized;
  const idea = quote(draft.solution_summary);
  const customer = quote(draft.target_customer, 70);
  const feature = quote(draft.core_technology, 70);
  const purpose = quote(draft["funding.purpose"], 70);
  const period = quote(draft["funding.period"], 50);
  if (!idea) return field.example || "";
  const examples = {
    title: "예시 형식: ‘" + idea + "’를 알아볼 수 있는 짧은 임시 이름",
    target_customer:
      "예시 형식: ‘" + idea + "’가 필요한 [직업·역할] — [겪는 상황]",
    problem_statement:
      "예시 형식: " +
      (customer || "[이용자]") +
      "이(가) [작업]할 때 [불편한 점]을 겪어요.",
    core_technology:
      "예시 형식: " +
      (customer || "[이용자]") +
      "이(가) [동작]하면 [어떤 도움]을 받아요.",
    revenue_model:
      "예시 형식: " +
      (customer || "[비용을 낼 사람]") +
      "이(가) [제공받는 가치]에 [지불 방식]으로 비용을 내요.",
    "market_validation.first_customer":
      "앞서 적은 이용자: " +
      (customer || idea) +
      "\n그중 가장 먼저 만나볼 사람을 적어주세요.",
    "market_validation.problem":
      "앞서 적은 불편: " + quote(draft.problem_statement || idea),
    "market_validation.access_path":
      "예시 형식: " +
      (customer || "[목표 고객]") +
      "을(를) 만날 수 있는 [모임·커뮤니티·장소]",
    "technical_validation.core_function":
      "앞서 적은 기능: " + (feature || idea),
    "funding.step":
      "예시 형식: ‘" +
      (feature || idea) +
      "’의 다음 준비 목표는 [직접 준비할 일]이에요.",
    "funding.period":
      "예시 형식: ‘" +
      quote(draft["funding.step"] || idea, 80) +
      "’ 준비에 [개월 수]개월",
    "funding.purpose":
      "예시 형식: ‘" +
      quote(draft["funding.step"] || idea, 80) +
      "’에 필요한 [비용 항목]",
    "funding.expected_cost":
      "예시 형식: " +
      (purpose || "[비용 항목]") +
      " 월 [금액]원" +
      (period ? " × " + period : " × [개월 수]개월") +
      ", [일회성 항목] [금액]원",
    "funding.available_budget":
      (period ? "‘" + period + "’ 동안 " : "") +
      (field.numeric
        ? "실제로 사용할 수 있는 총 예산을 원 단위 숫자로 적어주세요. 예: 500000 · 없다면 0"
        : "실제로 사용할 수 있는 총 예산을 적어주세요. 예: 500000 또는 50만원 · 없다면 0원"),
  };
  if (examples[field.key]) return examples[field.key];
  if (field.key.startsWith("market_validation."))
    return (
      "‘" +
      (customer || idea) +
      "’에 대해 실제로 확인한 " +
      field.label.replace("고객 검증 ", "") +
      "을(를) 적어주세요. 아직 확인하지 않았다면 그렇게 답해도 돼요."
    );
  if (field.key.startsWith("technical_validation."))
    return (
      "‘" +
      (feature || idea) +
      "’에 대해 실제로 시험한 " +
      field.label.replace("기능 시험 ", "") +
      "을(를) 적어주세요. 시험하지 않은 결과는 적지 않아도 돼요."
    );
  return field.example || "";
}
