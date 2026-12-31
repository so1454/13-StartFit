import { scoring } from "./model.js";
import { sourceUrl } from "../data/report.js";
import { similarity } from "../data/companies.js";
import { excerpt, programCopy } from "./reading.js";
import { BENCHMARK_POINTS, BENCHMARK_STATS } from "./startupBenchmark.js";
import { buildCoverLeafArtSvg } from "./coverArt.js";
import {
  dumbbellGeometry,
  formatContributionMeta,
  formatSigned,
  formatSignedInt,
  isFiniteNum,
  omittedLabel,
  overallHeadlineValue,
  splitHeadlineTwoLines,
  versionChainText,
  versionLegendItems,
} from "./versionReview.js";

// User-specified 5-color palette + Waymark contrast anchors
const CORAL = "#FF9270";
const CORAL_INK = "#C94D2C";
const CORAL_SOFT = "#FFE6DD";
const CORAL_SOFT_INK = "#A83A1C";

const GREEN = "#C8F6B8";
const GREEN_INK = "#2F7D3E";
const GREEN_BORDER = "#8AD974";
const GREEN_TEXT = "#1E5429";

const BLUE = "#BCD3F7";
const BLUE_INK = "#3D6CB9";
const BLUE_TEXT = "#1F3A66";

const TOP_BG = "#EBF1FC"; // Top 30%
const BOT_BG = "#FCFDFC"; // Bottom 70%

const INK = "#22252A";
const TEXT = "#3A3F47";
const MUTED = "#6E7582";
const DARK = "#2C3037";
const DARK_CARD = "#3E4249";
const BORDER = "#E4E9F2";
const SOFT_BG = "#F4F7FC";
const WHITE = "#FFFFFF";
const GRID_LINE = "#D5DDEA";

const heading = (text, color = INK) => ({
  text,
  noWrap: true,
  bold: true,
  fontSize: 11.8,
  color,
  margin: [0, 9, 0, 4],
});
const line = (text, opts = {}) => ({
  text: String(text || ""),
  margin: [0, 2, 0, 2],
  color: TEXT,
  ...opts,
});
const note = (text, opts = {}) => ({
  ...line(text),
  fontSize: 8.2,
  color: MUTED,
  ...opts,
});
const section = (n, title) => ({
  text: n ? n + "   " + title : title,
  noWrap: true,
  bold: true,
  fontSize: 19,
  color: INK,
  margin: [0, 0, 0, 8],
  pageBreak: "before",
});
const link = (text, url) =>
  sourceUrl(url)
    ? { text, link: sourceUrl(url), decoration: "underline", color: BLUE_INK }
    : { text };
const rule = (w = 509, thickness = 0.65, margin = [0, 6, 0, 6], color = BORDER) => ({
  canvas: [
    {
      type: "line",
      x1: 0,
      x2: w,
      y1: 0,
      y2: 0,
      lineWidth: thickness,
      lineColor: color,
    },
  ],
  margin,
});
const eyebrow = (text, color = BLUE_INK) => ({
  text,
  fontSize: 7.8,
  bold: true,
  color,
  characterSpacing: 0.6,
});
const scoreText = (s) => (s.value == null ? "보류" : s.value + "점");

function chip(label, bgColor, textColor = INK, width = "auto", fontSize = 7.4) {
  return {
    table: {
      widths: [width],
      body: [
        [
          {
            text: label,
            color: textColor,
            bold: true,
            fontSize,
            fillColor: bgColor,
            alignment: "center",
            noWrap: true,
          },
        ],
      ],
    },
    layout: {
      hLineWidth: () => 0,
      vLineWidth: () => 0,
      paddingLeft: () => 5.5,
      paddingRight: () => 5.5,
      paddingTop: () => 2,
      paddingBottom: () => 2,
    },
    margin: [0, 0.5, 0, 0.5],
  };
}

function outlinePill(label, borderColor, textColor, width = 38) {
  return {
    table: {
      widths: [width],
      body: [
        [
          {
            text: label,
            color: textColor,
            bold: true,
            fontSize: 6.9,
            fillColor: WHITE,
            alignment: "center",
            noWrap: true,
          },
        ],
      ],
    },
    layout: {
      hLineWidth: () => 0.95,
      vLineWidth: () => 0.95,
      hLineColor: () => borderColor,
      vLineColor: () => borderColor,
      paddingLeft: () => 4,
      paddingRight: () => 4,
      paddingTop: () => 1.2,
      paddingBottom: () => 1.2,
    },
    margin: [0, 0.5, 0, 0],
  };
}

function pillLine(label, borderColor, textColor, bodyText, pillWidth = 34) {
  return {
    columns: [
      { width: pillWidth + 9, stack: [outlinePill(label, borderColor, textColor, pillWidth)] },
      { width: "*", text: bodyText, color: INK, fontSize: 8.3, lineHeight: 1.22 },
    ],
    columnGap: 4,
    margin: [0, 2, 0, 1],
  };
}

function statusChip(risk) {
  const bucket =
    risk.status === "NO_GAP_FOUND"
      ? "OK"
      : risk.status === "CONFIRMED_GAP" && risk.severity === "HIGH"
        ? "HIGH"
        : risk.status === "CONFIRMED_GAP" && risk.severity === "MEDIUM"
          ? "MED"
          : risk.status === "CONFIRMED_GAP" && risk.severity === "LOW"
            ? "LOW"
            : "REVIEW";
  const meta = {
    HIGH: { bg: CORAL, fg: INK, text: "▲ " + risk.label },
    MED: { bg: CORAL_SOFT, fg: CORAL_SOFT_INK, text: "■ " + risk.label },
    LOW: { bg: BLUE, fg: BLUE_TEXT, text: "● " + risk.label },
    REVIEW: { bg: BLUE, fg: BLUE_TEXT, text: "● " + risk.label },
    OK: { bg: GREEN, fg: GREEN_TEXT, text: "✓ " + risk.label },
  }[bucket];
  return chip(meta.text, meta.bg, meta.fg, 68, 7.3);
}

function pageSummaryBox(title, bodyText, accent = BLUE, titleColor = BLUE_INK) {
  return {
    margin: [0, 9, 0, 0],
    unbreakable: true,
    table: {
      widths: ["*"],
      body: [
        [
          {
            fillColor: WHITE,
            stack: [
              { text: title, bold: true, fontSize: 8.9, color: titleColor, margin: [0, 0, 0, 2.5] },
              { text: String(bodyText || ""), fontSize: 8.8, lineHeight: 1.32, color: INK },
            ],
          },
        ],
      ],
    },
    layout: {
      hLineWidth: () => 0.65,
      vLineWidth: (i) => (i === 0 ? 4 : 0.65),
      hLineColor: () => BORDER,
      vLineColor: (i) => (i === 0 ? accent : BORDER),
      paddingLeft: () => 12,
      paddingRight: () => 12,
      paddingTop: () => 8,
      paddingBottom: () => 8,
    },
  };
}

