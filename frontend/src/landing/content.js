// Public landing copy. Final UI screenshots are configured in uiScreens.js.
export const landingSteps = [
  {
    id: "conversation",
    number: "01",
    label: "생각을 꺼내는 첫걸음",
    tone: "green",
    question: "아이디어는 있는데,\n무엇부터 정리해야 할까요?",
    bubble: "아직 막연한\n생각이어도 괜찮아요.",
    title: "생각나는 대로 말하면,\n아이디어의 윤곽이 잡혀요.",
    description:
      "누구를 위한 아이디어인지, 어떤 불편을 해결하는지. AI와 대화하며 필요한 내용부터 차근차근 정리해요.",
    points: ["빠진 내용만 이어서 질문", "작성 중인 아이디어는 비공개 자동저장"],
    cta: "아이디어 평가 시작하기",
    to: "/ideas/new",
  },
  {
    id: "comparison",
    number: "02",
    label: "비슷한 시작에서 발견하는 차이",
    tone: "coral",
    question: "내 아이디어와 비슷한 기업,\n이미 있지 않을까요?",
    bubble: "비슷한 시작 속에\n나만의 차이가 있어요.",
    title: "혼자 추측하는 대신,\n실제 사례와 비교해요.",
    description:
      "유사 기업은 누구를 돕고, 어떤 문제를 해결할까요? 공개 기업·시장 자료와 관련 기술을 함께 살펴봐요.",
    points: [
      "유사 기업의 공통점과 차이점",
      "시장 관심도와 관련 특허·선행 기술",
    ],
    cta: "유사 기업 비교 확인하기",
    to: "/ideas",
  },
  {
    id: "readiness",
    number: "03",
    label: "가능성만큼 중요한 준비",
    tone: "green",
    question: "혹시 놓치고 있는 위험이나\n부족한 부분은 없을까요?",
    bubble: "잘된 점도, 빈틈도\n근거로 살펴볼게요.",
    title: "지금의 준비를 살피고,\n다음에 채울 것을 알아요.",
    description:
      "시장성부터 실행 준비도까지 다섯 가지 관점으로 살펴봐요. 확인한 위험과 아직 판단하기 어려운 부분을 구분해요.",
    points: ["영역별 준비 수준과 판단 근거", "시장·기술·경쟁·자금 리스크 확인"],
    cta: "내 평가 보고서 보기",
    to: "/ideas",
  },
  {
    id: "next-step",
    number: "04",
    label: "발견에서 실행으로",
    tone: "blue",
    question: "부족한 부분을 알았다면,\n이제 무엇을 해야 할까요?",
    bubble: "작은 다음 걸음도\n함께 찾아봐요.",
    title: "필요한 지원을 찾고,\n다음 한 걸음을 정해요.",
    description:
      "아이디어와 준비 상황에 맞는 K-Startup 지원사업, 기술 검증 과제와 우선 실행할 일을 확인해요.",
    points: ["공식 공고와 지원 대상 확인", "우선순위가 있는 실행 과제"],
    cta: "맞춤 추천 확인하기",
    to: "/ideas",
  },
];
