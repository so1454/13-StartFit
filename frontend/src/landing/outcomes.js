// Checked against embeddings.py, parallel_fetcher.py, handoff.py,
// recommender.py and Track B program matching. OpenDART is conditional on
// stored company signals; it is not a live lookup for every analysis.
export const analysisSources = [
  {
    name: "Y Combinator",
    logo: "/landing/logos/yc.svg",
    type: "글로벌 스타트업 · yc-oss 공개 데이터",
    evidence: "기업 소개 · 고객 · 해결하는 문제",
    result: "해외 유사 기업 비교",
    tone: "coral",
  },
  {
    name: "KDB 넥스트라운드",
    logo: "/landing/logos/kdb.png",
    type: "국내 스타트업 · 한국산업은행 공개 자료",
    evidence: "참여 기업 정보 · 사업 소개",
    result: "국내 유사 기업 비교",
    tone: "coral",
  },
  {
    name: "KIPRIS",
    logo: "/landing/logos/kipris.svg",
    type: "특허 · 선행 기술",
    evidence: "관련 특허의 제목 · 초록 · 기술 내용",
    result: "기술 차별화 검토",
    tone: "green",
  },
  {
    name: "OpenDART",
    logo: "/landing/logos/opendart.png",
    type: "기업 공시 · 저장된 공시 근거가 있는 경우",
    evidence: "확보된 공시 정보 · 기업 운영 근거",
    result: "기업 사례의 근거 보강",
    tone: "green",
  },
  {
    name: "NAVER",
    logo: "/landing/logos/naver.svg",
    type: "뉴스 · 데이터랩 검색 관심도",
    evidence: "관련 기사 · 검색 관심도의 상대 추이",
    result: "시장 동향 살펴보기",
    tone: "blue",
  },
  {
    name: "K-Startup",
    logo: "/landing/logos/kstartup.png",
    type: "창업지원사업 · 창업진흥원 공개 공고",
    evidence: "사업 내용 · 모집 대상 · 신청 기간",
    result: "맞춤 지원사업 추천",
    tone: "blue",
  },
];