function whiteCard(stack, opts = {}) {
  return {
    margin: opts.margin || [0, 0, 0, 0],
    unbreakable: opts.unbreakable !== false,
    table: {
      widths: ["*"],
      body: [[{ fillColor: opts.fill || WHITE, stack }]],
    },
    layout: {
      hLineWidth: () => opts.borderWidth ?? 0.65,
      vLineWidth: () => opts.borderWidth ?? 0.65,
      hLineColor: () => opts.borderColor || BORDER,
      vLineColor: () => opts.borderColor || BORDER,
      paddingLeft: () => opts.padX ?? 12,
      paddingRight: () => opts.padX ?? 12,
      paddingTop: () => opts.padY ?? 10,
      paddingBottom: () => opts.padY ?? 10,
    },
  };
}

function table(headers, widths, rows, compact = false) {
  const tight = compact === "tight";
  const xtight = compact === "xtight";
  return {
    table: {
      headerRows: 1,
      dontBreakRows: rows.every((row) => JSON.stringify(row).length < 620),
      keepWithHeaderRows: 1,
      widths,
      body: [
        headers.map((text) => ({
          text,
          bold: true,
          fontSize: xtight ? 7.6 : tight ? 8.0 : 8.4,
          color: MUTED,
          fillColor: SOFT_BG,
        })),
        ...rows,
      ],
    },
    fontSize: xtight ? 7.8 : tight ? 8.2 : compact ? 8.7 : 9.0,
    lineHeight: xtight ? 1.13 : tight ? 1.18 : compact ? 1.24 : 1.28,
    layout: {
      fillColor: (i) => (i === 0 ? SOFT_BG : WHITE),
      hLineWidth: (i) => (i === 0 ? 0.8 : i === 1 ? 0.9 : 0.45),
      vLineWidth: () => 0,
      hLineColor: (i) => (i === 1 ? BORDER : "#E8EDF5"),
      paddingTop: () => (xtight ? 2.8 : tight ? 3.8 : compact ? 4.8 : 6),
      paddingBottom: () => (xtight ? 2.8 : tight ? 3.8 : compact ? 4.8 : 6),
      paddingLeft: () => 6,
      paddingRight: () => 6,
    },
  };
}

function pageBackground(currentPage) {
  // Exact 30% top (#EBF1FC) / 70% bottom (#FCFDFC) split on A4 (595.28 x 841.89 pt)
  const topH = 252.57;
  const shapes = [
    { type: "rect", x: 0, y: 0, w: 595.28, h: topH, color: TOP_BG },
    { type: "rect", x: 0, y: topH, w: 595.28, h: 841.89 - topH, color: BOT_BG },
  ];
  if (currentPage === 1) {
    // Waymark-inspired subtle vertical editorial grid lines on cover
    for (let x = 54; x < 595; x += 54) {
      shapes.push({
        type: "line",
        x1: x,
        y1: 0,
        x2: x,
        y2: 841.89,
        lineWidth: 0.45,
        lineColor: GRID_LINE,
      });
    }
    // Bottom horizontal divider line echoing Waymark p.1
    shapes.push({
      type: "line",
      x1: 43,
      y1: 718,
      x2: 552.28,
      y2: 718,
      lineWidth: 0.8,
      lineColor: "#9AA2AE",
    });
  }
  return { canvas: shapes };
}

function coverGraphicSvg() {
  // Signature leaf motif echoing StartFit logo's `i` dot in exact 5-color palette
  return buildCoverLeafArtSvg(510, 380);
}

function cover(r, m, logo) {
  return [
    {
      columns: [
        { svg: logo, width: 92 },
        {
          text: "Startup Strategy Guide",
          alignment: "right",
          fontSize: 8.5,
          color: MUTED,
          characterSpacing: 0.8,
          margin: [0, 6, 0, 0],
        },
      ],
      margin: [0, -14, 0, 0],
    },
    {
      margin: [0, 56, 0, 0],
      stack: [
        { text: "AI 창업 전략 리포트", bold: true, fontSize: 11.5, color: BLUE_INK, margin: [0, 0, 0, 10] },
        { text: "창업전략가이드", bold: true, fontSize: 40, color: INK, lineHeight: 1.14 },
        { text: "REPORT", fontSize: 34, color: TEXT, characterSpacing: 2.2, margin: [0, 2, 0, 0] },
      ],
    },
    {
      svg: coverGraphicSvg(),
      width: 470,
      alignment: "center",
      margin: [0, 18, 0, 0],
    },
    {
      margin: [0, 118, 0, 0],
      columns: [
        {
          width: "auto",
          table: {
            widths: ["auto"],
            body: [
              [
                {
                  text: (m.authorNickname || "예비창업자") + "님",
                  bold: true,
                  fontSize: 20,
                  color: INK,
                  fillColor: GREEN,
                },
              ],
            ],
          },
          layout: {
            hLineWidth: () => 0,
            vLineWidth: () => 0,
            paddingLeft: () => 6,
            paddingRight: () => 6,
            paddingTop: () => 2,
            paddingBottom: () => 2,
          },
        },
        {
          width: "*",
          stack: [
            { text: excerpt(m.title, 34), bold: true, fontSize: 12.5, color: INK, alignment: "right" },
            {
              text:
                m.date +
                "  ·  아이디어 v" +
                r.version_no +
                "  ·  스타트업 " +
                BENCHMARK_STATS.total.toLocaleString("ko-KR") +
                "곳 기준",
              fontSize: 8.8,
              color: MUTED,
              alignment: "right",
              margin: [0, 3, 0, 0],
            },
          ],
          margin: [12, 2, 0, 0],
        },
      ],
    },
  ];
}

function fidelityDonut(fidelity) {
  const total = Math.max(0, Math.min(100, fidelity.score || 0));
  const r = 34;
  const c = 2 * Math.PI * r;
  const dash = ((total / 100) * c).toFixed(2);
  const gap = (c - (total / 100) * c).toFixed(2);
  const ringColor = fidelity.low_confidence ? CORAL : GREEN;
  const svg =
    '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 92 92">' +
    `<circle cx="46" cy="46" r="${r}" fill="none" stroke="${TOP_BG}" stroke-width="11"/>` +
    `<circle cx="46" cy="46" r="${r}" fill="none" stroke="${ringColor}" stroke-width="11" stroke-dasharray="${dash} ${gap}" stroke-linecap="round" transform="rotate(-90 46 46)"/>` +
    "</svg>";
  return {
    columns: [
      {
        width: 78,
        stack: [
          { svg, width: 78 },
          {
            text: String(total),
            bold: true,
            fontSize: 17,
            color: INK,
            alignment: "center",
            relativePosition: { x: 0, y: -52 },
          },
          {
            text: "/ 100점",
            fontSize: 6.8,
            color: MUTED,
            alignment: "center",
            relativePosition: { x: 0, y: -32 },
          },
        ],
      },
      {
        width: "*",
        stack: fidelity.parts.map((p) => ({
          columns: [
            { width: "*", text: p.label, fontSize: 7.4, color: TEXT },
            {
              width: 30,
              text: p.score + "/" + p.max,
              fontSize: 7.4,
              bold: true,
              color: p.score >= 16 ? GREEN_INK : p.score >= 10 ? BLUE_INK : CORAL_INK,
              alignment: "right",
            },
          ],
          margin: [0, 2, 0, 2],
        })),
        margin: [2, 6, 0, 0],
      },
    ],
    columnGap: 6,
  };
}

