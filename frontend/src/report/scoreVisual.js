// Shared overall score insight copy and 5-axis pentagon radar geometry.

export function scoreHeadline(r, m) {
  if (r.overall_score == null) {
    return {
      title: "종합점수 산출 보류",
      detail:
        m.shortReason ||
        m.reason ||
        "필수 검증 근거를 채워 다시 분석하면 종합점수가 산출됩니다.",
    };
  }
  const scored = (m.scores || []).filter((s) => Number.isFinite(s.value));
  if (!scored.length) {
    return {
      title: "종합점수 " + r.overall_score + "점",
      detail: "현재 입력과 수집 자료를 바탕으로 산출된 시범 평가 결과입니다.",
    };
  }
  const max = Math.max(...scored.map((s) => s.value));
  const min = Math.min(...scored.map((s) => s.value));
  const short = (label) => label.replace(" 구체성", "").replace(" 준비도", "");
  if (max === min) {
    return {
      title: "5개 영역 모두 " + max + "점",
      detail:
        "전반적인 준비 수준이 고르게 갖춰져 있습니다. 실제 고객 반응으로 검증을 이어가세요.",
    };
  }
  const best = scored.filter((s) => s.value === max).map((s) => short(s.label));
  const weak = scored.filter((s) => s.value === min).map((s) => short(s.label));
  return {
    title: "강점은 " + best.slice(0, 2).join("·") + " " + max + "점",
    detail:
      "반면 " +
      weak.slice(0, 2).join("·") +
      " 영역은 " +
      min +
      "점으로 우선 보완하면 점수를 끌어올릴 수 있습니다.",
  };
}

export function chartLabel(label) {
  return label === "실행 준비도" ? "실행준비도" : label;
}

export function radarGeometry(scores, cx = 112, cy = 94, maxR = 58) {
  const n = scores.length || 5;
  const pt = (i, r) => {
    const ang = -Math.PI / 2 + (2 * Math.PI * i) / n;
    return [cx + Math.cos(ang) * r, cy + Math.sin(ang) * r];
  };
  const rings = [25, 50, 75, 100].map((lvl) =>
    Array.from({ length: n }, (_, i) => {
      const [x, y] = pt(i, (lvl / 100) * maxR);
      return `${x.toFixed(1)},${y.toFixed(1)}`;
    }).join(" "),
  );
  const spokes = Array.from({ length: n }, (_, i) => {
    const [x, y] = pt(i, maxR);
    return { x1: cx, y1: cy, x2: x.toFixed(1), y2: y.toFixed(1) };
  });
  const labelOffsets = [
    { dy: -11, anchor: "middle" },
    { dx: 8, dy: 3, anchor: "start" },
    { dx: 16, dy: 18, anchor: "middle" },
    { dx: -16, dy: 18, anchor: "middle" },
    { dx: -8, dy: 3, anchor: "end" },
  ];
  const labels = scores.map((s, i) => {
    const [bx, by] = pt(i, maxR + 4);
    const off = labelOffsets[i] || { dx: 0, dy: 0, anchor: "middle" };
    return {
      text: chartLabel(s.label),
      x: (bx + (off.dx || 0)).toFixed(1),
      y: (by + (off.dy || 0)).toFixed(1),
      anchor: off.anchor,
    };
  });
  const hasAny = scores.some((s) => Number.isFinite(s.value));
  const dataPts = scores.map((s, i) => {
    const v = Number.isFinite(s.value) ? Math.max(0, Math.min(100, s.value)) : 0;
    const [x, y] = pt(i, (v / 100) * maxR);
    return { x: x.toFixed(1), y: y.toFixed(1), scored: Number.isFinite(s.value) };
  });
  const polygon = dataPts.map((p) => `${p.x},${p.y}`).join(" ");
  return { cx, cy, rings, spokes, labels, dataPts, polygon, hasAny };
}
