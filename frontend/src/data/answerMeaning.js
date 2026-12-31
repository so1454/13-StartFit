// NONE is an explicit absence; UNKNOWN and an unanswered field remain distinct.
export const ABSENT = "NONE";
export function hasVisibleText(value) {
  return /[^\p{C}\p{Z}\p{M}\s]/u.test(String(value || ""));
}
export function isAcknowledgement(value) {
  const text = String(value || "").replace(/[\s,.!?~…。，？！]/g, "");
  return /^(?:네|예|넵|넹|응|웅|ㅇㅇ|있음|있어|있어요|맞아|맞아요|아니|아니요|아뇨|ㄴㄴ|없음|없어|없어요|모름|몰라요|모르겠어요)$/.test(
    text,
  );
}
export function isExplicitAbsence(value) {
  const text = String(value || "")
    .trim()
    .replace(/[\s,.!…~。，]/g, "");
  if (/[?？]|없어도|없으면|없을|모르|미정/.test(text)) return false;
  return /^(?:아직|딱히|전혀)?(?:(?:그런|그런건|그런거|그런게|그런것|그런것은|그런거는|그런건요|그런경험|그런계획|그거|그건|그게|해당사항)(?:은|는|이|가)?)?(?:없음|없어|없어요|없습니다|없는데|없는데요|없다|없다니까|없다고|없다고요)(?:(?:그런거|그런건|그런게|그런것|그거|그건|그게))?$/.test(
    text,
  );
}
export function chatParagraphs(value) {
  return String(value || "")
    .split(/\n+/)
    .flatMap((line) => line.split(/(?<=[.!?。？！])\s+(?=[^\d\s])/u))
    .map((line) => line.trim())
    .filter(Boolean);
}
export function additionalQuestionHint(field, draft) {
  if (field?.key === "funding.step" && draft.funding_answer === "COVERED")
    return "자금 지원은 필요 없다는 답변을 유지할게요.\n\n이번에는 비용을 비교할 다음 준비 계획을 확인해요. 계획이 없다면 ‘없음’이라고 답해주세요.";
  if (
    field?.key === "technical_validation.tested" &&
    draft.mvp_answer === "NONE"
  )
    return "사용할 수 있는 시제품은 아직 없다고 답해주셨어요.\n\n이번에는 시제품을 완성하기 전이라도 일부 기능을 시험해 본 경험이 있는지 확인해요. 그런 경험도 없다면 ‘없음’이라고 답해주세요.";
  return field?.hint || "";
}