function scatterChartSvg(pos) {
  const W = 258;
  const H = 148;
  const padL = 22;
  const padB = 12;
  const padT = 8;
  const padR = 10;
  const pw = W - padL - padR;
  const ph = H - padT - padB;
  const sx = (v) => padL + (Math.max(0, Math.min(5, v)) / 5) * pw;
  const sy = (v) => padT + ph - (Math.max(0, Math.min(5, v)) / 5) * ph;
  const mx = sx(pos.mean_x ?? 2.5);
  const my = sy(pos.mean_y ?? 2.5);
  const ux = sx(pos.x ?? 2.5);
  const uy = sy(pos.y ?? 2.5);

  const dots = BENCHMARK_POINTS.map(
    ([x, y]) =>
      `<circle cx="${sx(x).toFixed(1)}" cy="${sy(y).toFixed(1)}" r="2.0" fill="${BLUE}" fill-opacity="0.78"/>`,
  ).join("");

  const gridLines = [1, 2, 3, 4]
    .map(
      (t) =>
        `<line x1="${sx(t).toFixed(1)}" y1="${padT}" x2="${sx(t).toFixed(1)}" y2="${padT + ph}" stroke="#E6ECF5" stroke-width="0.6" stroke-dasharray="2 3"/>` +
        `<line x1="${padL}" y1="${sy(t).toFixed(1)}" x2="${padL + pw}" y2="${sy(t).toFixed(1)}" stroke="#E6ECF5" stroke-width="0.6" stroke-dasharray="2 3"/>`,
    )
    .join("");

  const starPts = [];
  for (let i = 0; i < 10; i++) {
    const rad = i % 2 === 0 ? 7.2 : 3.2;
    const ang = (Math.PI / 5) * i - Math.PI / 2;
    starPts.push(`${(ux + Math.cos(ang) * rad).toFixed(1)},${(uy + Math.sin(ang) * rad).toFixed(1)}`);
  }

  return (
    `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 ${W} ${H}">` +
    `<rect x="${padL}" y="${padT}" width="${pw}" height="${ph}" rx="4" fill="${BOT_BG}" stroke="${BORDER}" stroke-width="0.8"/>` +
    gridLines +
    dots +
    `<line x1="${mx.toFixed(1)}" y1="${padT}" x2="${mx.toFixed(1)}" y2="${padT + ph}" stroke="${DARK}" stroke-opacity="0.45" stroke-width="0.9" stroke-dasharray="3 3"/>` +
    `<line x1="${padL}" y1="${my.toFixed(1)}" x2="${padL + pw}" y2="${my.toFixed(1)}" stroke="${DARK}" stroke-opacity="0.45" stroke-width="0.9" stroke-dasharray="3 3"/>` +
    `<circle cx="${ux.toFixed(1)}" cy="${uy.toFixed(1)}" r="10.5" fill="${CORAL}" fill-opacity="0.26"/>` +
    `<polygon points="${starPts.join(" ")}" fill="${CORAL}" stroke="${WHITE}" stroke-width="1.3"/>` +
    "</svg>"
  );
}

function deltaChip(label, delta, color) {
  const up = delta >= 0;
  return {
    table: {
      widths: ["*", "auto"],
      body: [
        [
          {
            stack: [
              { text: label, fontSize: 6.9, bold: true, color: MUTED },
              { text: "스타트업 평균 대비", fontSize: 6.4, color: TEXT },
            ],
            fillColor: WHITE,
          },
          {
            text: (up ? "▲ " : "▼ ") + Math.abs(delta).toFixed(1),
            fontSize: 12,
            bold: true,
            color: up ? color : CORAL_INK,
            fillColor: WHITE,
            alignment: "right",
            margin: [0, 2, 0, 0],
          },
        ],
      ],
    },
    layout: {
      hLineWidth: () => 0.6,
      vLineWidth: () => 0.6,
      hLineColor: () => "#D8E5F8",
      vLineColor: () => "#D8E5F8",
      paddingLeft: () => 7,
      paddingRight: () => 7,
      paddingTop: () => 5,
      paddingBottom: () => 5,
    },
  };
}

function koreanSectionHeader(label, headline, color = BLUE_INK) {
  return [
    { ...eyebrow(label, color), margin: [0, 0, 0, 4], pageBreak: "before" },
    {
      text: splitHeadlineTwoLines(headline).join("\n"),
      bold: true,
      fontSize: 17.5,
      color: INK,
      lineHeight: 1.26,
      margin: [0, 0, 0, 8],
    },
  ];
}

