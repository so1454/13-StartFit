import { isExplicitAbsence } from "./answerMeaning.js";
// Keep interpretation conservative: ambiguous answers stay with the current question.
export function inputHelp(field, text) {
  if (
    !/(?:무슨\s*뜻|뭐야|뭔가요|어떻게\s*(?:적|쓰|답|입력)|뜻.*설명)/.test(text)
  )
    return "";
  if (/MVP|시제품/i.test(text))
    return "시제품·MVP는 핵심 기능을 직접 실행하거나 시험해볼 수 있는 초기 버전이에요.\n현재 질문에는 아는 만큼만 답해주세요.";
  return field?.hint || "현재 질문에 아는 만큼 답해주세요.";
}
export function outsideInputScope(text) {
  return (
    /(?:알려줘|알려주세요|추천해줘|추천해주세요|짜줘|만들어줘|작성해줘|누구야|뭐야|어때)[.!?~\s]*$/.test(
      text,
    ) ||
    /(?:아이디어|사업|서비스).{0,35}(?:고도화해줘|고도화해\s*줘|발전시켜줘|추천해줘|추천해주세요|제안해줘|개선해줘|기획해줘|만들어줘)[.!?~\s]*$/.test(
      text,
    ) ||
    /(?:날씨|맛집|주식|운세|농담|노래|여행지).{0,15}(?:알려줘|알려주세요|추천해줘|추천해주세요|어때|뭐야|해줘|해\s*줘)[.!?~\s]*$/.test(
      text,
    ) ||
    /(?:코드|프로그램).{0,10}(?:짜줘|작성해줘|만들어줘)[.!?~\s]*$/.test(text)
  );
}
export function choiceValue(field, text, choices) {
  if (Object.hasOwn(choices, text)) return text;
  const clean = (v) =>
    v
      .trim()
      .replace(/[\s.!?~]/g, "")
      .toLowerCase();
  const input = clean(text);
  if (isExplicitAbsence(text)) {
    if (field.key === "funding_answer" && "COVERED" in choices)
      return "COVERED";
    if ("NO" in choices) return "NO";
    if ("NONE" in choices) return "NONE";
  }
  for (const [key, label] of Object.entries(choices))
    if (clean(label) === input) return key;
  if (/^(?:잘)?(?:몰라요|몰라|모르겠어요|모릅니다)$/.test(input))
    return "UNKNOWN" in choices ? "UNKNOWN" : null;
  if (/^(나중에답할게요|건너뛸게요|건너뛰기)$/.test(input))
    return "SKIP" in choices
      ? "SKIP"
      : "UNANSWERED" in choices
        ? "UNANSWERED"
        : null;
  if (field.key === "preparation_stage") {
    if (
      /^(아직)?(아이디어뿐이에요|구상중이에요|아이디어만있어요|아이디어단계)$/.test(
        input,
      )
    )
      return "IDEA";
    if (/^(시제품을?만들고있어요|시제품개발중|프로토타입준비중)$/.test(input))
      return "PROTOTYPE";
    if (
      /^(핵심기능을?사용할수있어요|핵심기능이작동해요|mvp가있어요)$/.test(input)
    )
      return "MVP";
    if (/^(매출이있어요|매출이발생해요|판매중이에요)$/.test(input))
      return "REVENUE";
  }
  if (field.key === "funding_answer") {
    if (/^(네|예|넵|응|ㅇㅇ|있음|있어|있어요)$/.test(input)) return "NEEDED";
    if (/^(아니|아니요|아뇨|ㄴㄴ|없음|없어|없어요)$/.test(input))
      return "COVERED";
    if (/^(필요없어요|지원은필요없어요|현재예산으로가능해요)$/.test(input))
      return "COVERED";
    if (/^(필요해요|지원이필요해요|자금이필요해요)$/.test(input))
      return "NEEDED";
    if (/^(아직계산안했어요|비용을몰라요)$/.test(input))
      return "COST_NOT_ESTIMATED";
  }
  if ("ANSWERED" in choices && "NONE" in choices) {
    if (/^(네|예|넵|넹|응|ㅇㅇ|있음|있어|있어요|가지고있어요)$/.test(input))
      return "ANSWERED";
    if (
      /^(아니|아니요|아뇨|ㄴㄴ|없음|없어|없어요|아직없어요|아직만들지않았어요)$/.test(
        input,
      )
    )
      return "NONE";
  }
  if ("YES" in choices && "NO" in choices) {
    // Impact questions use YES to mean blocked; generic "있어요" has no such meaning.
    if (/^(네|예|넵|넹|응|ㅇㅇ|웅|맞아|맞아요|그렇습니다)$/.test(input))
      return "YES";
    if (/^(아니|아니요|아뇨|ㄴㄴ|아니에요|그렇지않아요)$/.test(input))
      return "NO";
    if (
      [
        "market_validation.validated",
        "technical_validation.tested",
        "target_customer",
      ].includes(field.key)
    ) {
      if (/^(있음|있어|있어요|해봄|해봤어요|시험해봤어요)$/.test(input))
        return "YES";
      if (
        /^(없음|없어|없어요|아직없어요|아직안해봤어요|아직해보지않았어요)$/.test(
          input,
        )
      )
        return "NO";
    }
  }
  if (["ACCEPT", "REVISE"].every((k) => k in choices)) {
    if (/^(네|예|넵|응|ㅇㅇ|맞아|맞아요|좋아요|이대로할게요)$/.test(input))
      return "ACCEPT";
    if (/^(아니|아니요|아뇨|ㄴㄴ|고칠게요|직접수정할게요)$/.test(input))
      return "REVISE";
  }
  return null;
}
export const reusedEvidence = {
  "market_validation.first_customer": "target_customer",
  "market_validation.problem": "problem_statement",
  "technical_validation.core_function": "core_technology",
};
// Tidy only presentation, preserving uncertainty, numbers and all substantive words.
export function tidyAnswer(text, key) {
  let value = text.trim();
  if (key === "title") return value;
  value = value.replace(
    /^(?:음[,，]?\s*|어[,，]?\s*|뭐\s+|그러면\s+|그럼\s+|다음은\s+)+/g,
    "",
  );
  value = value.replace(
    /(?:이겠지|겠지|일까요|인가요|이죠|겠죠)(?:요)?[?？.]*$/,
    "",
  );
  if (/^funding\.(step|period|purpose)$/.test(key))
    value = value
      .replace(/(?:이요|예요|이에요|입니다|할 거예요|할거예요)[.!?]*$/, "")
      .trim();
  value = value.replace(/[?？]+$/, "").trim();
  if (key === "funding.period")
    value = value
      .replace(/^한\s*(?=\d)/, "약 ")
      .replace(/(\d+\s*(?:개월|달|년|주|일))\s*정도$/, "약 $1")
      .replace(/^약\s+약\s+/, "약 ");
  return value || text.trim();
}
