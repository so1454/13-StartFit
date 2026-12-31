// Shared cumulative Version Review normalization, formatting, and multi-point dumbbell geometry.

const esc = (v) =>
  String(v ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#39;");

export const isFiniteNum = (v) => typeof v === "number" && Number.isFinite(v);

export function trimNum(v, decimals = 2) {
  if (!isFiniteNum(v)) return "";
  const fixed = Number(v.toFixed(decimals));
  return Number.isInteger(fixed) ? String(fixed) : String(fixed);
}

export function formatSigned(v, decimals = 2) {
  if (!isFiniteNum(v)) return "보류";
  const sign = v > 0 ? "+" : "";
  return sign + v.toFixed(decimals);
}

export function formatSignedInt(v) {
  if (!isFiniteNum(v)) return "보류";
  const n = Math.round(v);
  return (n > 0 ? "+" : "") + n + "점";
}

const SLATE_TOKEN = {
  fill: "#E2E8F0",
  stroke: "#94A3B8",
  line: "#94A3B8",
  tintBg: "#F4F7FC",
  ink: "#3A3F47",
};
const BLUE_TOKEN = {
  fill: "#BCD3F7",
  stroke: "#3D6CB9",
  line: "#5E92E0",
  tintBg: "#EBF1FC",
  ink: "#1F3A66",
};
const GREEN_TOKEN = {
  fill: "#C8F6B8",
  stroke: "#2F7D3E",
  line: "#62C370",
  tintBg: "#EEFCE9",
  ink: "#1E5429",
};
const CORAL_TOKEN = {
  fill: "#FF9270",
  stroke: "#C94D2C",
  line: "#FF9270",
  tintBg: "#FFF3EE",
  ink: "#A83A1C",
};

export function versionStyles(count) {
  if (count <= 2) return [BLUE_TOKEN, CORAL_TOKEN];
  if (count === 3) return [BLUE_TOKEN, GREEN_TOKEN, CORAL_TOKEN];
  return [SLATE_TOKEN, BLUE_TOKEN, GREEN_TOKEN, CORAL_TOKEN];
}

export function versionPalette(count) {
  return versionStyles(count).map((s) => s.fill);
}

export function versionChainText(review) {
  const versions = review?.versions || [];
  if (versions.length) {
    return versions.map((v) => "v" + v.version_no).join(" → ");
  }
  return "v" + review?.prev_version_no + " → v" + review?.curr_version_no;
}

export function splitHeadlineTwoLines(text, maxSingleLine = 22) {
  const normalized = String(text ?? "").replace(/\s+/g, " ").trim();
  if (!normalized || normalized.length <= maxSingleLine) return [normalized];
  const words = normalized.split(" ");
  if (words.length < 2) return [normalized];

  let bestIdx = 1;
  let bestScore = Infinity;
  for (let i = 1; i < words.length; i++) {
    const left = words.slice(0, i).join(" ");
    const right = words.slice(i).join(" ");
    const commaBonus = left.endsWith(",") ? 5 : 0;
    const scoreBonus = right.startsWith("종합점수") ? 4 : 0;
    const score = Math.abs(left.length - right.length) - commaBonus - scoreBonus;
    if (score < bestScore) {
      bestScore = score;
      bestIdx = i;
    }
  }
  return [words.slice(0, bestIdx).join(" "), words.slice(bestIdx).join(" ")];
}

export function omittedLabel(review) {
  const count = Number(review?.omitted_count || 0);
  if (count <= 0) return "";
  const nos = Array.isArray(review?.omitted_version_nos) ? review.omitted_version_nos : [];
  if (count <= 2 && nos.length === count) {
    return "앞 " + count + "개 버전(" + nos.map((n) => "v" + n).join("·") + ") 생략";
  }
  return "앞 " + count + "개 버전 생략";
}

export function versionLegendItems(review) {
  const versions = review?.versions || [];
  const styles = versionStyles(versions.length);
  return versions.map((v, i) => {
    const s = styles[Math.min(i, styles.length - 1)];
    return {
      version_no: v.version_no,
      label: "v" + v.version_no,
      color: s.fill,
      stroke: s.stroke,
      line: s.line,
      tintBg: s.tintBg,
      ink: s.ink,
    };
  });
}

export function formatDeltaBadge(row) {
  const status = row?.status;
  if (status === "UP") {
    return { text: "+" + trimNum(row.delta), tone: "up" };
  }
  if (status === "DOWN") {
    return { text: trimNum(row.delta), tone: "down" };
  }
  if (status === "SAME") {
    return { text: "유지", tone: "same" };
  }
  if (status === "NEWLY_SCORED") {
    return { text: "보류→" + trimNum(row.curr), tone: "up" };
  }
  if (status === "BECAME_PENDING") {
    return { text: trimNum(row.prev) + "→보류", tone: "down" };
  }
  return { text: "보류", tone: "pending" };
}

export function formatContributionMeta(item) {
  if (!item) return "";
  if (item.newly_scored) {
    return trimNum(item.curr) + "점 산출 × " + trimNum(item.weight) + "%";
  }
  const dir = item.delta > 0 ? "상승" : "하락";
  return trimNum(Math.abs(item.delta)) + "점 " + dir + " × " + trimNum(item.weight) + "%";
}

export function overallHeadlineValue(overall) {
  if (!overall) return { value: "보류", meta: "", tone: "pending" };
  if (overall.status === "NEWLY_SCORED") {
    return {
      value: "보류 → " + trimNum(overall.curr_score, 0) + "점",
      meta: "필수 검증 보완 완료",
      tone: "up",
    };
  }
  if (overall.status === "BECAME_PENDING") {
    return {
      value: trimNum(overall.prev_score, 0) + "점 → 보류",
      meta: "필수 근거 재확인 필요",
      tone: "down",
    };
  }
  if (overall.status === "STILL_PENDING" || !isFiniteNum(overall.weighted_delta)) {
    return {
      value: "보류 유지",
      meta: "미확인 영역 보완 후 산출",
      tone: "pending",
    };
  }
  const tone = overall.weighted_delta > 0 ? "up" : overall.weighted_delta < 0 ? "down" : "same";
  return {
    value: formatSigned(overall.weighted_delta, 2),
    meta: "정수 점수 차이 " + formatSignedInt(overall.score_delta),
    tone,
  };
}

export function normalizeVersionReview(report) {
  const raw = report?.version_review ?? report?.market_tech_analysis?.version_review ?? null;
  if (!raw || typeof raw !== "object") return null;
  if (!Array.isArray(raw.scores) || !raw.scores.length || !raw.overall) return null;

  const versions =
    Array.isArray(raw.versions) && raw.versions.length >= 2
      ? raw.versions
      : [
          { version_no: raw.prev_version_no },
          { version_no: raw.curr_version_no },
        ];

  const scores = raw.scores.map((row) => {
    const points =
      Array.isArray(row.points) && row.points.length >= 2
        ? row.points
        : [
            { version_no: versions[0].version_no, score: row.prev ?? null },
            { version_no: versions[versions.length - 1].version_no, score: row.curr ?? null },
          ];
    return { ...row, points };
  });

  const inputChanges = Array.isArray(raw.input_changes)
    ? raw.input_changes.map((item) => {
        const values =
          Array.isArray(item.values) && item.values.length === versions.length
            ? item.values
            : [item.before, item.after];
        return { ...item, values };
      })
    : [];

  return {
    max_visible: Number(raw.max_visible || 4),
    total_version_count: Number(raw.total_version_count || versions.length),
    omitted_count: Number(raw.omitted_count || 0),
    omitted_version_nos: Array.isArray(raw.omitted_version_nos) ? raw.omitted_version_nos : [],
    versions,
    prev_version_no: raw.prev_version_no ?? versions[0].version_no,
    immediate_prev_version_no:
      raw.immediate_prev_version_no ?? versions[versions.length - 2]?.version_no ?? raw.prev_version_no,
    curr_version_no: raw.curr_version_no ?? versions[versions.length - 1].version_no,
    prev_report_id: raw.prev_report_id ?? null,
    headline: String(raw.headline || ""),
    subcopy: String(raw.subcopy || ""),
    overall: raw.overall,
    scores,
    contributions: Array.isArray(raw.contributions) ? raw.contributions : [],
    other_changed_count: Number(raw.other_changed_count || 0),
    input_changes: inputChanges,
    unchanged_note:
      raw.unchanged_note && typeof raw.unchanged_note === "object"
        ? {
            title: String(raw.unchanged_note.title || "아직 바뀌지 않은 부분"),
            body: String(raw.unchanged_note.body || ""),
          }
        : null,
  };
}

const CONCENTRIC_RADII = [
  [7.0],
  [10.6, 5.8],
  [11.2, 8.0, 4.8],
  [11.8, 9.0, 6.4, 4.0],
];

function buildRowPointsAndSegments(row, versions, styles, sx, y) {
  const rawPoints = (row.points || []).map((p, idx) => {
    const style = styles[Math.min(idx, styles.length - 1)];
    return {
      idx,
      version_no: p.version_no ?? versions[idx]?.version_no,
      score: isFiniteNum(p.score) ? p.score : null,
      fill: style.fill,
      stroke: style.stroke,
      line: style.line,
      isLatest: idx === (row.points || []).length - 1,
    };
  });

  const validPoints = rawPoints.filter((p) => p.score !== null);
  const hasPending = validPoints.length < rawPoints.length;

  // Color each transition line using the destination version's StartFit point color
  const segments = [];
  const usedSpans = [];
  for (let i = 0; i < validPoints.length - 1; i++) {
    const a = validPoints[i];
    const b = validPoints[i + 1];
    if (a.score === b.score) continue;
    const minS = Math.min(a.score, b.score);
    const maxS = Math.max(a.score, b.score);
    const dir = b.score > a.score ? 1 : -1;
    const overlapsOpposite = usedSpans.some(
      (s) => s.dir !== dir && Math.max(s.minS, minS) < Math.min(s.maxS, maxS),
    );
    const yOff = overlapsOpposite ? 3.5 : 0;
    usedSpans.push({ minS, maxS, dir });
    segments.push({
      x1: Number(sx(a.score).toFixed(1)),
      x2: Number(sx(b.score).toFixed(1)),
      y: Number((y + yOff).toFixed(1)),
      color: b.line,
      strokeWidth: overlapsOpposite ? 2.2 : 3.0,
    });
  }

  // Group identical scores so overlapping dots form crisp concentric pastel rings (oldest outer -> newest inner)
  const byScore = new Map();
  for (const p of validPoints) {
    const key = String(p.score);
    if (!byScore.has(key)) byScore.set(key, []);
    byScore.get(key).push(p);
  }

  const dots = [];
  for (const p of validPoints) {
    const group = byScore.get(String(p.score));
    const count = group.length;
    const pos = group.indexOf(p);
    const radiiSet = CONCENTRIC_RADII[Math.min(count - 1, CONCENTRIC_RADII.length - 1)];
    const r = count === 1 ? (p.isLatest ? 7.6 : 6.8) : radiiSet[pos];
    dots.push({
      version_no: p.version_no,
      cx: Number(sx(p.score).toFixed(1)),
      cy: Number(y.toFixed(1)),
      r,
      color: p.fill,
      stroke: p.stroke,
      strokeWidth: count === 1 ? 1.6 : 1.2,
    });
  }

  return { hasPending, segments, dots };
}

export function dumbbellGeometry(review, { width = 660, rowHeight = 46, padTop = 34, padBottom = 14 } = {}) {
  const plotLeft = 146;
  const plotRight = width - 92;
  const plotW = plotRight - plotLeft;
  const versions = review?.versions || [];
  const styles = versionStyles(versions.length);
  const rowsData = review?.scores || [];
  const height = padTop + rowsData.length * rowHeight + padBottom;
  const sx = (v) => plotLeft + (Math.max(0, Math.min(100, v)) / 100) * plotW;

  const ticks = [0, 25, 50, 75, 100].map((val) => ({
    val,
    x: Number(sx(val).toFixed(1)),
  }));

  const rows = rowsData.map((row, idx) => {
    const y = padTop + idx * rowHeight + rowHeight / 2;
    const { hasPending, segments, dots } = buildRowPointsAndSegments(row, versions, styles, sx, y);
    const badge = formatDeltaBadge(row);
    return {
      key: row.key || String(idx),
      label: row.label,
      y: Number(y.toFixed(1)),
      hasPending,
      segments,
      dots,
      badge,
    };
  });

  return {
    width,
    height,
    plotLeft,
    plotRight,
    gridTop: padTop - 4,
    gridBottom: height - padBottom,
    ticks,
    rows,
  };
}

export function buildDumbbellSvg(review, opts = {}) {
  const geo = dumbbellGeometry(review, opts);
  const grid = geo.ticks
    .map(
      (t) =>
        `<line x1="${t.x}" y1="${geo.gridTop}" x2="${t.x}" y2="${geo.gridBottom}" stroke="#DCE4F0" stroke-width="1"/>` +
        `<text x="${t.x}" y="${geo.gridTop - 9}" text-anchor="middle" font-size="11.5" font-weight="600" fill="#6E7582">${t.val}</text>`,
    )
    .join("");

  const rowsMarkup = geo.rows
    .map((r) => {
      const guide = r.hasPending
        ? `<line x1="${geo.plotLeft}" y1="${r.y}" x2="${geo.plotRight}" y2="${r.y}" stroke="#CBD5E1" stroke-width="1.2" stroke-dasharray="3 4"/>`
        : "";
      const segs = r.segments
        .map(
          (s) =>
            `<line x1="${s.x1}" y1="${s.y}" x2="${s.x2}" y2="${s.y}" stroke="${s.color}" stroke-width="${s.strokeWidth}" stroke-linecap="round"/>`,
        )
        .join("");
      const dots = r.dots
        .map(
          (d) =>
            `<circle cx="${d.cx}" cy="${d.cy}" r="${d.r}" fill="${d.color}" stroke="${d.stroke}" stroke-width="${d.strokeWidth}"/>`,
        )
        .join("");
      const badgeColor =
        r.badge.tone === "up"
          ? "#3D6CB9"
          : r.badge.tone === "down"
            ? "#C94D2C"
            : "#6E7582";
      const badgeWeight = r.badge.tone === "same" || r.badge.tone === "pending" ? "500" : "700";

      return (
        `<text x="12" y="${(r.y + 4.5).toFixed(1)}" font-size="13" font-weight="600" fill="#22252A">${esc(r.label)}</text>` +
        guide +
        segs +
        dots +
        `<text x="${geo.width - 12}" y="${(r.y + 4.5).toFixed(1)}" text-anchor="end" font-size="12.5" font-weight="${badgeWeight}" fill="${badgeColor}">${esc(r.badge.text)}</text>`
      );
    })
    .join("");

  return (
    `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 ${geo.width} ${geo.height}" style="width:100%;height:auto;display:block;">` +
    grid +
    rowsMarkup +
    `</svg>`
  );
}