function overview(r, m) {
  const pos = m.positioning;
  const fid = m.fidelity;
  return [
    { text: "", pageBreak: "before" },
    eyebrow("01 / 종합 요약", BLUE_INK),
    {
      text: splitHeadlineTwoLines(m.pageHeadlines.overview).join("\n"),
      bold: true,
      fontSize: 17.5,
      color: INK,
      lineHeight: 1.26,
      margin: [0, 4, 0, 4],
    },
    line((m.authorNickname || "예비창업자") + "님의 ‘" + m.title + "’ · " + m.lead, { fontSize: 8.8, color: TEXT }),
    note(
      (m.authorNickname || "예비창업자") +
        "님  ·  " +
        m.date +
        "  ·  평가 보고서 v" +
        r.version_no,
      { margin: [0, 1, 0, 10] },
    ),

    // Row 1: Two Bento cards bridging the 30/70 background split
    {
      columns: [
        // Left: Fidelity white card
        {
          width: 212,
          stack: [
            whiteCard(
              [
                { text: "사용자 답변 성실도", bold: true, fontSize: 9.2, color: fid.low_confidence ? CORAL_INK : GREEN_INK },
                {
                  text: fid.low_confidence
                    ? "일부 답변이 비어 있어 추가 입력이 필요합니다"
                    : "핵심 정보가 충실해 분석 신뢰도가 안정적입니다",
                  bold: true,
                  fontSize: 9.0,
                  color: INK,
                  margin: [0, 3, 0, 10],
                  lineHeight: 1.25,
                },
                fidelityDonut(fid),
                rule(188, 0.5, [0, 14, 0, 5], BORDER),
                {
                  text: "• 기준 점수(" + fid.threshold + "점) 이하이면 분석 정확도가 낮아질 수 있어요.",
                  fontSize: 6.9,
                  color: fid.low_confidence ? CORAL_INK : MUTED,
                  lineHeight: 1.25,
                },
              ],
              { padX: 11, padY: 11 },
            ),
          ],
        },
        // Right: Split white top + pastel blue (#EBF1FC) bottom positioning card
        {
          width: "*",
          table: {
            widths: ["*"],
            body: [
              [
                {
                  fillColor: WHITE,
                  columns: [
                    {
                      width: "*",
                      stack: [
                        { text: "나의 창업준비 유형", bold: true, fontSize: 8.6, color: BLUE_INK },
                        { text: pos.archetype, bold: true, fontSize: 15, color: INK, margin: [0, 2, 0, 2] },
                        { text: excerpt(pos.archetype_desc, 52), fontSize: 7.4, color: MUTED, lineHeight: 1.2 },
                      ],
                    },
                    {
                      width: 68,
                      stack: [chip(BENCHMARK_STATS.total.toLocaleString("ko-KR") + "곳 기준", TOP_BG, BLUE_INK, 62, 6.8)],
                      alignment: "right",
                    },
                  ],
                },
              ],
              [
                {
                  fillColor: TOP_BG,
                  stack: [
                    { svg: scatterChartSvg(pos), width: 262, alignment: "center" },
                    {
                      columns: [
                        { text: "← 경쟁 밀집", fontSize: 6.7, color: MUTED },
                        { text: "★ 나의 위치 (" + pos.x.toFixed(1) + ", " + pos.y.toFixed(1) + ")", fontSize: 6.9, bold: true, color: INK, alignment: "center" },
                        { text: "차별화 여지 →", fontSize: 6.7, bold: true, color: BLUE_INK, alignment: "right" },
                      ],
                      margin: [8, 2, 6, 6],
                    },
                    {
                      columns: [
                        deltaChip("시장 차별화 지수", pos.delta_x, BLUE_INK),
                        deltaChip("사업화 준비도", pos.delta_y, GREEN_INK),
                      ],
                      columnGap: 7,
                    },
                  ],
                },
              ],
            ],
          },
          layout: {
            hLineWidth: (i) => (i === 1 ? 0 : 0.65),
            vLineWidth: () => 0.65,
            hLineColor: () => BORDER,
            vLineColor: () => BORDER,
            paddingLeft: () => 10,
            paddingRight: () => 10,
            paddingTop: (i) => (i === 0 ? 10 : 8),
            paddingBottom: (i) => (i === 0 ? 8 : 9),
          },
        },
      ],
      columnGap: 11,
    },

    // Row 2: Light (분석 요약) vs Dark Charcoal (지금 바로 해볼 일) contrast pair
    {
      margin: [0, 12, 0, 0],
      columns: [
        {
          width: r.executive_summary ? "*" : 0,
          stack: r.executive_summary
            ? [
                whiteCard(
                  [
                    { text: m.summaryLabel, bold: true, fontSize: 9.2, color: BLUE_INK, margin: [0, 0, 0, 5] },
                    { text: r.executive_summary, fontSize: 9.2, lineHeight: 1.48, color: INK },
                  ],
                  { padX: 13, padY: 12 },
                ),
              ]
            : [],
        },
        {
          width: r.executive_summary ? 210 : "*",
          stack: [
            whiteCard(
              [
                { text: "지금 바로 해볼 일", bold: true, fontSize: 8.5, color: CORAL, margin: [0, 0, 0, 4] },
                { text: m.focusTitle, bold: true, fontSize: 10.5, color: WHITE, lineHeight: 1.3, margin: [0, 0, 0, 4] },
                { text: m.focusNext, fontSize: 8.5, color: "#E5E7EB", lineHeight: 1.4 },
              ],
              { fill: DARK_CARD, borderColor: DARK_CARD, borderWidth: 0, padX: 13, padY: 12 },
            ),
          ],
        },
      ],
      columnGap: r.executive_summary ? 11 : 0,
    },

    // Row 3: Full-width 5-area score pill strip + dark charcoal total badge
    whiteCard(
      [
        {
          columns: [
            { width: 64, text: "5개 영역 점수", bold: true, fontSize: 8.4, color: INK, margin: [0, 4, 0, 0] },
            {
              width: "*",
              columns: m.scores.map((s) => {
                const bg =
                  s.value == null
                    ? SOFT_BG
                    : s.value >= 90
                      ? GREEN
                      : s.value < 70
                        ? CORAL_SOFT
                        : SOFT_BG;
                const fg =
                  s.value == null
                    ? MUTED
                    : s.value >= 90
                      ? GREEN_TEXT
                      : s.value < 70
                        ? CORAL_SOFT_INK
                        : INK;
                return chip(
                  s.label.replace(" 구체성", "").replace(" 준비도", "") + " " + (s.value == null ? "보류" : s.value),
                  bg,
                  fg,
                  "auto",
                  7.0,
                );
              }),
              columnGap: 4,
            },
            {
              width: 82,
              stack: [chip(m.total, DARK, WHITE, 76, 8.0)],
              alignment: "right",
            },
          ],
          columnGap: 6,
        },
        ...(m.shortReason || m.reason
          ? [note(m.shortReason || m.reason, { fontSize: 7.4, margin: [0, 5, 0, 0] })]
          : []),
      ],
      { margin: [0, 12, 0, 0], padX: 11, padY: 9 },
    ),
  ];
}

function chart(series) {
  const width = 238 / series.length;
  const barW = Math.min(34, width * 0.56);
  const maxVal = Math.max(...series.map((v) => v.ratio || 0), 1);
  return {
    columnGap: 0,
    columns: series.map((v) => {
      const h = (v.ratio || 0) * 0.72;
      const isPeak = v.ratio === maxVal && v.ratio > 0;
      return {
        width,
        alignment: "center",
        stack: [
          {
            text: String(v.ratio),
            fontSize: 7.8,
            bold: isPeak,
            color: isPeak ? INK : MUTED,
            margin: [0, 72 - h, 0, 3],
          },
          {
            canvas: [
              {
                type: "rect",
                x: (width - barW) / 2,
                y: 0,
                w: barW,
                h: Math.max(h, 0.5),
                color: isPeak ? DARK : BLUE,
              },
            ],
          },
          { text: v.period || "미확인", fontSize: 7.4, color: isPeak ? INK : MUTED, bold: isPeak, margin: [0, 4, 0, 0] },
        ],
      };
    }),
  };
}

function newsColumns(a) {
  const rows = [];
  const links = a.market_news.map((n) => ({
    ...link(n.title || "기사 제목 미확인", a.sources?.[n.source_ref]?.source_url),
    fontSize: 8.3,
    margin: [0, 0, 0, 3],
  }));
  for (let i = 0; i < links.length; i += 2) {
    rows.push({
      columns: [links[i], links[i + 1] || { text: "" }],
      columnGap: 16,
    });
  }
  return rows;
}

