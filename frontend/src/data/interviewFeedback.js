export function isUserVoice(reply) {
  return /^(?:지금은)?(?:나중에답할게요|나중에할게요|넘어갈게요|건너뛸게요|모르겠어요|아직모르겠어요)$/.test(
    String(reply || "").replace(/[\s.!?~…。，？！]/g, ""),
  );
}

export function requiredInputHelp(field, context = {}) {
  const idea = String(context.solution_summary || "")
    .replace(/\s+/g, " ")
    .slice(0, 70);
  if (field.key === "title")
    return "목록에서 알아볼 수 있는 짧은 임시 이름이면 충분해요.\n\n핵심 기능이나 도움받을 사람을 넣어 이름을 적어볼까요?";
  if (field.key === "target_customer")
    return (
      (idea
        ? `‘${idea}’를 필요로 할 사람을 떠올려볼게요.`
        : "서비스가 필요한 상황부터 생각해볼게요.") +
      "\n\n그 사람은 어떤 일을 하거나 어떤 상황에서 이 서비스를 찾게 될까요? 직업이나 상황 중 떠오르는 한 가지만 적어주세요."
    );
  if (field.key === "problem_statement")
    return "그 사람이 지금 하는 일 중 불편한 장면을 하나 떠올려볼까요?\n\n언제 무엇을 하다가 시간이나 노력이 더 드는지 적어주세요.";
  return "현재 질문에서 알고 있는 부분부터 적어주시면 돼요.\n\n누가 어떤 상황에서 어떤 도움을 받으면 좋을지 한 문장으로 알려주실래요?";
}

export function interviewFailureMessage(error) {
  const keep = "입력은 남겨두었으니 다시 보내주세요.";
  const status = error.response?.status;
  if (status === 429)
    return "잠시 요청이 많아 답변 처리를 멈췄어요. 입력은 남겨두었으니 잠시 후 다시 보내주세요.";
  if (status === 401 || status === 403)
    return "로그인 상태를 확인하지 못했어요. 입력을 유지했으니 로그인 상태를 확인해주세요.";
  if (status === 400)
    return "입력 내용을 서버로 전달하는 과정에서 오류가 생겼어요. " + keep;
  if (error.code === "INTERVIEW_INVALID_RESPONSE")
    return "AI가 보낸 답변 형식을 처리하지 못했어요. " + keep;
  if (status === 503)
    return (
      (error.response?.data?.error?.reason === "INVALID_RESPONSE"
        ? "AI가 보낸 답변 형식을 처리하지 못했어요. "
        : "AI 답변을 받아 처리하지 못했어요. ") + keep
    );
  if (status) return "서버에서 답변을 처리하다 오류가 발생했어요. " + keep;
  if (["ECONNABORTED", "ETIMEDOUT"].includes(error.code))
    return "답변을 기다리는 시간이 길어 처리를 멈췄어요. " + keep;
  if (error.request) return "서버에 연결하지 못했어요. " + keep;
  return "답변을 화면에 반영하다 오류가 발생했어요. " + keep;
}
