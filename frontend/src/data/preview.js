// 화면 검수를 위한 가상 예시입니다. 서버 데이터나 실제 분석 결과가 아닙니다.
export const categories = {
  FREE: "자유 이야기",
  QNA: "질문·답변",
  TIP: "지원사업·개발 팁",
  TEAM: "팀원 모집",
};
export const samplePosts = [
  {
    id: "sample-1",
    category: "QNA",
    title: "고객 인터뷰, 첫 질문은 어떻게 시작하셨나요?",
    content:
      "첫 고객 인터뷰를 준비하고 있어요. 서비스 설명부터 하기보다 평소 겪는 문제를 먼저 물어보려고 합니다. 다른 분들은 어떤 질문으로 대화를 시작하셨나요?",
    author: "준호",
    comments: 8,
    time: "예시 게시글",
  },
  {
    id: "sample-2",
    category: "FREE",
    title: "비슷한 서비스와 차별점은 어떻게 확인하셨나요?",
    content:
      "유사 서비스를 찾은 뒤 고객과 사용 상황을 나누어 비교하고 있어요. 여러분이 사용한 비교 방법이 궁금해요.",
    author: "서연",
    comments: 12,
    time: "예시 게시글",
  },
  {
    id: "sample-3",
    category: "TIP",
    title: "지원사업 신청 전 준비한 자료를 공유해요",
    content:
      "문제 정의, 고객 인터뷰 기록, 예상 비용을 한곳에 정리해두니 다음 준비 사항을 확인하기 편했어요. 각 공고의 공식 신청 조건을 함께 확인해주세요.",
    author: "민재",
    comments: 5,
    time: "예시 게시글",
  },
  {
    id: "sample-4",
    category: "QNA",
    title: "첫 MVP는 어디까지 만들어야 할까요?",
    content:
      "핵심 가설 하나를 확인할 수 있는 범위로 기능을 줄여보려고 해요. 실제로 범위를 정했던 경험을 나눠주세요.",
    author: "수빈",
    comments: 3,
    time: "예시 게시글",
  },
];
export function blankDraft() {
  return {
    title: "",
    solution_summary: "",
    problem_statement: "",
    target_customer: "",
    core_technology: "",
    revenue_model: "",
    preparation_stage: "",
    has_mvp: null,
    mvp_answer: "UNANSWERED",
    has_funding_need: null,
    funding_answer: "UNANSWERED",
  };
}
