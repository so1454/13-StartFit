// Numbered feature images are displayed whole, at their original aspect ratio.
// Other crops affect presentation only; all supplied source pixels are preserved.
export const uiScreens = {
  conversation: {
    src: "/landing/ui/step-1-conversation.png",
    width: 1637,
    height: 1209,
    fit: "contain",
    alt: "StartFit 대화에서 아이디어의 이름을 정리하는 실제 입력 화면",
  },
  comparison: {
    src: "/landing/ui/step-2-positioning.png",
    width: 2440,
    height: 1626,
    fit: "contain",
    alt: "기업 데이터와 비교해 내 아이디어의 차별화 여지와 사업화 준비도를 보여주는 실제 포지셔닝 화면",
  },
  readiness: {
    src: "/landing/ui/step-3-readiness.png",
    width: 1630,
    height: 886,
    fit: "contain",
    alt: "실제 보고서의 종합점수 84점과 다섯 영역별 준비 수준",
  },
  risks: {
    src: "/landing/ui/step-3-risks.png",
    width: 2416,
    height: 2337,
    fit: "contain",
    alt: "자금·기술 검증·경쟁·특허·시장 검증의 리스크와 실행 팁을 보여주는 실제 진단 화면",
  },
  programs: {
    src: "/landing/ui/step-4-programs.png",
    width: 2416,
    height: 1301,
    fit: "contain",
    alt: "추천 지원사업의 내용과 대상, 추천 이유 및 신청 조건 확인 화면",
  },
  community: {
    src: "/landing/ui/community-list.png",
    width: 1258,
    height: 1062,
    fit: "contain",
    alt: "고객 인터뷰, 차별점, 지원사업, 첫 MVP에 관한 예시 게시글이 있는 커뮤니티 목록",
  },
  version: {
    src: "/landing/ui/version.png",
    width: 2416,
    crop: [115, 435, 2185, 1045],
    alt: "v1과 v2의 실제 평가 비교: 시장성과 차별성은 유지되고 기술 준비도 25점, 사업모델 50점, 실행 준비도 25점 상승",
  },
  versionInputs: {
    src: "/landing/ui/version.png",
    width: 2416,
    crop: [115, 1805, 2185, 365],
    alt: "실제 버전 변경 기록: 시제품 보유, 기본 기술 시험 완료, 가격 검증 완료",
  },
  idea: {
    src: "/landing/ui/idea.png",
    width: 2880,
    crop: [520, 375, 1840, 960],
    mobileCrop: [550, 375, 1000, 980],
    alt: "내 아이디어 상세에서 새 버전을 만들고 재분석과 보고서로 이어지는 실제 화면",
  },
  reportSummary: {
    src: "/landing/ui/summary.png",
    width: 2880,
    height: 2000,
    fit: "contain",
    alt: "종합 요약: 준비 수준과 종합점수 84점을 보여주는 확정 보고서 UI",
  },
  reportMarket: {
    src: "/landing/ui/market.png",
    width: 2416,
    crop: [45, 50, 2325, 3280],
    alt: "시장과 고객: 고객·문제·수익모델과 검색 추이를 보여주는 확정 보고서 UI",
  },
  reportPatents: {
    src: "/landing/reports/page-4.png",
    width: 4961,
    crop: [0, 0, 4961, 7016],
    alt: "기업·특허: 유사 기업과 선행 특허의 검토 결과를 담은 보고서",
  },
};
