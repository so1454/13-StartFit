// Prefer the immutable report snapshot over names and operating states from the live directory.
export function reportCompanies(report) {
  const rows =
    report.track_a_handoff?.similar_companies ?? report.similar_companies ?? [];
  return [...rows].sort((a, b) => a.rank_order - b.rank_order);
}
export function similarity(value) {
  return Number.isFinite(value)
    ? Math.round(value * 1000) / 10 + "%"
    : "미확인";
}
export function operationLabel(value) {
  return (
    {
      ACTIVE: "운영 중",
      PUBLIC: "상장",
      ACQUIRED: "인수",
      CLOSED: "폐업",
      INACTIVE: "비활성",
      PAUSED: "일시 중단",
    }[value] || "운영 상태 미확인"
  );
}