function market(r, m) {
  const a = r.track_a_handoff || {};
  const plots = [];
  for (let i = 0; i < m.series.length; i += 5) {
    plots.push({
      unbreakable: true,
      stack: [chart(m.series.slice(i, i + 5))],
      margin: [0, 4, 0, 2],
    });
  }
  return [
    ...koreanSectionHeader("02 / 시장과 고객", m.pageHeadlines.market, BLUE_INK),
    whiteCard(
      [
        {
          columns: [
            {
              width: 222,
              stack: [
                outlinePill("사업모델·수요 진단", BLUE, BLUE_INK, 82),
                line(m.bmSummary, { fontSize: 8.9, lineHeight: 1.4, color: INK, margin: [0, 6, 0, 4] }),
                note(
                  [
                    m.trend?.keywords?.join(" · "),
                    [m.trend?.start_date, m.trend?.end_date].filter(Boolean).join(" ~ "),
                  ]
                    .filter(Boolean)
                    .join("\n"),
                  { fontSize: 7.3 },
                ),
              ],
            },
            {
              width: "*",
              stack: [
                { text: "검색 관심도 추이", bold: true, fontSize: 9.2, color: INK, margin: [0, 0, 0, 4] },
                ...(plots.length ? plots : [line("조회 자료 미확인", { fontSize: 8.8 })]),
                note("최고 시점=100 상대값이며 마지막 기간은 집계 일수가 짧을 수 있습니다.", { fontSize: 7.0, margin: [0, 4, 0, 0] }),
              ],
            },
          ],
          columnGap: 18,
        },
      ],
      { padX: 13, padY: 11 },
    ),
    { ...heading("사업모델 검증 항목"), margin: [0, 11, 0, 5] },
    table(
      ["구분", m.hasExtract ? "입력 요약" : "분석 당시 입력", "이렇게 확인해 보세요"],
      [58, "*", 188],
      [
        [{ text: "● 아이디어", bold: true, color: INK }, m.displayIdea.solution_summary || "미확인", m.bmMetrics.solution],
        [{ text: "● 목표 고객", bold: true, color: INK }, excerpt(m.displayIdea.target_customer, 120) || "미확인", m.bmMetrics.target_customer],
        [{ text: "● 고객 문제", bold: true, color: INK }, excerpt(m.displayIdea.problem_statement, 200) || "미확인", m.bmMetrics.problem],
        [{ text: "● 수익모델", bold: true, color: INK }, excerpt(m.displayIdea.revenue_model, 120) || "미확인", m.bmMetrics.revenue_model],
      ],
      "tight",
    ),
    ...(m.hasExtract
      ? [note("한영 혼합 입력은 한국어 문장을 발췌했습니다. 전체 원문은 웹 보고서에서 볼 수 있습니다.")]
      : []),
    ...(a.market_news?.length
      ? [{ ...heading("관련 기사"), margin: [0, 9, 0, 4] }, ...newsColumns(a)]
      : []),
    pageSummaryBox("시장과 고객 분석 요약", m.pageSummaries.market, GREEN, GREEN_INK),
  ];
}

function landscape(r, m) {
  const rawItems = r.track_a_handoff?.patent_search?.items || [];
  const reviewedDone = r.patent_review_summary?.relevance_review_status === "COMPLETE";
  const allItems = m.patents.length
    ? m.patents.map((p) => [
        p.application_no || "미확인",
        p.patent_snapshot?.title || "제목 미확인",
        p.match_reason || "판단 보류",
      ])
    : rawItems.map((p) => [
        p.application_no || "미확인",
        p.title || "미확인",
        reviewedDone ? "핵심 기능 비관련" : "검토 대기",
      ]);
  const items = !m.patents.length ? allItems.slice(0, 5) : allItems;
  const hiddenPatents = allItems.length - items.length;
  const checks = (r.market_tech_analysis?.analytical_hypotheses || []).slice(0, 3);
  const checkSvg =
    '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 14 14"><circle cx="7" cy="7" r="6.5" fill="' +
    BLUE +
    '"/><path d="M3.8 7.2l2.1 2.1 4.3-4.5" fill="none" stroke="' +
    BLUE_TEXT +
    '" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"/></svg>';

  return [
    ...koreanSectionHeader("03 / 경쟁 환경과 선행 특허", m.pageHeadlines.landscape, BLUE_INK),
    heading("유사 기업"),
    ...(m.companies.length
      ? [
          table(
            ["기업", "유사도", "추천 이유"],
            [110, 52, "*"],
            m.companies.map((c) => [
              { text: c.name, bold: true, color: INK },
              chip(similarity(c.similarity_score), DARK, WHITE, 40, 7.2),
              c.recommendation_reason || "근거 미확인",
            ]),
            "tight",
          ),
        ]
      : [whiteCard([line(m.caveat || "비교 가능한 기업 자료를 확인하지 못했습니다.", { fontSize: 8.8 })], { padY: 8 })]),
    ...(m.sampleNote ? [note(m.sampleNote, { margin: [0, 3, 0, 2] })] : []),
    ...(m.examples.length
      ? [
          heading("참고할 만한 사례"),
          note("일부 기능이나 고객이 겹치는 사례입니다. 경쟁 중복 평가와 차별성 점수에서 제외했습니다."),
          table(
            ["기업", "비교할 점"],
            [110, "*"],
            m.examples.map((item) => [link(item.name, item.source_url), item.reason]),
            "tight",
          ),
        ]
      : []),
    heading("기술 및 특허 검토"),
    line(m.patent, { fontSize: 8.9 }),
    note("핵심 기술 · " + (m.displayIdea.core_technology || "미확인"), { margin: [0, 1, 0, 4] }),
    ...(items.length
      ? [
          table(
            ["출원번호", "발명의 명칭", "검토 결과"],
            [86, 175, "*"],
            items.map(([appNo, title, result]) => [
              { text: appNo, fontSize: 7.6, color: TEXT },
              { text: title, color: INK },
              result === "핵심 기능 비관련"
                ? chip(result, GREEN, GREEN_TEXT, "auto", 7.0)
                : result === "검토 대기"
                  ? chip(result, BLUE, BLUE_TEXT, "auto", 7.0)
                  : result,
            ]),
            "tight",
          ),
          ...(hiddenPatents > 0
            ? [note("검토한 " + allItems.length + "건 중 대표 " + items.length + "건입니다. 전체 목록은 웹 보고서에서 확인할 수 있습니다.")]
            : []),
        ]
      : [line("표시할 특허 후보가 없습니다.", { fontSize: 8.8 })]),
    ...(checks.length
      ? [
          whiteCard(
            [
              {
                columns: [
                  { width: 88, text: "확인해보세요", bold: true, fontSize: 10.2, color: INK },
                  {
                    width: "*",
                    stack: checks.map((h) => ({
                      columns: [
                        { width: 13, svg: checkSvg, margin: [0, 1, 0, 0] },
                        { width: "*", text: h, fontSize: 8.6, lineHeight: 1.3, color: INK },
                      ],
                      columnGap: 5,
                      margin: [0, 1.5, 0, 1.5],
                    })),
                  },
                ],
                columnGap: 8,
              },
            ],
            { fill: TOP_BG, borderColor: "#D8E5F8", margin: [0, 10, 0, 0], padX: 12, padY: 10 },
          ),
        ]
      : []),
    pageSummaryBox("경쟁 환경과 선행 특허 분석 요약", m.pageSummaries.landscape, BLUE, BLUE_INK),
  ];
}

