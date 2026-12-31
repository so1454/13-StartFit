export const riskNames = {
  FUNDING_GAP: "자금 부족",
  TECH_VALIDATION_GAP: "기술 검증 부족",
  COMPETITION_OVERLAP: "경쟁 중복",
  TECH_DIFF_REVIEW: "기술 차별성 검토",
  MARKET_VALIDATION_GAP: "시장 검증 부족",
};
export function reportDate(value) {
  if (!value || !Number.isFinite(Date.parse(value))) return "일시 미확인";
  return new Date(value).toLocaleString("ko-KR", {
    dateStyle: "medium",
    timeStyle: "short",
    timeZone: "Asia/Seoul",
  });
}
export function reportState(row) {
  if (row.status === "FAILED" || row.track_b_status === "FAILED")
    return "분석 실패";
  if (row.status === "TRACK_A_COMPLETED")
    return row.track_b_status === "COMPLETED"
      ? "최종 보고서 작성 전"
      : "시장·기업 분석 완료 · 전체 평가 대기";
  if (row.status !== "COMPLETED" || row.track_b_status !== "COMPLETED")
    return "분석 미완료";
  return row.overall_score == null ? "종합점수 보류" : row.overall_score + "점";
}
export function sourceUrl(value) {
  try {
    const url = new URL(value);
    if (["https:", "http:"].includes(url.protocol)) return url.href;
  } catch {
    /* Some sources have no public link. */
  }
  return null;
}
