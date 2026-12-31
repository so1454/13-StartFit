import { ABSENT } from "./answerMeaning.js";
export const interview = [
  {
    key: "solution_summary",
    label: "아이디어 설명",
    limit: 10000,
    question: "어떤 아이디어를 생각하고 있나요?",
    hint: "아직 구체적인 계획이 없어도 괜찮아요.\n누가, 어떤 상황에서, 어떤 도움을 받는지 아는 만큼 적어주세요.",
    example: "예: 쇼핑몰에 들어오는 반복 문의를 자동으로 분류해 주는 서비스",
  },
  {
    key: "title",
    label: "아이디어 이름",
    limit: 150,
    question: "이 아이디어를 뭐라고 부르면 좋을까요?",
    hint: "내 아이디어 목록에서 알아볼 수 있는 임시 이름도 좋아요.",
    example: "예: 쇼핑몰 문의 정리 도우미 · 임시 이름도 괜찮아요.",
  },
  {
    key: "target_customer",
    label: "목표 고객",
    limit: 200,
    question: "이 서비스를 가장 먼저 사용할 사람은 누구인가요?",
    hint: "직업·생활 상황과 이 서비스가 필요한 이유를 함께 적어주세요.\n나이와 성별을 모두 정할 필요는 없어요.",
    example: "예: 혼자서 온라인 쇼핑몰을 운영하는 판매자",
  },
  {
    key: "problem_statement",
    label: "해결하려는 문제",
    limit: 10000,
    question: "그 고객은 지금 어떤 불편을 겪고 있나요?",
    hint: "그 사람이 언제 무엇을 하다가 불편한지 알려주세요.\n지금 해결하는 방법과 어려운 점을 적으면 비슷한 기업과 비교하기 좋아요.",
    example: "예: 같은 문의에 답하느라 매일 두 시간씩 걸려요.",
  },
  {
    key: "core_technology",
    label: "핵심 기능·기술",
    limit: 200,
    optional: true,
    question: "그 문제를 어떤 기능이나 기술로 해결할 계획인가요?",
    hint: "사용자가 무엇을 하면 어떤 도움을 받는지 적어주세요.\n기술 이름을 몰라도 괜찮아요. 생각한 기능만으로도 유사 기술을 살펴볼 수 있어요.",
    example: "예: 문의 내용을 읽고 유형에 따라 자동 분류해요.",
  },
  {
    key: "revenue_model",
    label: "수익모델",
    limit: 100,
    optional: true,
    question: "누가 어떤 방식으로 비용을 지불하게 될까요?",
    hint: "예를 들어 월 이용료, 판매 수수료, 제품 판매가 있어요.\n아직 정하지 않았다면 나중에 답해도 괜찮아요.",
    example: "예: 판매자가 월 구독료를 내요.",
  },
  {
    key: "preparation_stage",
    label: "제품 준비 단계",
    question: "현재 아이디어는 어디까지 준비됐나요?",
    hint: "이 제품 자체가 어디까지 준비됐는지 선택해주세요.\n프로토타입은 시험용 시제품, MVP는 핵심 기능을 직접 써볼 수 있는 초기 버전이에요.",
    choices: {
      IDEA: "아이디어 단계",
      PROTOTYPE: "프로토타입 준비 단계",
      MVP: "MVP 단계",
      REVENUE: "매출 발생 단계",
    },
  },
  {
    key: "mvp_answer",
    label: "MVP 보유 여부",
    question: "직접 사용해 볼 수 있는 시제품이나 MVP가 있나요?",
    hint: "핵심 기능을 직접 실행하거나 시험해볼 수 있는 초기 버전이 있는지 묻는 질문이에요.\n고객에게 사용해보게 한 경험은 뒤에서 따로 확인할게요.",
    choices: {
      ANSWERED: "있어요",
      NONE: "아직 없어요",
      UNKNOWN: "잘 모르겠어요",
      UNANSWERED: "나중에 답할게요",
    },
  },
  {
    key: "funding_answer",
    label: "자금 지원 필요 여부",
    question: "지금 이 아이디어에 자금 지원이 필요한가요?",
    hint: "자금 부족 가능성과 도움이 될 지원사업을 살펴볼 때 참고해요.",
    choices: {
      NEEDED: "지원이 필요해요",
      COVERED: "현재 예산으로 진행할 수 있어요",
      COST_NOT_ESTIMATED: "아직 필요한 비용을 계산해보지 않았어요",
    },
  },
];

export function registrationPayload(draft) {
  const { mvp_answer, funding_answer, ...fields } = draft;
  for (const key of ["core_technology", "revenue_model"])
    if (fields[key] === ABSENT) fields[key] = null;
  return {
    ...fields,
    supplemental_inputs: {
      responses: {
        has_mvp: {
          answer_status: mvp_answer,
          value: draft.has_mvp === true ? true : null,
        },
        has_funding_need: {
          answer_status:
            draft.has_funding_need === null ? "UNKNOWN" : "ANSWERED",
          selected_option: funding_answer,
          value: draft.has_funding_need,
        },
      },
    },
  };
}
