// Only editable fields can cross the version boundary. The server snapshots the current startup stage.
export function copyVersionInput(v) {
  const { business_region, founded_on, team_size } = v.applicant_context || {};
  return {
    source_version_no: v.version_no,
    source_revision: v.revision,
    problem_statement: v.problem_statement,
    solution_summary: v.solution_summary,
    target_customer: v.target_customer,
    core_technology: v.core_technology,
    revenue_model: v.revenue_model,
    preparation_stage: v.preparation_stage,
    has_mvp: v.has_mvp,
    has_funding_need: v.has_funding_need,
    supplemental_inputs: {
      ...v.supplemental_inputs,
      responses: { ...v.supplemental_inputs?.responses },
    },
    applicant_context: { business_region, founded_on, team_size },
    conversation: v.conversation?.messages ? v.conversation : undefined,
  };
}

export function applyProgramAnswers(body, questions, answers) {
  for (const q of questions) {
    const answer = answers[q.field];
    if (!answer?.answer_status) continue;
    const key = "applicant_context." + q.field;
    if (
      q.response_key !== key ||
      !/^(business_region|founded_on|team_size|industry|requirement_[a-z0-9_]+)$/.test(
        q.field,
      )
    )
      throw new Error(
        "지원하지 않는 신청 조건이에요. 공고 원문을 확인해 주세요.",
      );
    const value = answer.answer_status === "ANSWERED" ? answer.value : null;
    if (
      q.save_path === key &&
      ["business_region", "founded_on", "team_size"].includes(q.field)
    )
      body.applicant_context[q.field] = value;
    body.supplemental_inputs.responses[key] = {
      answer_status: answer.answer_status,
      value,
    };
  }
  return body;
}