function actions(r, m) {
  const planTasks = m.coreTasks || m.tasks;
  return [
    ...koreanSectionHeader("04 / 리스크와 실행 계획", m.pageHeadlines.risks, CORAL_INK),
    ...(m.risks.length
      ? [
          table(
            ["영역", "상태", "핵심 포인트와 실행 팁"],
            [74, 80, "*"],
            m.risks.map((x) => {
              const tips = (r.market_tech_analysis?.risk_interpretations || [])
                .filter((h) => h.risk_type === x.risk_type)
                .slice(0, 1);
              return [
                { text: x.name, bold: true, color: INK },
                statusChip(x),
                {
                  stack: [
                    { text: x.display_fact || x.evidence_fact, color: TEXT, fontSize: 8.0, lineHeight: 1.18 },
                    ...tips.map((h) => pillLine("주의", CORAL, CORAL_INK, h.hypothesis_detail, 26)),
                    ...(x.action ? [pillLine("실행 팁", BLUE, BLUE_INK, x.action, 36)] : []),
                  ],
                },
              ];
            }),
            "xtight",
          ),
        ]
      : [whiteCard([line("진단 결과 미확인", { fontSize: 8.8 })], { padY: 8 })]),
    { ...heading("실행 로드맵"), margin: [0, 8, 0, 3] },
    ...(planTasks.length
      ? [
          table(
            ["순위", "일정", "핵심 과제"],
            [28, 50, "*"],
            planTasks.map((t, i) => [
              chip(String(i + 1).padStart(2, "0"), DARK, WHITE, 18, 7.0),
              { text: t.phase, color: MUTED, fontSize: 7.8 },
              t.suggestion
                ? {
                    stack: [
                      { text: t.title, bold: true, color: INK, fontSize: 8.3, margin: [0, 0, 0, 1.5] },
                      pillLine("실행 팁", BLUE, BLUE_INK, t.suggestion.method, 36),
                      pillLine("확인 포인트", GREEN_BORDER, GREEN_INK, t.suggestion.observe, 46),
                    ],
                  }
                : { text: t.title, bold: true, color: INK },
            ]),
            "xtight",
          ),
          ...(m.programTaskCount > 0
            ? [note("지원사업 공고 검토 " + m.programTaskCount + "건은 다음 장 '05 추천 지원사업'에 따로 모았습니다.", { fontSize: 7.5, margin: [0, 2, 0, 0] })]
            : []),
        ]
      : [
          line(
            r.result_available && r.recommendations
              ? "추천된 실행 과제가 없습니다."
              : "저장된 추천 결과를 확인할 수 없습니다.",
            { fontSize: 8.8 },
          ),
        ]),
    { ...pageSummaryBox("리스크와 실행 계획 분석 요약", m.pageSummaries.risks, CORAL, CORAL_INK), margin: [0, 7, 0, 0] },
  ];
}

function resources(r, m) {
  const stripeColors = [BLUE, GREEN, CORAL];
  const badgePairs = [
    [BLUE, BLUE_TEXT],
    [GREEN, GREEN_TEXT],
    [CORAL_SOFT, CORAL_SOFT_INK],
  ];
  return [
    ...koreanSectionHeader("05 / 추천 지원사업", m.pageHeadlines.programs, GREEN_INK),
    note("분석일 기준 추천 순서입니다. 공고명을 누르면 원문이 열리며, 신청 전 업종·지역·업력 조건을 확인하세요."),
    ...m.programs.map((p, i) => {
      const copy = programCopy(p);
      const accent = stripeColors[i % 3];
      const [numBg, numFg] = badgePairs[i % 3];
      return {
        unbreakable: true,
        margin: [0, 5.5, 0, 0],
        table: {
          widths: ["*"],
          body: [
            [
              {
                fillColor: WHITE,
                stack: [
                  {
                    columns: [
                      {
                        width: 24,
                        stack: [chip(String(i + 1).padStart(2, "0"), numBg, numFg, 17, 7.2)],
                      },
                      {
                        width: "*",
                        ...link(excerpt(p.title || "제목 미확인", 92), p.source_url),
                        bold: true,
                        fontSize: 9.6,
                        color: INK,
                      },
                      {
                        width: 82,
                        stack: [chip("마감 " + (p.deadline || "미확인"), DARK, WHITE, 74, 7.0)],
                        alignment: "right",
                      },
                    ],
                    columnGap: 6,
                    margin: [0, 0, 0, 4],
                  },
                  {
                    columns: [
                      { width: 46, text: "지원 내용", bold: true, fontSize: 8.0, color: BLUE_INK },
                      { width: "*", text: copy.summary, fontSize: 8.2, color: TEXT, lineHeight: 1.24 },
                    ],
                    margin: [2, 0.8, 0, 1.5],
                  },
                  {
                    columns: [
                      { width: 46, text: "추천 이유", bold: true, fontSize: 8.0, color: GREEN_INK },
                      { width: "*", text: copy.reason, bold: true, fontSize: 8.2, color: INK, lineHeight: 1.24 },
                    ],
                    margin: [2, 0.8, 0, 1.5],
                  },
                  {
                    columns: [
                      { width: 46, text: "신청 대상", bold: true, fontSize: 8.0, color: MUTED },
                      { width: "*", text: copy.target, fontSize: 8.0, color: MUTED, lineHeight: 1.2 },
                    ],
                    margin: [2, 0.8, 0, 0],
                  },
                ],
              },
            ],
          ],
        },
        layout: {
          hLineWidth: () => 0.65,
          vLineWidth: (idx) => (idx === 0 ? 3.5 : 0.65),
          hLineColor: () => BORDER,
          vLineColor: (idx) => (idx === 0 ? accent : BORDER),
          paddingLeft: () => 9,
          paddingRight: () => 9,
          paddingTop: () => 6.5,
          paddingBottom: () => 6.5,
        },
      };
    }),
    pageSummaryBox("추천 지원사업 분석 요약", m.pageSummaries.programs, GREEN, GREEN_INK),
  ];
}

function dumbbellCanvas(vr) {
  const trackW = 290;
  const srcW = 660;
  const geo = dumbbellGeometry(vr, { width: srcW, rowHeight: 24, padTop: 10, padBottom: 10 });
  const plotW = geo.plotRight - geo.plotLeft;
  const mapX = (x) => ((x - geo.plotLeft) / plotW) * trackW;

  const tickRow = {
    columns: [
      { width: 88, text: "" },
      {
        width: trackW,
        stack: [
          {
            columns: [0, 25, 50, 75, 100].map((t, i) => ({
              width: i === 4 ? "auto" : trackW / 4,
              text: String(t),
              fontSize: 7.2,
              color: MUTED,
              alignment: "left",
            })),
          },
        ],
      },
      { width: "*", text: "" },
    ],
    margin: [0, 0, 0, 3],
  };

  const rows = geo.rows.map((row) => {
    const shapes = [0, 25, 50, 75, 100].map((t) => ({
      type: "line",
      x1: (t / 100) * trackW,
      x2: (t / 100) * trackW,
      y1: 0,
      y2: 20,
      lineWidth: 0.6,
      lineColor: "#DCE4F0",
    }));
    if (row.hasPending) {
      shapes.push({
        type: "line",
        x1: 0,
        x2: trackW,
        y1: 10,
        y2: 10,
        lineWidth: 0.8,
        lineColor: "#CBD5E1",
        dash: { length: 3, space: 3 },
      });
    }
    for (const seg of row.segments) {
      const yOff = seg.y - row.y;
      shapes.push({
        type: "line",
        x1: mapX(seg.x1),
        x2: mapX(seg.x2),
        y1: 10 + yOff * 0.7,
        y2: 10 + yOff * 0.7,
        lineWidth: 2.0,
        lineColor: seg.color,
      });
    }
    for (const dot of row.dots) {
      const rad = Math.max(2.6, dot.r * 0.62);
      shapes.push({
        type: "ellipse",
        x: mapX(dot.cx),
        y: 10,
        r1: rad,
        r2: rad,
        color: dot.color,
        lineColor: dot.stroke,
        lineWidth: 1.0,
      });
    }
    const badgeColor =
      row.badge.tone === "up" ? BLUE_INK : row.badge.tone === "down" ? CORAL_INK : MUTED;
    return {
      columns: [
        { width: 88, text: row.label, fontSize: 8.6, bold: true, color: INK, margin: [0, 5, 0, 0] },
        { width: trackW, canvas: shapes },
        {
          width: "*",
          text: row.badge.text,
          fontSize: 8.4,
          bold: row.badge.tone !== "same" && row.badge.tone !== "pending",
          color: badgeColor,
          alignment: "right",
          margin: [0, 5, 0, 0],
        },
      ],
      columnGap: 6,
      margin: [0, 2, 0, 2],
    };
  });

  return { stack: [tickRow, ...rows] };
}

