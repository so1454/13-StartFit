import { choiceValue } from "./conversationInput.js";
// Proposals use the user's own words and require explicit confirmation.
export function needsGuidance(value) {
  const text = value.trim().replace(/[\s.!?…~。]/g, "");
  return /^(?:잘)?(?:몰라(?:요)?|모르(?:겠(?:어(?:요)?|습니다)|는데(?:요)?)|모름|미정|아직(?:몰라요|모르겠어요|안정했어요|정하지않았어요|없어요)|없음|없어요)$/.test(
    text,
  );
}
export function broadCustomer(value) {
  return /^(누구나|모두|모든사람|사람들|일반인|전체|모든고객)$/.test(
    value.replace(/[\s.!?]/g, ""),
  );
}
const alternatives = {
  solution_summary:
    "일상에서 불편해서 바꾸고 싶었던 일이 있나요?\n누가 어떤 상황에서 불편했는지부터 한 가지 적어주세요.",
  title:
    "완성된 서비스 이름이 아니어도 괜찮아요.\n무엇을 돕는 아이디어인지 알아볼 수 있는 임시 이름을 적어볼까요?",
  problem_statement:
    "그 사람이 이 서비스를 쓰기 전의 상황을 떠올려볼까요?\n지금 무엇을 어떻게 하고 있고, 어느 부분이 번거롭거나 어려운가요?",
};
export function guidanceStep(field, value, previous = null) {
  if (field.key !== "target_customer")
    return {
      phase: "explain",
      question:
        alternatives[field.key] ||
        "아직 정하지 않은 부분은 나중에 보완할 수 있어요.",
      example: field.example,
    };
  if (
    previous?.phase === "confirm" &&
    ["REVISE", "직접 고칠게요"].includes(value)
  )
    return {
      phase: "traits",
      question:
        "첫 이용자를 어떤 사람으로 정리하면 좋을까요?\n앞서 적은 특징을 직접 고쳐주세요.",
      example: field.example,
    };
  if (!previous || previous.phase === "confirm")
    return {
      phase: "person",
      question:
        "가까운 사람부터 떠올려봐도 괜찮아요.\n평소 이 서비스가 있으면 좋겠다고 말했거나, 비슷한 불편을 겪는 주변 사람이 있나요?",
      choices: { YES: "있어요", NO: "떠오르는 사람이 없어요" },
    };
  if (previous.phase === "person")
    return {
      phase: "traits",
      question:
        choiceValue(field, value, previous.choices) === "YES"
          ? "그 사람은 어떤 일을 하거나 어떤 상황에 있나요?\n서비스가 필요한 이유와 연결되는 특징을 알려주세요."
          : "주변 사람이 없어도 괜찮아요.\n어떤 일을 하는 사람이 어떤 상황에서 이 서비스를 필요로 할지 떠올려볼까요?",
      example:
        "예: 혼자 쇼핑몰을 운영하며 반복 문의에 답할 시간이 부족한 판매자",
    };
  if (
    previous.phase === "traits" &&
    (needsGuidance(value) || broadCustomer(value))
  )
    return {
      ...previous,
      question:
        "직업·역할이나 불편을 겪는 상황 중 하나만 골라도 괜찮아요.\n이 서비스가 가장 필요할 것 같은 사람을 아는 만큼 적어주세요.",
    };
  return {
    phase: "confirm",
    candidate: value,
    question: "말씀해주신 특징을 첫 이용자로 이렇게 정리해볼까요?",
    choices: { ACCEPT: "이 내용으로 정리할게요", REVISE: "직접 고칠게요" },
  };
}
export function restoreGuidance(field, messages = []) {
  let state = null;
  for (const message of messages)
    if (message.role === "user")
      state = guidanceStep(field, message.content, state);
  return state;
}
// Group by public field labels without changing the existing role/content API.
export function restoreGuidanceHistory(messages, fields, answered) {
  const groups = {},
    prompts = {};
  let key = null;
  for (const message of messages) {
    const field =
      message.role === "assistant" &&
      fields.find((f) => message.content.startsWith(f.label + "\n\n"));
    if (field) {
      key = field.key;
      prompts[key] = message.content.slice(field.label.length + 2);
      groups[key] = [];
    } else if (key) groups[key].push(message);
  }
  for (const field of fields) {
    const group = groups[field.key];
    if (group && answered.has(field.key)) group.pop();
  }
  return { groups, prompts };
}
