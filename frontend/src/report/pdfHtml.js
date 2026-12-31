import { scoring } from "./model.js";
import { sourceUrl } from "../data/report.js";
import { similarity } from "../data/companies.js";
import { excerpt, programCopy } from "./reading.js";
import { BENCHMARK_POINTS, BENCHMARK_STATS } from "./startupBenchmark.js";
import { renderHighlightedHtml } from "./highlight.js";
import { scoreHeadline, radarGeometry, chartLabel } from "./scoreVisual.js";
import { buildCoverLeafArtSvg } from "./coverArt.js";
import {
  buildDumbbellSvg,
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

const esc = (v) =>
  String(v ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#39;");

// Two-tier truncation policy:
// - Never truncate (render in full): score diagnosis, focus task title, patent match reason,
//   risk caution (`주의`), risk action tip (`실행 팁`), roadmap task titles & tips (`실행 팁`/`확인 포인트`),
//   program recommendation reason (`추천 이유`).
// - Allowed to excerpt: cover/overview preview title & lead, `core_technology` tag, raw user inputs
//   in chapter 02 (full text on web), external news titles, external company comparison notes,
//   external patent titles, and external K-Startup notice title/raw summary/target (linked to source).
export const PDF_W = 794;
export const PDF_H = 1123;

export const PDF_STYLES = `
  * { box-sizing: border-box; margin: 0; padding: 0; }
  .a4-sheet {
    position: relative;
    width: ${PDF_W}px;
    min-height: ${PDF_H}px;
    height: ${PDF_H}px;
    background-color: #FCFDFC;
    background-image: linear-gradient(to bottom, #EBF1FC 0%, #EBF1FC 30%, #FCFDFC 30%, #FCFDFC 100%);
    color: #22252A;
    font-family: "NanumPdf", "NanumGothic", "Malgun Gothic", sans-serif;
    font-size: 14px;
    line-height: 1.4;
    overflow: hidden;
    display: flex;
    flex-direction: column;
    justify-content: space-between;
    word-break: keep-all;
    overflow-wrap: anywhere;
  }
  .a4-sheet.cover-sheet {
    background-color: #FCFDFC;
    background-image:
      repeating-linear-gradient(to right, rgba(130,142,162,0.16) 0px, rgba(130,142,162,0.16) 1px, transparent 1px, transparent 72px),
      repeating-linear-gradient(to right, rgba(130,142,162,0.06) 0px, rgba(130,142,162,0.06) 1px, transparent 1px, transparent 12px),
      linear-gradient(to bottom, #EBF1FC 0%, #EBF1FC 30%, #FCFDFC 30%, #FCFDFC 100%);
  }
  .sheet-body {
    position: relative;
    z-index: 2;
    padding: 34px 44px 10px;
    flex: 1;
    display: flex;
    flex-direction: column;
    gap: 14px;
  }
  .sheet-body.tight {
    padding: 28px 44px 8px;
    gap: 11px;
  }
  .ch-bar {
    display: flex;
    align-items: center;
    justify-content: space-between;
    font-size: 12px;
    color: #3D6CB9;
    letter-spacing: 0.02em;
  }
  .ch-bar.coral { color: #C94D2C; }
  .ch-bar.green { color: #2F7D3E; }
  .ch-meta { color: #6E7582; font-size: 11.5px; position: relative; top: 10px; }
  .ch-title {
    font-size: 28px;
    font-weight: 700;
    color: #22252A;
    line-height: 1.25;
    letter-spacing: -0.02em;
    margin-top: 2px;
  }
  .ch-sub {
    font-size: 12.5px;
    color: #3A3F47;
    line-height: 1.5;
  }
  .wm-card {
    background-color: #FFFFFF;
    border: 1px solid #E4E9F2;
    border-radius: 18px;
    padding: 18px 22px;
  }
  .wm-card.flush {
    padding: 0;
    overflow: hidden;
  }
  .wm-card.compact {
    padding: 14px 18px;
    border-radius: 16px;
  }
  .wm-card-soft {
    background-color: #F4F7FC;
    border: 1px solid #E4E9F2;
    border-radius: 14px;
    padding: 12px 16px;
  }
  .wm-card-dark {
    background-color: #3E4249;
    color: #FFFFFF;
    border-radius: 18px;
    padding: 20px 24px;
  }
  .wm-summary {
    position: relative;
    margin-top: auto;
    margin-bottom: 22px;
    background: transparent;
    border: none;
    border-top: 1.5px solid #DCE4F0;
    border-radius: 0;
    padding: 15px 4px 2px;
  }
  .wm-summary::before {
    content: "";
    position: absolute;
    top: -2px;
    left: 0;
    width: 48px;
    height: 3px;
    border-radius: 999px;
  }
  .wm-summary.green::before { background-color: #62C370; }
  .wm-summary.blue::before { background-color: #5E92E0; }
  .wm-summary.coral::before { background-color: #FF9270; }
  .wm-summary-title {
    font-size: 16.5px;
    font-weight: 700;
    letter-spacing: -0.02em;
    margin-bottom: 6px;
  }
  .wm-summary.green .wm-summary-title { color: #2F7D3E; }
  .wm-summary.blue .wm-summary-title { color: #3D6CB9; }
  .wm-summary.coral .wm-summary-title { color: #C94D2C; }
  .wm-summary-text {
    font-size: 13.8px;
    font-weight: 400;
    color: #22252A;
    line-height: 1.66;
  }
  .wm-summary .hl-green,
  .wm-summary .hl-blue,
  .wm-summary .hl-coral,
  .summary-exec .hl-blue {
    font-weight: 700;
  }
  .wm-footer {
    position: relative;
    z-index: 2;
    display: flex;
    align-items: center;
    justify-content: space-between;
    padding: 10px 44px 22px;
    font-size: 11px;
    color: #6E7582;
    letter-spacing: 0.05em;
  }
  .wm-footer strong {
    color: #22252A;
    font-weight: 700;
    letter-spacing: 0.12em;
  }
  .hl-green {
    background: linear-gradient(transparent 36%, #C8F6B8 36%, #C8F6B8 94%, transparent 94%);
    padding: 0 2px;
  }
  .hl-blue {
    background: linear-gradient(transparent 38%, #BCD3F7 38%, #BCD3F7 94%, transparent 94%);
    padding: 0 2px;
  }
  .hl-coral {
    background: linear-gradient(transparent 40%, rgba(255, 146, 112, 0.42) 40%, rgba(255, 146, 112, 0.42) 94%, transparent 94%);
    padding: 0 2px;
  }
  .pill-outline {
    display: inline-block;
    border-radius: 999px;
    padding: 2px 10px;
    font-size: 10.5px;
    font-weight: 700;
    line-height: 1.35;
    white-space: nowrap;
    background-color: #FFFFFF;
  }
  .pill-summary {
    display: inline-block;
    border-radius: 999px;
    padding: 5px 15px;
    font-size: 13px;
    font-weight: 700;
    line-height: 1.3;
    background-color: #FFFFFF;
    border: 1.8px solid #BCD3F7;
    color: #2F5EA8;
    white-space: nowrap;
  }
  .pill-coral { border: 1.5px solid #FF9270; color: #C94D2C; }
  .pill-blue { border: 1.5px solid #BCD3F7; color: #2F5EA8; }
  .pill-green { border: 1.5px solid #8AD974; color: #286B35; }
  .chip {
    display: inline-block;
    border-radius: 999px;
    padding: 3px 10px;
    font-size: 10.5px;
    font-weight: 700;
    line-height: 1.3;
    white-space: nowrap;
  }
  .chip-dark { background-color: #2C3037; color: #FFFFFF; }
  .chip-coral { background-color: #FF9270; color: #22252A; }
  .chip-coral-soft { background-color: #FFE6DD; color: #A83A1C; }
  .chip-blue { background-color: #BCD3F7; color: #1F3A66; }
  .chip-green { background-color: #C8F6B8; color: #1E5429; }
  .chip-soft { background-color: #F4F7FC; color: #3A3F47; border: 1px solid #E4E9F2; }
  .sec-head {
    font-size: 14px;
    font-weight: 700;
    color: #22252A;
    margin-bottom: 10px;
    display: flex;
    align-items: center;
    justify-content: space-between;
  }
  .sec-note {
    font-size: 10.5px;
    color: #6E7582;
    line-height: 1.45;
  }
  .wm-table {
    width: 100%;
    border-collapse: collapse;
    background-color: #FFFFFF;
    font-size: 11.4px;
    line-height: 1.45;
  }
  .wm-table th {
    background-color: #F4F7FC;
    color: #6E7582;
    font-size: 10.6px;
    font-weight: 700;
    text-align: left;
    padding: 9px 14px;
    border-bottom: 1px solid #E4E9F2;
  }
  .wm-table td {
    background-color: #FFFFFF;
    color: #3A3F47;
    padding: 10px 14px;
    border-bottom: 1px solid #EEF2F7;
    vertical-align: top;
  }
  .wm-table tr:last-child td { border-bottom: none; }
  .pill-row {
    display: flex;
    align-items: flex-start;
    gap: 8px;
    margin-top: 5px;
    font-size: 11px;
    line-height: 1.45;
    color: #22252A;
  }
  .link-text {
    color: #2F5EA8;
    text-decoration: underline;
    text-underline-offset: 3px;
  }
  .news-btn {
    display: inline-block;
    border-radius: 999px;
    padding: 4px 11px;
    font-size: 10.5px;
    font-weight: 700;
    background-color: #FFFFFF;
    border: 1.3px solid #BCD3F7;
    color: #2F5EA8;
    text-decoration: none;
    white-space: nowrap;
    flex: none;
  }
  .mono {
    font-family: "Consolas", "Courier New", monospace;
    font-size: 10.6px;
    color: #3A3F47;
  }
  /* Cover specifics */
  .cover-top {
    padding: 46px 48px 0;
  }
  .cover-head-row {
    display: flex;
    align-items: center;
    justify-content: space-between;
  }
  .cover-logo svg { width: 116px; height: auto; display: block; }
  .cover-kicker {
    font-size: 12px;
    color: #6E7582;
    letter-spacing: 0.1em;
    text-transform: uppercase;
  }
  .cover-title-block { margin-top: 62px; }
  .cover-eyebrow { font-size: 14px; font-weight: 700; color: #3D6CB9; margin-bottom: 12px; }
  .cover-h1 { font-size: 56px; font-weight: 700; color: #22252A; line-height: 1.12; letter-spacing: -0.025em; }
  .cover-report { font-size: 46px; font-weight: 400; color: #3A3F47; letter-spacing: 0.06em; margin-top: 4px; }
  .cover-art { width: 100%; display: block; margin-top: -12px; }
  .cover-bottom {
    border-top: 1px solid #9AA2AE;
    margin: 0 48px;
    padding: 28px 0 36px;
    display: flex;
    align-items: flex-end;
    justify-content: space-between;
    gap: 20px;
  }
  .cover-author { font-size: 30px; font-weight: 700; color: #22252A; line-height: 1.15; }
  .cover-idea { font-size: 16px; font-weight: 700; color: #22252A; text-align: right; }
  .cover-meta { font-size: 11.5px; color: #6E7582; margin-top: 5px; text-align: right; }
`;

function statusBadgeHtml(risk) {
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
  if (bucket === "HIGH") return `<span class="chip chip-coral">▲ ${esc(risk.label)}</span>`;
  if (bucket === "MED") return `<span class="chip chip-coral-soft">■ ${esc(risk.label)}</span>`;
  if (bucket === "OK") return `<span class="chip chip-green">✓ ${esc(risk.label)}</span>`;
  return `<span class="chip chip-blue">● ${esc(risk.label)}</span>`;
}

function linkHtml(label, url, extraClass = "") {
  const safe = sourceUrl(url);
  if (!safe) return `<span class="${extraClass}">${esc(label)}</span>`;
  return `<a class="link-text ${extraClass}" href="${esc(safe)}">${esc(label)}</a>`;
}

function footerHtml(pageNo, totalPages = 6) {
  return `
    <div class="wm-footer">
      <span>${String(pageNo).padStart(2, "0")} / ${String(totalPages).padStart(2, "0")}</span>
      <strong>STARTFIT</strong>
    </div>
  `;
}

function titleLinesHtml(text) {
  return splitHeadlineTwoLines(text).map(esc).join("<br/>");
}

function scatterWideSvg(pos) {
  const W = 470, H = 180, pL = 32, pR = 14, pT = 10, pB = 12;
  const pw = W - pL - pR, ph = H - pT - pB;
  const sx = (v) => pL + (Math.max(0, Math.min(5, v)) / 5) * pw;
  const sy = (v) => pT + ph - (Math.max(0, Math.min(5, v)) / 5) * ph;
  const mx = sx(pos.mean_x ?? 2.5);
  const my = sy(pos.mean_y ?? 2.5);
  const ux = sx(pos.x ?? 2.5);
  const uy = sy(pos.y ?? 2.5);

  const grid = [1, 2, 3, 4]
    .map(
      (t) =>
        `<line x1="${sx(t).toFixed(1)}" y1="${pT}" x2="${sx(t).toFixed(1)}" y2="${pT + ph}" stroke="#E6ECF5" stroke-dasharray="3 4"/>` +
        `<line x1="${pL}" y1="${sy(t).toFixed(1)}" x2="${pL + pw}" y2="${sy(t).toFixed(1)}" stroke="#E6ECF5" stroke-dasharray="3 4"/>`,
    )
    .join("");

  const dots = BENCHMARK_POINTS.map(
    ([x, y]) =>
      `<circle cx="${sx(x).toFixed(1)}" cy="${sy(y).toFixed(1)}" r="2.9" fill="#BCD3F7" fill-opacity="0.82"/>`,
  ).join("");

  const star = [];
  for (let i = 0; i < 10; i++) {
    const rad = i % 2 === 0 ? 10 : 4.4;
    const ang = (Math.PI / 5) * i - Math.PI / 2;
    star.push(`${(ux + Math.cos(ang) * rad).toFixed(1)},${(uy + Math.sin(ang) * rad).toFixed(1)}`);
  }

  return `
    <svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 ${W} ${H}" style="width:100%;height:auto;display:block;">
      <rect x="${pL}" y="${pT}" width="${pw}" height="${ph}" rx="8" fill="#FCFDFC" stroke="#E4E9F2"/>
      ${grid}
      <line x1="${mx.toFixed(1)}" y1="${pT}" x2="${mx.toFixed(1)}" y2="${pT + ph}" stroke="#2C3037" stroke-opacity="0.45" stroke-width="1.2" stroke-dasharray="4 4"/>
      <line x1="${pL}" y1="${my.toFixed(1)}" x2="${pL + pw}" y2="${my.toFixed(1)}" stroke="#2C3037" stroke-opacity="0.45" stroke-width="1.2" stroke-dasharray="4 4"/>
      ${dots}
      <circle cx="${ux.toFixed(1)}" cy="${uy.toFixed(1)}" r="16" fill="#FF9270" fill-opacity="0.28"/>
      <polygon points="${star.join(" ")}" fill="#FF9270" stroke="#FFFFFF" stroke-width="2"/>
      <text x="${pL - 7}" y="${pT + 8}" text-anchor="end" font-size="10.5" fill="#6E7582">5</text>
      <text x="${pL - 7}" y="${my.toFixed(1)}" dy="3" text-anchor="end" font-size="10" fill="#6E7582">평균</text>
      <text x="${pL - 7}" y="${pT + ph}" text-anchor="end" font-size="10.5" fill="#6E7582">0</text>
    </svg>
  `;
}

function buildCover(r, m, logoSvg) {
  return `
  <section class="a4-sheet cover-sheet">
    <div class="cover-top">
      <div class="cover-head-row">
        <div class="cover-logo">${logoSvg}</div>
        <span class="cover-kicker">Startup Strategy Guide</span>
      </div>
      <div class="cover-title-block">
        <div class="cover-eyebrow">AI 창업 전략 리포트</div>
        <div class="cover-h1">창업전략가이드</div>
        <div class="cover-report">REPORT</div>
      </div>
    </div>
    ${buildCoverLeafArtSvg(794, 500, "cover-art")}
    <div class="cover-bottom">
      <div>
        <div class="cover-author"><span class="hl-green">${esc(m.authorNickname || "예비창업자")}</span>님</div>
      </div>
      <div>
        <div class="cover-idea">${esc(excerpt(m.title, 34))}</div>
        <div class="cover-meta">${esc(m.date)} &#183; 아이디어 v${esc(r.version_no)} &#183; 스타트업 ${BENCHMARK_STATS.total.toLocaleString("ko-KR")}곳 기준</div>
      </div>
    </div>
  </section>`;
}

function radarSvgHtml(scores) {
  const geo = radarGeometry(scores, 112, 92, 52);
  const rings = geo.rings
    .map(
      (pts, i) =>
        `<polygon points="${pts}" fill="${i === 3 ? "#F8FAFC" : "none"}" stroke="#DCE3EE" stroke-width="1"/>`,
    )
    .join("");
  const spokes = geo.spokes
    .map(
      (l) =>
        `<line x1="${l.x1}" y1="${l.y1}" x2="${l.x2}" y2="${l.y2}" stroke="#DCE3EE" stroke-width="1"/>`,
    )
    .join("");
  const labels = geo.labels
    .map(
      (lb) =>
        `<text x="${lb.x}" y="${lb.y}" text-anchor="${lb.anchor}" font-size="10.5" font-weight="700" fill="#22252A">${esc(lb.text)}</text>`,
    )
    .join("");
  const dataLayer = geo.hasAny
    ? `<polygon points="${geo.polygon}" fill="#BCD3F7" fill-opacity="0.5" stroke="#3D6CB9" stroke-width="2" stroke-linejoin="round"/>` +
      geo.dataPts
        .filter((p) => p.scored)
        .map(
          (p) =>
            `<circle cx="${p.x}" cy="${p.y}" r="3.4" fill="#2C3037" stroke="#FFFFFF" stroke-width="1.2"/>`,
        )
        .join("")
    : `<rect x="64" y="80" width="96" height="24" rx="12" fill="#FFFFFF" stroke="#DCE3EE"/>` +
      `<text x="112" y="96" text-anchor="middle" font-size="9.5" font-weight="700" fill="#6E7582">근거 보완 후 표시</text>`;

  return `<svg xmlns="http://www.w3.org/2000/svg" viewBox="-16 0 256 176" style="width:100%;max-width:220px;height:auto;display:block;margin:0 auto;">
    ${rings}${spokes}${dataLayer}${labels}
  </svg>`;
}

function buildOverview(r, m, totalPages = 6) {
  const pos = m.positioning;
  const fid = m.fidelity;
  const fidScore = Math.max(0, Math.min(100, fid.score || 0));
  const fidC = 2 * Math.PI * 38;
  const fidDash = ((fidScore / 100) * fidC).toFixed(2);
  const fidColor = fid.low_confidence ? "#FF9270" : "#C8F6B8";

  const hasOverall = Number.isFinite(r.overall_score);
  const ovScore = hasOverall ? Math.max(0, Math.min(100, r.overall_score)) : 0;
  const ovC = 2 * Math.PI * 34;
  const ovDash = ((ovScore / 100) * ovC).toFixed(2);
  const ovColor = !hasOverall
    ? "#6E7582"
    : ovScore >= 80
      ? "#C8F6B8"
      : ovScore >= 60
        ? "#BCD3F7"
        : "#FF9270";
  const ovInfo = scoreHeadline(r, m);

  const partsHtml = fid.parts
    .map((p) => {
      const col = p.score >= 16 ? "#2F7D3E" : p.score >= 10 ? "#3D6CB9" : "#C94D2C";
      return `<div style="display:flex;justify-content:space-between;align-items:center;padding:3px 0;border-bottom:1px solid #F1F4F9;font-size:10.5px;">
        <span style="color:#3A3F47;">${esc(p.label)}</span>
        <strong style="color:${col};">${p.score}/${p.max}</strong>
      </div>`;
    })
    .join("");

  const barsHtml = m.scores
    .map((s) => {
      const hasVal = Number.isFinite(s.value);
      const pct = hasVal ? Math.max(0, Math.min(100, s.value)) : 0;
      const barCol = !hasVal
        ? "#E2E8F0"
        : s.value >= 90
          ? "#2C3037"
          : s.value >= 70
            ? "#3D6CB9"
            : "#FF9270";
      const valCol = !hasVal ? "#6E7582" : s.value < 70 ? "#C94D2C" : "#22252A";
      return `<div style="display:grid;grid-template-columns:84px 1fr 30px;align-items:center;gap:8px;font-size:10.8px;">
        <span style="color:#3A3F47;font-weight:600;white-space:nowrap;">${esc(chartLabel(s.label))}</span>
        <div style="height:8px;border-radius:999px;background:#EBF1FC;overflow:hidden;">
          <div style="width:${pct}%;height:100%;border-radius:999px;background:${barCol};"></div>
        </div>
        <strong style="text-align:right;color:${valCol};font-size:11px;">${hasVal ? esc(s.value) : "보류"}</strong>
      </div>`;
    })
    .join("");

  const summaryBlock = r.executive_summary
    ? `<div class="wm-card summary-exec" style="padding:15px 20px;">
        <div style="display:flex;align-items:center;gap:8px;margin-bottom:9px;">
          <span class="pill-summary">${esc(m.summaryLabel)}</span>
        </div>
        <div style="font-size:14px;line-height:1.64;color:#22252A;">${renderHighlightedHtml(r.executive_summary, "blue", esc, r.market_tech_analysis?.highlights?.executive_summary)}</div>
      </div>`
    : "";

  return `
  <section class="a4-sheet">
    <div class="sheet-body tight" style="gap:9px;">
      <div>
        <div class="ch-bar">
          <span><strong>01</strong> &nbsp;/&nbsp; 종합 요약</span>
          <span class="ch-meta">${esc(m.date)} &#183; 평가 보고서 v${esc(r.version_no)}</span>
        </div>
        <div class="ch-title" style="font-size:22px;line-height:1.26;margin-top:4px;">${titleLinesHtml(m.pageHeadlines.overview)}</div>
        <div class="ch-sub" style="margin-top:3px;font-size:11.6px;"><span class="hl-green">${esc(m.authorNickname || "예비창업자")}</span>님의 &lsquo;${esc(excerpt(m.title, 28))}&rsquo; &#183; ${esc(excerpt(m.lead, 74))}</div>
      </div>

      <!-- Top Row 7:3 — Left: Overall Score Banner + Pentagon Radar & Bars | Right: Compact Answer Fidelity -->
      <div style="display:grid;grid-template-columns:7fr 3fr;gap:12px;align-items:stretch;">
        <!-- Left 7fr: Dark Score Hero + White Radar & Horizontal Bars -->
        <div class="wm-card flush" style="display:flex;flex-direction:column;">
          <div style="background:#2C3037;color:#FFFFFF;padding:13px 16px;display:flex;align-items:center;gap:14px;">
            <div style="position:relative;width:76px;height:76px;flex:none;">
              <svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 84 84" style="width:76px;height:76px;display:block;">
                <circle cx="42" cy="42" r="34" fill="none" stroke="rgba(255,255,255,0.16)" stroke-width="8"/>
                ${hasOverall
                  ? `<circle cx="42" cy="42" r="34" fill="none" stroke="${ovColor}" stroke-width="8" stroke-dasharray="${ovDash} ${ovC.toFixed(2)}" stroke-linecap="round" transform="rotate(-90 42 42)"/>`
                  : `<circle cx="42" cy="42" r="34" fill="none" stroke="#9CA3AF" stroke-width="6" stroke-dasharray="6 5"/>`}
              </svg>
              <div style="position:absolute;inset:0;display:flex;flex-direction:column;align-items:center;justify-content:center;">
                <span style="font-size:${hasOverall ? "24px" : "15px"};font-weight:700;line-height:1;color:#FFFFFF;">${hasOverall ? esc(r.overall_score) : "보류"}</span>
                ${hasOverall ? `<span style="font-size:9px;color:#CBD5E1;margin-top:2px;">/ 100</span>` : ""}
              </div>
            </div>
            <div style="flex:none;">
              <div style="font-size:9.5px;color:#CBD5E1;">가중 합계</div>
              <div style="font-size:15px;font-weight:700;color:#FFFFFF;margin-top:1px;">종합점수</div>
              <div style="font-size:9px;color:#9CA3AF;line-height:1.3;margin-top:3px;">성공 확률과는<br/>다른 지표입니다.</div>
            </div>
            <div style="flex:1;min-width:0;border-left:1px solid rgba(255,255,255,0.16);padding-left:14px;">
              <div style="font-size:12.5px;font-weight:700;color:${hasOverall ? "#C8F6B8" : "#FF9270"};line-height:1.3;">${esc(ovInfo.title)}</div>
              <div style="font-size:10.3px;color:#E5E7EB;line-height:1.45;margin-top:4px;">${esc(ovInfo.detail)}</div>
            </div>
          </div>

          <div style="background:#FFFFFF;padding:11px 16px 12px;flex:1;display:flex;flex-direction:column;justify-content:space-between;">
            <div style="display:flex;align-items:center;justify-content:space-between;font-size:10px;color:#6E7582;margin-bottom:4px;">
              <strong style="color:#22252A;font-size:11px;">01 영역별 준비 수준</strong>
              <span>단위 점 / 100</span>
            </div>
            <div style="display:grid;grid-template-columns:1.02fr 1fr;gap:10px;align-items:center;">
              <div>${radarSvgHtml(m.scores)}</div>
              <div style="display:flex;flex-direction:column;gap:10px;padding-right:4px;">
                ${barsHtml}
              </div>
            </div>
          </div>
        </div>

        <!-- Right 3fr: Compact Answer Fidelity Card -->
        <div class="wm-card" style="padding:13px 14px;display:flex;flex-direction:column;justify-content:space-between;">
          <div>
            <div style="font-size:11px;font-weight:700;color:${fid.low_confidence ? "#C94D2C" : "#2F7D3E"};text-align:center;">사용자 답변 성실도</div>
            <div style="position:relative;width:82px;height:82px;margin:9px auto 10px;">
              <svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 96 96" style="width:82px;height:82px;display:block;">
                <circle cx="48" cy="48" r="38" fill="none" stroke="#EBF1FC" stroke-width="10"/>
                <circle cx="48" cy="48" r="38" fill="none" stroke="${fidColor}" stroke-width="10"
                  stroke-dasharray="${fidDash} ${fidC.toFixed(2)}" stroke-linecap="round" transform="rotate(-90 48 48)"/>
              </svg>
              <div style="position:absolute;inset:0;display:flex;flex-direction:column;align-items:center;justify-content:center;">
                <span style="font-size:23px;font-weight:700;line-height:1;color:#22252A;">${fidScore}</span>
                <span style="font-size:8.8px;color:#6E7582;margin-top:1px;">/ 100점</span>
              </div>
            </div>
            <div>${partsHtml}</div>
          </div>
          <div style="font-size:9px;color:${fid.low_confidence ? "#C94D2C" : "#6E7582"};font-weight:${fid.low_confidence ? "700" : "400"};line-height:1.35;margin-top:8px;">
            • 기준 점수(${fid.threshold}점) 이하이면 분석 정확도가 낮아질 수 있어요.
          </div>
        </div>
      </div>

      <!-- Positioning 7:3 Card -->
      <div class="wm-card flush">
        <div style="padding:12px 18px;display:flex;align-items:center;justify-content:space-between;gap:12px;background:#FFFFFF;">
          <div>
            <div style="font-size:11px;font-weight:700;color:#3D6CB9;">나의 창업준비 유형</div>
            <div style="display:flex;align-items:center;gap:10px;margin-top:1px;">
              <span style="font-size:20px;font-weight:700;color:#22252A;">${esc(pos.archetype)}</span>
              <span style="font-size:11px;color:#6E7582;">${esc(pos.archetype_desc)}</span>
            </div>
          </div>
          <span class="chip chip-blue" style="background:#EBF1FC;color:#3D6CB9;">${BENCHMARK_STATS.total.toLocaleString("ko-KR")} 기업</span>
        </div>
        <div style="background:#EBF1FC;padding:11px 16px 12px;display:grid;grid-template-columns:7fr 3fr;gap:12px;align-items:stretch;">
          <div style="background:#FFFFFF;border:1px solid #D8E5F8;border-radius:12px;padding:7px 10px 6px;display:flex;flex-direction:column;justify-content:space-between;">
            ${scatterWideSvg(pos)}
            <div style="display:flex;justify-content:space-between;font-size:10px;color:#6E7582;padding:2px 6px 0;">
              <span>← 경쟁 밀집</span>
              <strong style="color:#22252A;">★ 나의 위치 (${pos.x.toFixed(1)}, ${pos.y.toFixed(1)})</strong>
              <strong style="color:#3D6CB9;">차별화 여지 →</strong>
            </div>
          </div>
          <div style="display:flex;flex-direction:column;gap:9px;">
            <div style="flex:1;background:#FFFFFF;border:1px solid #D8E5F8;border-radius:12px;padding:10px 14px;display:flex;flex-direction:column;justify-content:center;">
              <div style="font-size:11.2px;font-weight:700;color:#22252A;">시장 차별화 지수</div>
              <div style="font-size:9.8px;color:#6E7582;margin-top:2px;">스타트업 평균 대비</div>
              <div style="font-size:24px;font-weight:700;color:${pos.delta_x >= 0 ? "#3D6CB9" : "#C94D2C"};margin-top:4px;">${pos.delta_x >= 0 ? "▲" : "▼"} ${Math.abs(pos.delta_x).toFixed(1)}</div>
            </div>
            <div style="flex:1;background:#FFFFFF;border:1px solid #D8E5F8;border-radius:12px;padding:10px 14px;display:flex;flex-direction:column;justify-content:center;">
              <div style="font-size:11.2px;font-weight:700;color:#22252A;">사업화 준비도</div>
              <div style="font-size:9.8px;color:#6E7582;margin-top:2px;">스타트업 평균 대비</div>
              <div style="font-size:24px;font-weight:700;color:${pos.delta_y >= 0 ? "#2F7D3E" : "#C94D2C"};margin-top:4px;">${pos.delta_y >= 0 ? "▲" : "▼"} ${Math.abs(pos.delta_y).toFixed(1)}</div>
            </div>
          </div>
        </div>
      </div>

      <!-- Analysis Summary -->
      ${summaryBlock}

      <!-- Dark Charcoal Action Card -->
      <div class="wm-card-dark" style="padding:16px 22px;margin-top:auto;">
        <div style="font-size:11.5px;font-weight:700;color:#FF9270;margin-bottom:4px;">지금 바로 해볼 일</div>
        <div style="font-size:16px;font-weight:700;color:#FFFFFF;line-height:1.35;">${esc(m.focusTitle)}</div>
        <div style="font-size:12.4px;color:#E5E7EB;line-height:1.55;margin-top:4px;">${esc(m.focusNext)}</div>
      </div>
    </div>
    ${footerHtml(1, totalPages)}
  </section>`;
}

function buildMarket(r, m, totalPages = 6) {
  const a = r.track_a_handoff || {};
  const series = (m.series || []).slice(0, 6);
  const maxVal = Math.max(...series.map((v) => v.ratio || 0), 1);

  const chartHtml = series.length
    ? `<div style="display:flex;align-items:flex-end;gap:14px;height:90px;padding:10px 20px 0;border-bottom:1.5px solid #22252A;background-image:repeating-linear-gradient(to bottom,#E6ECF5 0px,#E6ECF5 1px,transparent 1px,transparent 25%);">
        ${series
          .map((v) => {
            const pct = Math.max(2, Math.min(100, Number(v.ratio) || 0));
            const isPeak = v.ratio === maxVal && v.ratio > 0;
            return `<div style="flex:1;height:100%;display:flex;flex-direction:column;align-items:center;justify-content:flex-end;">
              <span style="font-size:11px;font-weight:${isPeak ? "700" : "600"};color:${isPeak ? "#22252A" : "#6E7582"};margin-bottom:3px;">${esc(v.ratio)}</span>
              <div style="width:100%;max-width:56px;height:${pct}%;background:${isPeak ? "#2C3037" : "#BCD3F7"};border-radius:7px 7px 0 0;"></div>
            </div>`;
          })
          .join("")}
      </div>
      <div style="display:flex;gap:14px;padding:5px 20px 0;">
        ${series
          .map((v) => {
            const isPeak = v.ratio === maxVal && v.ratio > 0;
            return `<div style="flex:1;text-align:center;font-size:10.5px;color:${isPeak ? "#22252A" : "#6E7582"};font-weight:${isPeak ? "700" : "400"};">${esc(v.period || "미확인")}</div>`;
          })
          .join("")}
      </div>`
    : `<div class="wm-card-soft" style="font-size:12px;color:#6E7582;">조회된 검색 추이 자료가 없습니다.</div>`;

  const bmRows = [
    { dot: "#BCD3F7", pill: "pill-blue", label: "아이디어", input: m.displayIdea.solution_summary || "미확인", metric: m.bmMetrics.solution },
    { dot: "#C8F6B8", pill: "pill-green", label: "목표 고객", input: excerpt(m.displayIdea.target_customer, 120) || "미확인", metric: m.bmMetrics.target_customer },
    { dot: "#FF9270", pill: "pill-coral", label: "고객 문제", input: excerpt(m.displayIdea.problem_statement, 180) || "미확인", metric: m.bmMetrics.problem },
    { dot: "#BCD3F7", pill: "pill-blue", label: "수익모델", input: excerpt(m.displayIdea.revenue_model, 120) || "미확인", metric: m.bmMetrics.revenue_model },
  ]
    .map(
      (row, idx) => `
      <div style="padding:5.5px 0;${idx > 0 ? "border-top:1px solid #EEF2F7;" : ""}">
        <div style="display:flex;align-items:baseline;gap:9px;">
          <span style="display:inline-block;width:9px;height:9px;border-radius:999px;background:${row.dot};flex:none;"></span>
          <strong style="font-size:12.6px;color:#22252A;width:68px;flex:none;">${esc(row.label)}</strong>
          <span style="font-size:11.8px;color:#3A3F47;line-height:1.42;flex:1;">${esc(row.input)}</span>
        </div>
        <div class="pill-row" style="margin-left:86px;margin-top:4px;">
          <span class="pill-outline ${row.pill}">확인</span>
          <span style="font-size:11.3px;color:#22252A;line-height:1.42;">${esc(row.metric)}</span>
        </div>
      </div>`,
    )
    .join("");

  const allNews = a.market_news || [];
  const newsItems = allNews.slice(0, 3);
  const hiddenNews = allNews.length - newsItems.length;
  const newsBlock = newsItems.length
    ? `<div class="wm-card compact" style="padding:12px 18px;">
        <div class="sec-head" style="margin-bottom:7px;font-size:13px;"><span>관련 기사</span></div>
        <div style="display:flex;flex-direction:column;gap:6px;">
          ${newsItems
            .map((n) => {
              const safe = sourceUrl(a.sources?.[n.source_ref]?.source_url);
              return `<div style="display:flex;align-items:center;justify-content:space-between;gap:12px;padding:7px 12px;background:#F4F7FC;border:1px solid #E4E9F2;border-radius:11px;">
                <span style="font-size:12.4px;font-weight:600;color:#22252A;line-height:1.36;flex:1;min-width:0;">${esc(excerpt(n.title || "기사 제목 미확인", 62))}</span>
                ${safe ? `<a class="news-btn" href="${esc(safe)}">기사 보기 ↗</a>` : ""}
              </div>`;
            })
            .join("")}
        </div>
        ${hiddenNews > 0 ? `<div class="sec-note" style="margin-top:6px;">외 ${hiddenNews}건은 웹 보고서에서 확인할 수 있습니다.</div>` : ""}
      </div>`
    : "";

  const metaLine = [
    m.trend?.keywords?.join(" · "),
    [m.trend?.start_date, m.trend?.end_date].filter(Boolean).join(" ~ "),
  ]
    .filter(Boolean)
    .join("  |  ");

  return `
  <section class="a4-sheet">
    <div class="sheet-body tight" style="gap:10px;">
      <div>
        <div class="ch-bar">
          <span><strong>02</strong> &nbsp;/&nbsp; 시장과 고객</span>
          <span class="ch-meta">수요 추이 &#38; 사업모델 검증</span>
        </div>
        <div class="ch-title" style="font-size:23px;line-height:1.26;margin-top:4px;">${titleLinesHtml(m.pageHeadlines.market)}</div>
      </div>

      <!-- Stacked Card 1: Search Trend + Demand Diagnosis -->
      <div class="wm-card compact">
        <div class="sec-head" style="margin-bottom:6px;">
          <span>검색 관심도 추이</span>
          <span class="sec-note">최고 시점=100 기준 상대값 (마지막 기간은 집계 일수가 짧을 수 있음)</span>
        </div>
        ${chartHtml}
        ${metaLine ? `<div class="sec-note" style="margin-top:6px;">${esc(metaLine)}</div>` : ""}
        <div style="border-top:1px solid #EEF2F7;margin-top:10px;padding-top:9px;">
          <span class="pill-outline pill-blue">사업모델·수요 진단</span>
          <div style="font-size:11.9px;color:#22252A;line-height:1.55;margin-top:5px;">${renderHighlightedHtml(m.bmSummary, "blue", esc, r.market_tech_analysis?.highlights?.bm_summary)}</div>
        </div>
      </div>

      <!-- Stacked Card 2: Opaque Business Model Verification Rows -->
      <div class="wm-card compact">
        <div class="sec-head" style="margin-bottom:2px;"><span>사업모델 검증 항목</span></div>
        ${bmRows}
        ${m.hasExtract ? `<div class="sec-note" style="margin-top:4px;">한영 혼합 입력은 한국어 문장을 발췌했습니다. 전체 원문은 웹 보고서에서 볼 수 있습니다.</div>` : ""}
      </div>

      ${newsBlock}

      <div class="wm-summary green">
        <div class="wm-summary-title">시장과 고객 분석 요약</div>
        <div class="wm-summary-text">${renderHighlightedHtml(m.pageSummaries.market, "green", esc, r.market_tech_analysis?.highlights?.market)}</div>
      </div>
    </div>
    ${footerHtml(2, totalPages)}
  </section>`;
}

function buildLandscape(r, m, totalPages = 6) {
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
  const items = allItems.slice(0, 5);
  const hiddenPatents = allItems.length - items.length;
  const checks = (r.market_tech_analysis?.analytical_hypotheses || []).slice(0, 3);

  const companyBlock = m.companies.length
    ? `<table class="wm-table">
        <thead><tr><th style="width:24%;">기업명</th><th style="width:14%;text-align:center;">유사도</th><th style="width:62%;">추천 이유</th></tr></thead>
        <tbody>
          ${m.companies
            .slice(0, 5)
            .map(
              (c) => `<tr>
                <td><strong style="color:#22252A;">${esc(c.name)}</strong></td>
                <td style="text-align:center;"><span class="chip chip-dark">${esc(similarity(c.similarity_score))}</span></td>
                <td>${esc(excerpt(c.recommendation_reason || "근거 미확인", 120))}</td>
              </tr>`,
            )
            .join("")}
        </tbody>
      </table>`
    : `<div class="wm-card-soft" style="font-size:12.4px;color:#3A3F47;line-height:1.55;">${esc(m.caveat || "비교 가능한 기업 자료를 확인하지 못했습니다.")}</div>`;

  const exampleBlock = m.examples.length
    ? `<div style="margin-top:12px;padding-top:12px;border-top:1px solid #EEF2F7;">
        <div style="display:flex;align-items:center;gap:8px;margin-bottom:8px;">
          <span class="pill-outline pill-green">참고할 만한 사례</span>
          <span class="sec-note">경쟁 중복 평가와 차별성 점수에서 제외했습니다.</span>
        </div>
        <table class="wm-table">
          <thead><tr><th style="width:26%;">기업명</th><th style="width:74%;">비교할 점</th></tr></thead>
          <tbody>
            ${m.examples
              .slice(0, 4)
              .map(
                (ex) => `<tr>
                  <td><strong>${linkHtml(ex.name, ex.source_url)}</strong></td>
                  <td>${esc(excerpt(ex.reason, 110))}</td>
                </tr>`,
              )
              .join("")}
          </tbody>
        </table>
      </div>`
    : "";

  const patentRows = items.length
    ? `<div style="border:1px solid #E4E9F2;border-radius:14px;overflow:hidden;background:#FFFFFF;margin-top:10px;">
        <table class="wm-table">
          <thead><tr><th style="width:21%;">출원번호</th><th style="width:37%;">발명의 명칭</th><th style="width:42%;">검토 결과</th></tr></thead>
          <tbody>
            ${items
              .map(([appNo, title, result]) => {
                const badge =
                  result === "핵심 기능 비관련"
                    ? `<span class="chip chip-green">${esc(result)}</span>`
                    : result === "검토 대기"
                      ? `<span class="chip chip-blue">${esc(result)}</span>`
                      : `<span style="font-size:11px;color:#3A3F47;line-height:1.45;">${esc(result)}</span>`;
                return `<tr>
                  <td class="mono">${esc(appNo)}</td>
                  <td style="color:#22252A;font-weight:700;">${esc(excerpt(title, 56))}</td>
                  <td>${badge}</td>
                </tr>`;
              })
              .join("")}
          </tbody>
        </table>
      </div>`
    : `<div class="wm-card-soft" style="margin-top:10px;font-size:12px;color:#6E7582;">표시할 특허 후보가 없습니다.</div>`;

  const checkBlock = checks.length
    ? `<div style="background:#EBF1FC;border:1px solid #D8E5F8;border-radius:16px;padding:16px 22px;">
        <div style="font-size:13.5px;font-weight:700;color:#22252A;margin-bottom:8px;">확인해보세요 <span style="font-size:11px;color:#3D6CB9;font-weight:400;margin-left:6px;">check list</span></div>
        <div style="display:flex;flex-direction:column;gap:7px;">
          ${checks
            .map(
              (h) => `<div style="display:flex;align-items:flex-start;gap:9px;font-size:12px;color:#22252A;line-height:1.5;">
                <span style="display:inline-flex;align-items:center;justify-content:center;width:18px;height:18px;border-radius:999px;background:#BCD3F7;color:#1F3A66;font-size:11px;font-weight:700;flex:none;margin-top:1px;">✓</span>
                <span>${esc(h)}</span>
              </div>`,
            )
            .join("")}
        </div>
      </div>`
    : "";

  return `
  <section class="a4-sheet">
    <svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 794 260" style="position:absolute;top:0;left:0;width:100%;height:auto;pointer-events:none;opacity:0.45;">
      <circle cx="712" cy="76" r="145" fill="none" stroke="#BCD3F7" stroke-width="1.6"/>
      <circle cx="712" cy="76" r="102" fill="none" stroke="#BCD3F7" stroke-width="1.2"/>
      <circle cx="712" cy="76" r="60" fill="#BCD3F7" fill-opacity="0.35"/>
    </svg>
    <div class="sheet-body" style="gap:12px;">
      <div>
        <div class="ch-bar">
          <span><strong>03</strong> &nbsp;/&nbsp; 경쟁 환경과 선행 특허</span>
          <span class="ch-meta">유사 기업 &#183; 참고 사례 &#183; 특허 초록</span>
        </div>
        <div class="ch-title" style="font-size:24px;line-height:1.26;margin-top:4px;">${titleLinesHtml(m.pageHeadlines.landscape)}</div>
      </div>

      <!-- Stacked Card 1: Opaque Similar Companies -->
      <div class="wm-card">
        <div class="sec-head">
          <span>유사 기업</span>
          <span class="chip chip-blue">직접 비교 ${m.companies.length}곳</span>
        </div>
        ${companyBlock}
        ${m.sampleNote ? `<div class="sec-note" style="margin-top:8px;">${esc(m.sampleNote)}</div>` : ""}
        ${exampleBlock}
      </div>

      <!-- Stacked Card 2: Opaque Patent Review -->
      <div class="wm-card">
        <div class="sec-head" style="margin-bottom:6px;">
          <span>기술 및 특허 검토</span>
          <span class="sec-note">핵심 기술: ${esc(excerpt(m.displayIdea.core_technology || "미확인", 42))}</span>
        </div>
        <div style="font-size:12px;color:#3A3F47;line-height:1.5;">${esc(m.patent)}</div>
        ${patentRows}
        ${hiddenPatents > 0 ? `<div class="sec-note" style="margin-top:8px;">검토한 ${allItems.length}건 중 대표 ${items.length}건입니다. 전체 목록은 웹 보고서에서 확인할 수 있습니다.</div>` : ""}
      </div>

      ${checkBlock}

      <div class="wm-summary blue">
        <div class="wm-summary-title">경쟁 환경과 선행 특허 분석 요약</div>
        <div class="wm-summary-text">${renderHighlightedHtml(m.pageSummaries.landscape, "blue", esc, r.market_tech_analysis?.highlights?.landscape)}</div>
      </div>
    </div>
    ${footerHtml(3, totalPages)}
  </section>`;
}

function buildActions(r, m, totalPages = 6) {
  const planTasks = m.coreTasks || m.tasks;
  const compact = planTasks.length >= 4 || m.risks.length >= 5;
  const dense = planTasks.length >= 6;
  const veryDense = planTasks.length >= 8;

  const riskRows = m.risks.length
    ? m.risks
        .map((x, idx) => {
          const tips = (r.market_tech_analysis?.risk_interpretations || [])
            .filter((h) => h.risk_type === x.risk_type)
            .slice(0, 1);
          const rowPad = veryDense ? "5px 0" : compact ? "6px 0" : "9px 0";
          return `<div style="padding:${rowPad};${idx > 0 ? "border-top:1px solid #EEF2F7;" : ""}">
            <div style="display:flex;align-items:center;justify-content:space-between;gap:10px;">
              <strong style="font-size:${compact ? "12px" : "12.4px"};color:#22252A;">${esc(x.name)}</strong>
              ${statusBadgeHtml(x)}
            </div>
            <div style="font-size:${compact ? "10.9px" : "11.3px"};color:#3A3F47;line-height:${compact ? "1.38" : "1.45"};margin-top:3px;">${esc(x.display_fact || x.evidence_fact)}</div>
            ${tips
              .map(
                (h) => `<div class="pill-row" style="margin-top:4px;font-size:${compact ? "10.6px" : "11px"};line-height:1.38;">
                  <span class="pill-outline pill-coral">주의</span>
                  <span>${esc(h.hypothesis_detail)}</span>
                </div>`,
              )
              .join("")}
            ${x.action
              ? `<div class="pill-row" style="margin-top:4px;font-size:${compact ? "10.6px" : "11px"};line-height:1.38;">
                  <span class="pill-outline pill-blue">실행 팁</span>
                  <span>${esc(x.action)}</span>
                </div>`
              : ""}
          </div>`;
        })
        .join("")
    : `<div class="sec-note">진단 결과 미확인</div>`;

  const visibleTasks = planTasks.slice(0, 9);
  const taskCards = visibleTasks.length
    ? visibleTasks
        .map((t, i) => {
          const phaseCls =
            String(t.phase).includes("1개월")
              ? "chip-coral-soft"
              : String(t.phase).includes("3개월")
                ? "chip-blue"
                : "chip-soft";
          if (!t.suggestion && dense) {
            return `<div style="display:flex;align-items:center;justify-content:space-between;gap:10px;background:#F4F7FC;border:1px solid #E4E9F2;border-radius:10px;padding:${veryDense ? "5px 11px" : "7px 11px"};">
              <div style="display:flex;align-items:center;gap:9px;min-width:0;flex:1;">
                <span class="chip chip-dark" style="font-size:9.8px;padding:2px 7px;flex:none;">${String(i + 1).padStart(2, "0")}</span>
                <span style="font-size:11px;font-weight:700;color:#22252A;line-height:1.3;">${esc(t.title)}</span>
              </div>
              <span class="chip ${phaseCls}" style="font-size:9.8px;padding:2px 8px;flex:none;">${esc(t.phase)}</span>
            </div>`;
          }
          const cardPad = dense ? "7px 11px" : compact ? "8px 12px" : "11px 14px";
          return `<div class="wm-card-soft" style="padding:${cardPad};border-radius:12px;">
            <div style="display:flex;align-items:center;justify-content:space-between;gap:8px;">
              <div style="display:flex;align-items:center;gap:9px;min-width:0;flex:1;">
                <span class="chip chip-dark" style="font-size:10px;padding:2px 8px;flex:none;">${String(i + 1).padStart(2, "0")}</span>
                <strong style="font-size:${compact ? "11.3px" : "11.8px"};color:#22252A;">${esc(t.title)}</strong>
              </div>
              <span class="chip ${phaseCls}" style="font-size:10px;padding:2px 9px;flex:none;">${esc(t.phase)}</span>
            </div>
            ${t.suggestion
              ? `<div class="pill-row" style="margin-top:4px;font-size:${compact ? "10.6px" : "11px"};line-height:1.38;">
                  <span class="pill-outline pill-blue">실행 팁</span>
                  <span>${esc(t.suggestion.method)}</span>
                </div>
                <div class="pill-row" style="margin-top:3px;font-size:${compact ? "10.6px" : "11px"};line-height:1.38;">
                  <span class="pill-outline pill-green">확인 포인트</span>
                  <span>${esc(t.suggestion.observe)}</span>
                </div>`
              : ""}
          </div>`;
        })
        .join("")
    : `<div class="sec-note">${r.result_available && r.recommendations ? "추천된 실행 과제가 없습니다." : "저장된 추천 결과를 확인할 수 없습니다."}</div>`;

  return `
  <section class="a4-sheet">
    <div class="sheet-body tight" style="gap:${compact ? "8px" : "9px"};">
      <div>
        <div class="ch-bar coral">
          <span><strong>04</strong> &nbsp;/&nbsp; 리스크와 실행 계획</span>
          <span class="ch-meta">진단 현황 &#38; 핵심 실행 과제</span>
        </div>
        <div class="ch-title" style="font-size:22px;line-height:1.25;margin-top:3px;">${titleLinesHtml(m.pageHeadlines.risks)}</div>
      </div>

      <!-- Stacked Card 1: Opaque Risk Diagnosis -->
      <div class="wm-card compact" style="padding:${compact ? "11px 16px" : "14px 18px"};">
        <div class="sec-head" style="margin-bottom:${compact ? "2px" : "4px"};"><span>리스크 진단</span></div>
        ${riskRows}
      </div>

      <!-- Stacked Card 2: Opaque Roadmap Cards -->
      <div class="wm-card compact" style="padding:${compact ? "11px 16px" : "14px 18px"};">
        <div class="sec-head" style="margin-bottom:${compact ? "6px" : "8px"};">
          <span>실행 로드맵</span>
          ${m.programTaskCount > 0 ? `<span class="sec-note">지원사업 공고 검토 ${m.programTaskCount}건은 05장에 분리했습니다.</span>` : ""}
        </div>
        <div style="display:flex;flex-direction:column;gap:${veryDense || compact ? "5px" : "7px"};">
          ${taskCards}
        </div>
      </div>

      <div class="wm-summary coral" style="margin-bottom:${compact ? "10px" : "14px"};padding-top:${compact ? "11px" : "15px"};">
        <div class="wm-summary-title">리스크와 실행 계획 분석 요약</div>
        <div class="wm-summary-text" style="font-size:${compact ? "12.8px" : "13.8px"};line-height:1.58;">${renderHighlightedHtml(m.pageSummaries.risks, "coral", esc, r.market_tech_analysis?.highlights?.risks)}</div>
      </div>
    </div>
    ${footerHtml(4, totalPages)}
  </section>`;
}

function buildResources(r, m, totalPages = 6) {
  const stripes = ["#BCD3F7", "#C8F6B8", "#FF9270"];
  const badges = ["chip-blue", "chip-green", "chip-coral-soft"];
  const fiveCards = m.programs.length >= 5;
  const cards = m.programs.length
    ? m.programs
        .slice(0, 5)
        .map((p, i) => {
          const copy = programCopy(p);
          const pad = fiveCards ? "11px 16px" : "15px 18px";
          const headMb = fiveCards ? "5px" : "8px";
          const gridGap = fiveCards ? "3px 10px" : "4px 10px";
          const fontSize = fiveCards ? "11px" : "11.5px";
          const lineH = fiveCards ? "1.38" : "1.48";
          const sumLen = fiveCards ? 96 : 118;
          const tgtLen = fiveCards ? 78 : 96;
          return `<div class="wm-card" style="padding:${pad};border-left:6px solid ${stripes[i % 3]};border-radius:16px;">
            <div style="display:flex;align-items:center;justify-content:space-between;gap:12px;margin-bottom:${headMb};">
              <div style="display:flex;align-items:center;gap:9px;min-width:0;flex:1;">
                <span class="chip ${badges[i % 3]}" style="flex:none;">${String(i + 1).padStart(2, "0")}</span>
                <strong style="font-size:${fiveCards ? "12.5px" : "13.2px"};color:#22252A;line-height:1.28;">${linkHtml(excerpt(p.title || "제목 미확인", 60), p.source_url)}</strong>
              </div>
              <span class="chip chip-dark" style="font-size:10.2px;flex:none;">마감 ${esc(p.deadline || "미확인")}</span>
            </div>
            <div style="display:grid;grid-template-columns:68px 1fr;gap:${gridGap};font-size:${fontSize};line-height:${lineH};">
              <strong style="color:#3D6CB9;">지원 내용</strong><span style="color:#3A3F47;">${esc(excerpt(copy.summary, sumLen))}</span>
              <strong style="color:#2F7D3E;">추천 이유</strong><span style="color:#22252A;font-weight:700;">${esc(copy.reason)}</span>
              <span style="color:#6E7582;">신청 대상</span><span style="color:#6E7582;">${esc(excerpt(copy.target, tgtLen))}</span>
            </div>
          </div>`;
        })
        .join("")
    : `<div class="wm-card"><div class="sec-note" style="font-size:12.5px;">${esc(m.program)}</div></div>`;

  return `
  <section class="a4-sheet">
    <div class="sheet-body" style="gap:${fiveCards ? "10px" : "12px"};padding-top:${fiveCards ? "28px" : "34px"};">
      <div>
        <div class="ch-bar green">
          <span><strong>05</strong> &nbsp;/&nbsp; 추천 지원사업</span>
          <span class="ch-meta">분석일 기준 추천 순서</span>
        </div>
        <div class="ch-title" style="font-size:${fiveCards ? "22.5px" : "24px"};line-height:1.26;margin-top:4px;">${titleLinesHtml(m.pageHeadlines.programs)}</div>
        <div class="ch-sub" style="margin-top:3px;font-size:${fiveCards ? "11.6px" : "12.5px"};">공고명을 누르면 원문이 열리며, 신청 전 업종·지역·업력 자격 요건을 공식 공고문에서 확인하세요.</div>
      </div>

      <div style="display:flex;flex-direction:column;gap:${fiveCards ? "8px" : "12px"};">
        ${cards}
      </div>

      <div class="wm-summary green" style="margin-bottom:${fiveCards ? "12px" : "22px"};padding-top:${fiveCards ? "12px" : "15px"};">
        <div class="wm-summary-title">추천 지원사업 분석 요약</div>
        <div class="wm-summary-text" style="font-size:${fiveCards ? "13px" : "13.8px"};line-height:1.58;">${renderHighlightedHtml(m.pageSummaries.programs, "green", esc, r.market_tech_analysis?.highlights?.programs)}</div>
      </div>
    </div>
    ${footerHtml(5, totalPages)}
  </section>`;
}

function buildVersionReview(r, m, pageNo = 6, totalPages = 7) {
  const vr = m.versionReview;
  const kpiTotal = overallHeadlineValue(vr.overall);
  const contribs = vr.contributions || [];
  const versions = vr.versions || [];
  const vCount = versions.length;
  const isMulti = vCount >= 3;
  const chainText = versionChainText(vr);
  const omitText = omittedLabel(vr);
  const legendItems = versionLegendItems(vr);

  const kpiCards = [0, 1]
    .map((idx) => {
      const item = contribs[idx];
      if (!item) {
        if (idx === 0 && !contribs.length) {
          return `<div class="wm-card compact" style="padding:16px 20px;">
            <div style="font-size:11px;font-weight:700;color:#6E7582;">변동 영역</div>
            <div style="font-size:28px;font-weight:700;color:#6E7582;line-height:1.15;margin-top:5px;">0개</div>
            <div style="font-size:10.8px;color:#6E7582;margin-top:4px;">5개 영역 점수 유지</div>
          </div>`;
        }
        return `<div class="wm-card compact" style="padding:16px 20px;">
          <div style="font-size:11px;font-weight:700;color:#6E7582;">기타 영역</div>
          <div style="font-size:28px;font-weight:700;color:#6E7582;line-height:1.15;margin-top:5px;">유지</div>
          <div style="font-size:10.8px;color:#6E7582;margin-top:4px;">추가 점수 변동 없음</div>
        </div>`;
      }
      const isDown = !item.newly_scored && item.weighted_delta < 0;
      const chipCls = isDown ? "chip-coral-soft" : idx === 0 ? "chip-blue" : "chip-green";
      const valColor = isDown ? "#C94D2C" : idx === 0 ? "#3D6CB9" : "#2F7D3E";
      const valText = item.newly_scored
        ? "+" + item.weighted_delta.toFixed(2)
        : formatSigned(item.weighted_delta, 2);
      return `<div class="wm-card compact" style="padding:16px 20px;">
        <div style="display:flex;align-items:center;justify-content:space-between;gap:8px;">
          <span style="font-size:11.5px;font-weight:700;color:#22252A;">${esc(item.label)}</span>
          <span class="chip ${chipCls}" style="font-size:9.6px;padding:2px 8px;">비중 ${esc(item.weight)}%</span>
        </div>
        <div style="font-size:28px;font-weight:700;color:${valColor};line-height:1.15;margin-top:6px;letter-spacing:-0.02em;">${esc(valText)}</div>
        <div style="font-size:10.8px;color:#6E7582;margin-top:4px;">${esc(formatContributionMeta(item))}</div>
      </div>`;
    })
    .join("");

  const totalColor =
    kpiTotal.tone === "up"
      ? "#C8F6B8"
      : kpiTotal.tone === "down"
        ? "#FF9270"
        : "#FFFFFF";
  const metaParts = [isMulti ? `v${vr.prev_version_no}→v${vr.curr_version_no} ${kpiTotal.meta}` : kpiTotal.meta];
  if (isMulti && isFiniteNum(vr.overall?.immediate_score_delta)) {
    metaParts.push(`직전 v${vr.immediate_prev_version_no} 대비 ${formatSignedInt(vr.overall.immediate_score_delta)}`);
  }
  if (vr.other_changed_count > 0) {
    metaParts.push(`외 ${vr.other_changed_count}개 영역 포함`);
  }

  const totalCard = `<div class="wm-card-dark" style="padding:16px 20px;">
    <div style="font-size:11.5px;font-weight:700;color:#FF9270;">${isMulti ? "누적 가중합 변화" : "가중합 변화"}</div>
    <div style="font-size:${kpiTotal.value.length > 8 ? "22px" : "28px"};font-weight:700;color:${totalColor};line-height:1.15;margin-top:6px;letter-spacing:-0.02em;">${esc(kpiTotal.value)}</div>
    <div style="font-size:10.4px;color:#E5E7EB;margin-top:4px;line-height:1.35;">${esc(metaParts.filter(Boolean).join(" · "))}</div>
  </div>`;

  const colWidths =
    vCount === 2
      ? ["24%", "38%", "38%"]
      : vCount === 3
        ? ["20%", "26%", "27%", "27%"]
        : ["17%", "20%", "21%", "21%", "21%"];
  const cellFont = vCount >= 4 ? "10.3px" : "11.2px";

  const headCols = versions
    .map((v, i) => {
      const leg = legendItems[i];
      const dot = leg
        ? `<span style="display:inline-block;width:8.5px;height:8.5px;border-radius:999px;background-color:${leg.color};border:1.4px solid ${leg.stroke};margin-right:5px;vertical-align:-1px;"></span>`
        : "";
      return `<th style="width:${colWidths[i + 1] || "21%"};">${dot}v${esc(v.version_no)}</th>`;
    })
    .join("");

  const inputRows = (vr.input_changes || [])
    .slice(0, 5)
    .map((item) => {
      const vals = item.values || [item.before, item.after];
      const cells = vals
        .map((val, i) => {
          const changed = i > 0 && val !== vals[i - 1];
          const isLast = i === vals.length - 1;
          const leg = legendItems[i];
          const style = changed && leg
            ? `font-weight:700;color:${leg.ink};background-color:${leg.tintBg};`
            : i === 0
              ? "color:#6E7582;"
              : "color:#3A3F47;";
          const pill =
            !item.changed && isLast
              ? `<span class="chip chip-soft" style="font-size:9px;padding:1px 6px;">유지</span>`
              : "";
          return `<td style="${style}font-size:${cellFont};">
            <div style="display:flex;align-items:center;justify-content:space-between;gap:6px;">
              <span>${esc(val)}</span>${pill}
            </div>
          </td>`;
        })
        .join("");
      return `<tr>
        <td style="font-weight:700;color:#22252A;font-size:${cellFont};">${esc(item.label)}</td>
        ${cells}
      </tr>`;
    })
    .join("");

  const inputTable = inputRows
    ? `<div class="wm-card flush">
        <table class="wm-table">
          <thead>
            <tr>
              <th style="width:${colWidths[0]};">변경한 입력</th>
              ${headCols}
            </tr>
          </thead>
          <tbody>${inputRows}</tbody>
        </table>
      </div>
      ${vr.omitted_count > 0 ? `<div class="sec-note" style="margin-top:-6px;">${esc(omitText)} · 최근 ${vCount}개 버전의 점수 및 입력 변화를 표시했습니다.</div>` : ""}`
    : "";

  const legendHtml = legendItems
    .map(
      (leg) =>
        `<span style="display:inline-flex;align-items:center;gap:5px;"><span style="display:inline-block;width:10px;height:10px;border-radius:999px;background-color:${leg.color};border:1.5px solid ${leg.stroke};"></span>${esc(leg.label)}</span>`,
    )
    .join("");

  const noteBlock = vr.unchanged_note?.body
    ? `<div class="wm-summary blue">
        <div class="wm-summary-title">${esc(vr.unchanged_note.title || "아직 바뀌지 않은 부분")}</div>
        <div class="wm-summary-text">${esc(vr.unchanged_note.body)}</div>
      </div>`
    : "";

  const rightMeta =
    vr.omitted_count > 0
      ? `<span class="chip chip-blue" style="background-color:#FFFFFF;border:1px solid #C6D8F4;color:#1F3A66;font-size:10px;position:relative;top:10px;">${esc(omitText)} · 최근 ${vCount}개 버전</span>`
      : `<span class="ch-meta">${esc(chainText)} ${isMulti ? "누적 변화" : "비교"}</span>`;

  const headlineHtml = titleLinesHtml(vr.headline);

  return `
  <section class="a4-sheet">
    <div class="sheet-body tight" style="gap:14px;">
      <div>
        <div class="ch-bar">
          <span><strong>06</strong> &nbsp;/&nbsp; 버전 변화 리뷰</span>
          ${rightMeta}
        </div>
        <div class="ch-title" style="font-size:24px;line-height:1.26;margin-top:4px;">${headlineHtml}</div>
        <div class="ch-sub" style="margin-top:5px;font-size:11.8px;">${esc(vr.subcopy)}</div>
      </div>

      <div class="wm-card compact" style="padding:15px 18px;">
        <div class="sec-head" style="margin-bottom:8px;">
          <span>영역별 변화</span>
          <span style="display:inline-flex;align-items:center;gap:12px;font-size:10.6px;color:#3A3F47;">
            ${legendHtml}
            <span style="color:#6E7582;">단위 점</span>
          </span>
        </div>
        ${buildDumbbellSvg(vr, { width: 660, rowHeight: 45, padTop: 30, padBottom: 12 })}
      </div>

      <div style="display:grid;grid-template-columns:1fr 1fr 1fr;gap:12px;">
        ${kpiCards}
        ${totalCard}
      </div>

      ${inputTable}

      ${noteBlock}
    </div>
    ${footerHtml(pageNo, totalPages)}
  </section>`;
}

function buildMethod(r, m, pageNo = 6, totalPages = 6) {
  const values = m.scores.map((s) => `${s.value} × ${s.weight}%`).join(" + ");
  const review = r.patent_review_summary;
  const scopeBullets = [
    "시장 검색량, 특허 초록 비교, 공고 추천은 사업화 준비를 돕는 참고 자료이며 법적 침해 판단이나 신청 자격 확정이 아닙니다.",
    `내부 기업 DB(${BENCHMARK_STATS.total.toLocaleString("ko-KR")}곳)에 없는 경쟁사나 오프라인 대안이 실제 시장에 존재할 수 있습니다.`,
    review?.delivered_unique_count
      ? `특허 후보 ${review.delivered_unique_count}건 중 ${review.reviewed_unique_count}건의 초록을 핵심 기능과 대조했습니다(관련 ${review.related_unique_count ?? 0}건).`
      : "수집된 특허 후보가 없거나 검토 대기 상태입니다.",
  ];

  const scoreRows = m.friendlyScores
    .map((s) => {
      const cls =
        s.value == null
          ? "chip-soft"
          : s.value >= 90
            ? "chip-dark"
            : s.value < 70
              ? "chip-coral-soft"
              : "chip-blue";
      return `<tr>
        <td><strong style="color:#22252A;">${esc(s.label)}</strong></td>
        <td style="text-align:center;color:#6E7582;">${esc(s.weight)}%</td>
        <td style="text-align:center;"><span class="chip ${cls}">${s.value == null ? "보류" : esc(s.value) + "점"}</span></td>
        <td style="line-height:1.5;">${esc(s.friendlyProof)}</td>
      </tr>`;
    })
    .join("");

  const sourceChips = m.sources
    .split(" · ")
    .filter(Boolean)
    .map((name) => `<span class="chip chip-soft" style="font-size:11px;padding:4px 12px;color:#22252A;">${esc(name)}</span>`)
    .join("");

  return `
  <section class="a4-sheet">
    <div class="sheet-body tight" style="gap:12px;">
      <div>
        <div class="ch-bar">
          <span><strong>${String(pageNo).padStart(2, "0")}</strong> &nbsp;/&nbsp; 평가 방법과 자료 출처</span>
          <span class="ch-meta">산출 기준 &#183; 조사 범위 &#183; 근거 요약</span>
        </div>
        <div class="ch-title" style="font-size:24px;line-height:1.26;margin-top:4px;">${titleLinesHtml(m.pageHeadlines.method)}</div>
      </div>

      <!-- Stacked Card 1: Opaque Score Evidence Table -->
      <div class="wm-card flush">
        <table class="wm-table">
          <thead>
            <tr>
              <th style="width:20%;">평가 영역</th>
              <th style="width:10%;text-align:center;">비중</th>
              <th style="width:14%;text-align:center;">점수</th>
              <th style="width:56%;">판단 근거</th>
            </tr>
          </thead>
          <tbody>
            ${scoreRows}
          </tbody>
        </table>
      </div>

      <!-- Stacked Card 2: Scoring Rules -->
      <div class="wm-card compact">
        <div class="sec-head" style="margin-bottom:6px;"><span>점수 산출 기준</span></div>
        <div style="display:grid;grid-template-columns:1fr 1fr;gap:16px;font-size:11.3px;color:#3A3F47;line-height:1.52;">
          <div style="border-top:1px solid #EEF2F7;padding-top:8px;">
            <div style="font-size:11.2px;font-weight:700;color:#3D6CB9;margin-bottom:4px;">영역별 반영 비중</div>
            <div>• ${esc(scoring[0])}</div>
            <div style="margin-top:4px;">• ${esc(scoring[1])}</div>
          </div>
          <div style="border-top:1px solid #EEF2F7;padding-top:8px;">
            <div style="font-size:11.2px;font-weight:700;color:#3D6CB9;margin-bottom:4px;">세부 산정 방식</div>
            <div>• ${esc(scoring[2])}</div>
            ${m.calculation
              ? `<div style="margin-top:6px;padding:6px 10px;border-radius:10px;background:#EBF1FC;color:#1F3A66;font-size:10.8px;font-weight:700;">${esc(values)} = ${esc(m.calculation)}</div>`
              : ""}
          </div>
        </div>
      </div>

      <!-- Stacked Card 3: Data Sources & Scope -->
      <div class="wm-card compact">
        <div class="sec-head" style="margin-bottom:8px;"><span>자료 출처와 조사 범위</span></div>
        <div style="display:flex;flex-wrap:wrap;gap:7px;margin-bottom:9px;">
          ${sourceChips}
        </div>
        <div class="wm-card-soft" style="padding:10px 14px;font-size:11.2px;color:#3A3F47;line-height:1.5;">
          ${scopeBullets.map((b) => `<div style="margin:2px 0;">• ${esc(b)}</div>`).join("")}
        </div>
      </div>

      <div class="wm-summary blue">
        <div class="wm-summary-title">${esc(r.overall_score == null ? "종합점수가 보류된 이유와 다음 단계" : m.total + " · 점수 활용 안내")}</div>
        <div class="wm-summary-text">${esc(m.pendingExplain)}</div>
      </div>
    </div>
    ${footerHtml(pageNo, totalPages)}
  </section>`;
}

export function buildPdfSheets(r, m, logoSvg) {
  const hasReview = Boolean(m.versionReview);
  const totalPages = hasReview ? 7 : 6;
  const sheets = [
    buildCover(r, m, logoSvg),
    buildOverview(r, m, totalPages),
    buildMarket(r, m, totalPages),
    buildLandscape(r, m, totalPages),
    buildActions(r, m, totalPages),
    buildResources(r, m, totalPages),
  ];
  if (hasReview) {
    sheets.push(buildVersionReview(r, m, 6, totalPages));
  }
  sheets.push(buildMethod(r, m, hasReview ? 7 : 6, totalPages));
  return sheets;
}