function versionReviewSection(r, m) {
  const vr = m.versionReview;
  const kpiTotal = overallHeadlineValue(vr.overall);
  const contribs = vr.contributions || [];
  const versions = vr.versions || [];
  const vCount = versions.length;
  const isMulti = vCount >= 3;
  const chainText = versionChainText(vr);
  const omitText = omittedLabel(vr);
  const legendText = versionLegendItems(vr)
    .map((l) => l.label)
    .join("  /  ");

  const kpiColumns = [0, 1].map((idx) => {
    const item = contribs[idx];
    if (!item) {
      return whiteCard(
        [
          { text: idx === 0 && !contribs.length ? "변동 영역" : "기타 영역", fontSize: 7.8, bold: true, color: MUTED },
          { text: idx === 0 && !contribs.length ? "0개" : "유지", fontSize: 17, bold: true, color: MUTED, margin: [0, 3, 0, 2] },
          { text: idx === 0 && !contribs.length ? "5개 영역 점수 유지" : "추가 점수 변동 없음", fontSize: 7.4, color: MUTED },
        ],
        { padX: 11, padY: 9 },
      );
    }
    const isDown = !item.newly_scored && item.weighted_delta < 0;
    const valText = item.newly_scored
      ? "+" + item.weighted_delta.toFixed(2)
      : formatSigned(item.weighted_delta, 2);
    const chipBg = isDown ? CORAL_SOFT : idx === 0 ? BLUE : GREEN;
    const chipFg = isDown ? CORAL_SOFT_INK : idx === 0 ? BLUE_TEXT : GREEN_TEXT;
    const valColor = isDown ? CORAL_INK : idx === 0 ? BLUE_INK : GREEN_INK;
    return whiteCard(
      [
        {
          columns: [
            { width: "*", text: item.label, fontSize: 8.2, bold: true, color: INK, margin: [0, 2, 0, 0] },
            { width: "auto", stack: [chip("비중 " + item.weight + "%", chipBg, chipFg, "auto", 6.8)] },
          ],
          columnGap: 4,
        },
        { text: valText, fontSize: 18, bold: true, color: valColor, margin: [0, 4, 0, 2] },
        { text: formatContributionMeta(item), fontSize: 7.4, color: MUTED },
      ],
      { padX: 11, padY: 9, borderColor: BORDER },
    );
  });

  const metaParts = [isMulti ? "v" + vr.prev_version_no + "→v" + vr.curr_version_no + " " + kpiTotal.meta : kpiTotal.meta];
  if (isMulti && isFiniteNum(vr.overall?.immediate_score_delta)) {
    metaParts.push(
      "직전 v" + vr.immediate_prev_version_no + " 대비 " + formatSignedInt(vr.overall.immediate_score_delta),
    );
  }
  if (vr.other_changed_count > 0) {
    metaParts.push("외 " + vr.other_changed_count + "개 영역 포함");
  }

  kpiColumns.push(
    whiteCard(
      [
        { text: isMulti ? "누적 가중합 변화" : "가중합 변화", fontSize: 8.2, bold: true, color: CORAL },
        {
          text: kpiTotal.value,
          fontSize: kpiTotal.value.length > 8 ? 14 : 18,
          bold: true,
          color: kpiTotal.tone === "up" ? GREEN : kpiTotal.tone === "down" ? CORAL : WHITE,
          margin: [0, 4, 0, 2],
        },
        { text: metaParts.filter(Boolean).join(" · "), fontSize: 7.2, color: "#E5E7EB" },
      ],
      { fill: DARK_CARD, borderColor: DARK_CARD, borderWidth: 0, padX: 11, padY: 9 },
    ),
  );

  const legendArr = versionLegendItems(vr);
  const tableWidths =
    vCount === 2 ? [115, 175, "*"] : vCount === 3 ? [86, 132, 132, "*"] : [78, 102, 102, 102, "*"];
  const inputRows = (vr.input_changes || []).slice(0, 5).map((item) => {
    const vals = item.values || [item.before, item.after];
    return [
      { text: item.label, bold: true, color: INK },
      ...vals.map((val, i) => {
        const changed = i > 0 && val !== vals[i - 1];
        const isLast = i === vals.length - 1;
        const leg = legendArr[i];
        return {
          text: !item.changed && isLast ? val + " (유지)" : val,
          bold: changed,
          color: changed && leg ? leg.ink : i === 0 ? MUTED : TEXT,
          fillColor: changed && leg ? leg.tintBg : WHITE,
        };
      }),
    ];
  });

  return [
    { text: "", pageBreak: "before" },
    eyebrow(
      "06 / 버전 변화 리뷰   ·   " +
        chainText +
        (isMulti ? " 누적 변화" : " 비교") +
        (vr.omitted_count > 0 ? "   ·   " + omitText : ""),
      BLUE_INK,
    ),
    {
      text: splitHeadlineTwoLines(vr.headline).join("\n"),
      bold: true,
      fontSize: 17.5,
      color: INK,
      lineHeight: 1.26,
      margin: [0, 4, 0, 4],
    },
    line(vr.subcopy, { fontSize: 8.8, color: TEXT, margin: [0, 0, 0, 10] }),
    whiteCard(
      [
        {
          columns: [
            { text: "영역별 변화", bold: true, fontSize: 9.2, color: INK },
            {
              text: legendText + "  /  단위 점",
              fontSize: 7.6,
              color: MUTED,
              alignment: "right",
            },
          ],
          margin: [0, 0, 0, 6],
        },
        dumbbellCanvas(vr),
      ],
      { margin: [0, 0, 0, 10], padX: 12, padY: 10 },
    ),
    {
      columns: kpiColumns,
      columnGap: 10,
      margin: [0, 0, 0, 10],
    },
    ...(inputRows.length
      ? [
          table(
            ["변경한 입력", ...versions.map((v) => "v" + v.version_no)],
            tableWidths,
            inputRows,
            vCount >= 4 ? "xtight" : "tight",
          ),
        ]
      : []),
    ...(vr.omitted_count > 0
      ? [note(omitText + " · 최근 " + vCount + "개 버전의 점수 및 입력 변화를 표시했습니다.", { margin: [0, 4, 0, 0] })]
      : []),
    ...(vr.unchanged_note?.body
      ? [
          pageSummaryBox(
            vr.unchanged_note.title || "아직 바뀌지 않은 부분",
            vr.unchanged_note.body,
            BLUE,
            BLUE_INK,
          ),
        ]
      : []),
  ];
}

