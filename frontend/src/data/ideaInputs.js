import { ABSENT, isExplicitAbsence } from "./answerMeaning.js";
import { interview, registrationPayload } from "./interview";
import { evidenceFields, restoreEvidence, toResponse } from "./evidence";
import { blankDraft } from "./preview";

export function restoreInputs(title, source, inputState = {}) {
  const fields = blankDraft();
  for (const key of Object.keys(fields)) {
    if (key in source) fields[key] = source[key] ?? fields[key];
  }
  for (const key of ["core_technology", "revenue_model"])
    if (
      inputState.absent_fields?.includes(key) ||
      isExplicitAbsence(fields[key])
    )
      fields[key] = ABSENT;
  fields.title = title;
  const answers = source.supplemental_inputs?.responses || {};
  const oldCost = answers["funding.estimated_cost"];
  const cost = answers["funding.expected_cost"];
  const costConflict =
    oldCost &&
    cost &&
    (oldCost.value !== cost.value ||
      oldCost.answer_status !== cost.answer_status);
  fields.mvp_answer =
    answers.has_mvp?.answer_status ||
    (fields.has_mvp === true
      ? "ANSWERED"
      : fields.has_mvp === false
        ? "NONE"
        : "UNANSWERED");
  fields.funding_answer =
    answers.has_funding_need?.selected_option ||
    (fields.has_funding_need === true
      ? "NEEDED"
      : fields.has_funding_need === false
        ? "COVERED"
        : "COST_NOT_ESTIMATED");
  for (const field of evidenceFields) {
    const row =
      answers[field.key] ??
      (field.key === "funding.expected_cost"
        ? answers["funding.estimated_cost"]
        : null);
    if (
      costConflict &&
      ["funding.expected_cost", "funding.blocking_next_step"].includes(
        field.key,
      )
    )
      continue;
    if (row) fields[field.key] = restoreEvidence(row, field);
  }
  return fields;
}

export function snapshot(
  draft,
  answered,
  prompts,
  previous = {},
  summary = "",
  touched = new Set(),
  guidance = {},
  inputState = {},
) {
  const { title, supplemental_inputs, ...inputs } = registrationPayload(draft);
  const responses = { ...previous.responses, ...supplemental_inputs.responses };
  const messages = [];
  const lines = [];
  delete responses["funding.estimated_cost"];
  delete responses["funding.currency"];
  for (const field of [...interview, ...evidenceFields]) {
    if (field.evidence) {
      delete inputs[field.key];
      if (answered.has(field.key)) {
        const existing =
          previous.responses?.[field.key] ??
          (field.key === "funding.expected_cost"
            ? previous.responses?.["funding.estimated_cost"]
            : null);
        responses[field.key] =
          existing && !touched.has(field.key)
            ? existing
            : toResponse(field, draft[field.key]);
        if (field.amount && /^\d+$/.test(draft[field.key]))
          responses["funding.currency"] = {
            answer_status: "ANSWERED",
            value: "KRW",
          };
      }
    }
    const history = guidance[field.key] || [];
    if (answered.has(field.key) || history.length) {
      messages.push({
        role: "assistant",
        content: field.label + "\n\n" + (prompts[field.key] || field.question),
      });
      messages.push(...history);
    }
    if (!answered.has(field.key)) {
      const key =
        { mvp_answer: "has_mvp", funding_answer: "has_funding_need" }[
          field.key
        ] || field.key;
      delete inputs[key];
      delete responses[key];
      continue;
    }
    const value =
      field.choices?.[draft[field.key]] ||
      (draft[field.key] === ABSENT ? "없음" : draft[field.key]) ||
      "건너뜀";
    messages.push({
      role: "user",
      content: inputState.raw_answers?.[field.key] || value,
    });
    lines.push(field.label + " · " + value);
  }
  inputs.supplemental_inputs = { ...previous, responses };
  const confirmed = new Set(previous.confirmed_fields || []);
  for (const name of touched) {
    const key =
      { mvp_answer: "has_mvp", funding_answer: "has_funding_need" }[name] ||
      name;
    if (
      answered.has(name) &&
      (responses[key]
        ? ["ANSWERED", "NONE"].includes(responses[key].answer_status)
        : draft[name])
    )
      confirmed.add(key);
    else confirmed.delete(key);
  }
  inputs.supplemental_inputs.confirmed_fields = [...confirmed].filter((key) =>
    key in responses
      ? ["ANSWERED", "NONE"].includes(responses[key].answer_status)
      : key === "title"
        ? !!title
        : !!inputs[key],
  );
  return {
    title,
    inputs,
    conversation: {
      messages,
      input_state: inputState,
      summary: [summary, ...lines].filter(Boolean).join("\n"),
    },
  };
}

export function command(text, fields = interview) {
  if (
    !/(수정|변경|바꿔|고쳐|삭제|지워)(할래|하고 싶어|해|해줘|해 줘|줘|주세요| 주세요|줄래)?[.!?]?$/.test(
      text,
    )
  )
    return;
  const index = fields.findIndex(
    (field) => field.evidence && text.includes(field.label),
  );
  if (index >= 0) return { index, remove: /삭제|지워/.test(text) };
  const patterns = [
    /설명|솔루션/,
    /제목|이름/,
    /고객|타깃|타겟/,
    /문제|불편/,
    /기술|기능/,
    /수익|과금/,
    /단계/,
    /MVP|시제품/i,
    /자금|예산|비용/,
  ];
  const matches = patterns.flatMap((pattern, index) =>
    pattern.test(text) ? [index] : [],
  );
  if (!matches.length && !/답변|대답|이전|항목|내용/.test(text)) return;
  return {
    index: matches.length === 1 ? matches[0] : -1,
    remove: /삭제|지워/.test(text),
  };
}