function method(r, m) {
  const values = m.scores.map((s) => s.value + " × " + s.weight + "%").join(" + ");
  const review = r.patent_review_summary;
  const pageLabel = (m.versionReview ? "07" : "06") + " / 평가 방법과 자료 출처";
  const scopeBullets = [
    "시장 검색량, 특허 초록 비교, 공고 추천은 사업화 준비를 돕는 참고 자료이며 법적 침해 판단이나 신청 자격 확정이 아닙니다.",
    "내부 기업 DB(" + BENCHMARK_STATS.total.toLocaleString("ko-KR") + "곳)에 없는 경쟁사나 오프라인 대안이 실제 시장에 존재할 수 있습니다.",
    review?.delivered_unique_count
      ? "특허 후보 " +
        review.delivered_unique_count +
        "건 중 " +
        review.reviewed_unique_count +
        "건의 초록을 핵심 기능과 대조했습니다(관련 " +
        (review.related_unique_count ?? 0) +
        "건)."
      : "수집된 특허 후보가 없거나 검토 대기 상태입니다.",
  ];

  return [
    ...koreanSectionHeader(pageLabel, m.pageHeadlines.method, BLUE_INK),
    table(
      ["평가 영역", "비중", "점수", "판단 근거"],
      [78, 32, 46, "*"],
      m.friendlyScores.map((s) => [
        { text: s.label, bold: true, color: INK },
        { text: s.weight + "%", color: MUTED },
        chip(
          scoreText(s),
          s.value == null ? SOFT_BG : s.value >= 90 ? DARK : s.value < 70 ? CORAL_SOFT : BLUE,
          s.value == null ? MUTED : s.value >= 90 ? WHITE : s.value < 70 ? CORAL_SOFT_INK : BLUE_TEXT,
          36,
          7.2,
        ),
        s.friendlyProof,
      ]),
      "tight",
    ),
    heading("점수 산출 기준"),
    {
      columns: [
        {
          width: "*",
          stack: [
            { text: "영역별 반영 비중", bold: true, fontSize: 8.5, color: BLUE_INK, margin: [0, 0, 0, 3] },
            ...scoring.slice(0, 2).map((t) => ({
              text: "• " + t,
              fontSize: 8.2,
              color: TEXT,
              lineHeight: 1.3,
              margin: [0, 1.5, 0, 1.5],
            })),
          ],
        },
        {
          width: "*",
          stack: [
            { text: "세부 산정 방식", bold: true, fontSize: 8.5, color: BLUE_INK, margin: [0, 0, 0, 3] },
            {
              text: "• " + scoring[2],
              fontSize: 8.2,
              color: TEXT,
              lineHeight: 1.3,
              margin: [0, 1.5, 0, 1.5],
            },
            ...(m.calculation
              ? [
                  {
                    margin: [0, 4, 0, 0],
                    table: {
                      widths: ["*"],
                      body: [
                        [
                          {
                            text: values + " = " + m.calculation,
                            fillColor: TOP_BG,
                            color: BLUE_TEXT,
                            bold: true,
                            fontSize: 7.8,
                          },
                        ],
                      ],
                    },
                    layout: {
                      hLineWidth: () => 0,
                      vLineWidth: () => 0,
                      paddingLeft: () => 7,
                      paddingRight: () => 7,
                      paddingTop: () => 4,
                      paddingBottom: () => 4,
                    },
                  },
                ]
              : []),
          ],
        },
      ],
      columnGap: 18,
    },
    heading("자료 출처와 조사 범위"),
    {
      ...line(""),
      text: m.sources.split(" · ").map((name, i) => ({
        text: (i ? "  ·  " : "") + name,
        noWrap: name.length <= 40,
      })),
      fontSize: 8.6,
      bold: true,
      color: INK,
      margin: [0, 2, 0, 5],
    },
    whiteCard(
      scopeBullets.map((b) => ({
        text: "• " + b,
        fontSize: 8.2,
        color: TEXT,
        lineHeight: 1.32,
        margin: [0, 1.5, 0, 1.5],
      })),
      { fill: SOFT_BG, borderColor: BORDER, padX: 11, padY: 8 },
    ),
    pageSummaryBox(
      r.overall_score == null ? "종합점수가 보류된 이유와 다음 단계" : m.total + " · 점수 활용 안내",
      m.pendingExplain,
      BLUE,
      BLUE_INK,
    ),
  ];
}

export function reportDefinition(r, m, logo) {
  return {
    info: { title: m.title, author: "StartFit" },
    pageSize: "A4",
    pageMargins: [43, 62, 43, 46],
    background: pageBackground,
    header: (currentPage) =>
      currentPage === 1
        ? null
        : {
            margin: [43, 22, 43, 0],
            stack: [
              {
                columns: [
                  { svg: logo, width: 64 },
                  {
                    ...eyebrow(
                      "분석 기준월   " +
                        (m.date.match(/^\d{4}\. \d{1,2}/)?.[0] || "—"),
                      MUTED,
                    ),
                    alignment: "right",
                    margin: [0, 5, 0, 0],
                  },
                ],
              },
              rule(509, 0.7, [0, 6, 0, 0], "#D5DFEE"),
            ],
          },
    footer: (n, total) =>
      n === 1
        ? null
        : {
            margin: [43, 0, 43, 0],
            fontSize: 8,
            color: MUTED,
            stack: [
              rule(509, 0.55, [0, 0, 0, 5], BORDER),
              {
                columns: [
                  {
                    text:
                      String(n - 1).padStart(2, "0") +
                      "  /  " +
                      String(total - 1).padStart(2, "0"),
                    color: MUTED,
                    fontSize: 8,
                  },
                  {
                    text: "STARTFIT",
                    alignment: "right",
                    bold: true,
                    color: INK,
                    characterSpacing: 1.0,
                    fontSize: 8,
                  },
                ],
              },
            ],
          },
    defaultStyle: {
      font: "Nanum",
      wordBreak: "normal",
      fontSize: 9.6,
      lineHeight: 1.28,
      color: INK,
    },
    content: [
      ...cover(r, m, logo),
      ...overview(r, m),
      ...market(r, m),
      ...landscape(r, m),
      ...actions(r, m),
      ...resources(r, m),
      ...(m.versionReview ? versionReviewSection(r, m) : []),
      ...method(r, m),
    ],
  };
}
