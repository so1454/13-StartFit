<script setup>
import { ref, computed, onBeforeUnmount } from "vue";
import logo from "./f3.svg";
import { BENCHMARK_POINTS, BENCHMARK_STATS } from "./startupBenchmark.js";
import { highlightParts } from "./highlight.js";
import { scoreHeadline, radarGeometry, chartLabel } from "./scoreVisual.js";
import { splitHeadlineTwoLines } from "./versionReview.js";
const props = defineProps({ report: Object, model: Object });
const overviewLines = computed(() =>
  splitHeadlineTwoLines(props.model.pageHeadlines?.overview || props.model.title),
);
const busy = ref(false),
  failed = ref(false);
let active = true;
onBeforeUnmount(() => (active = false));

const pos = computed(() => props.model.positioning);
const fid = computed(() => props.model.fidelity);
const ringStyle = computed(() => {
  const score = Math.max(0, Math.min(100, fid.value.score || 0));
  const r = 60;
  const c = 2 * Math.PI * r;
  return {
    strokeDasharray: `${((score / 100) * c).toFixed(2)} ${c.toFixed(2)}`,
    stroke: fid.value.low_confidence ? "#FF9270" : "#C8F6B8",
    strokeLinecap: "round",
  };
});

// Scatter coordinate transform (SVG 320x250)
const SW = 320,
  SH = 250,
  PAD_L = 30,
  PAD_B = 26,
  PAD_T = 14,
  PAD_R = 14;
const PW = SW - PAD_L - PAD_R;
const PH = SH - PAD_T - PAD_B;
const sx = (v) => PAD_L + (Math.max(0, Math.min(5, v)) / 5) * PW;
const sy = (v) => PAD_T + PH - (Math.max(0, Math.min(5, v)) / 5) * PH;
const starPoints = computed(() => {
  const ux = sx(pos.value.x);
  const uy = sy(pos.value.y);
  const pts = [];
  for (let i = 0; i < 10; i++) {
    const rad = i % 2 === 0 ? 10 : 4.2;
    const ang = (Math.PI / 5) * i - Math.PI / 2;
    pts.push(
      `${(ux + Math.cos(ang) * rad).toFixed(1)},${(uy + Math.sin(ang) * rad).toFixed(1)}`,
    );
  }
  return pts.join(" ");
});

const isFallbackSummary = computed(
  () => props.report.market_tech_analysis?.ai04_status === "fallback",
);
const execHl = computed(() =>
  highlightParts(
    props.report.executive_summary,
    props.report?.market_tech_analysis?.highlights?.executive_summary,
  ),
);
const hasOverall = computed(() => Number.isFinite(props.report.overall_score));
const ovInfo = computed(() => scoreHeadline(props.report, props.model));
const ovRingStyle = computed(() => {
  const score = hasOverall.value
    ? Math.max(0, Math.min(100, props.report.overall_score))
    : 0;
  const c = 2 * Math.PI * 34;
  return {
    strokeDasharray: `${((score / 100) * c).toFixed(2)} ${c.toFixed(2)}`,
    stroke: !hasOverall.value
      ? "#9CA3AF"
      : score >= 80
        ? "#C8F6B8"
        : score >= 60
          ? "#BCD3F7"
          : "#FF9270",
    strokeLinecap: "round",
  };
});
const radar = computed(() => radarGeometry(props.model.scores, 112, 92, 52));
const barColor = (v) =>
  !Number.isFinite(v)
    ? "#E2E8F0"
    : v >= 90
      ? "#2C3037"
      : v >= 70
        ? "#3D6CB9"
        : "#FF9270";

function jump(event) {
  const target = document.getElementById(event.currentTarget.hash.slice(1));
  if (!target) return;
  event.preventDefault();
  target.setAttribute("tabindex", "-1");
  target.focus({ preventScroll: true });
  target.scrollIntoView({ block: "start" });
}
async function download() {
  if (busy.value) return;
  busy.value = true;
  failed.value = false;
  try {
    const { makePdf } = await import("./pdf");
    const blob = await makePdf(props.report, props.model);
    if (!active) return;
    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = url;
    link.download =
      "StartFit-report-" +
      props.report.id +
      "-v" +
      props.report.version_no +
      ".pdf";
    document.body.append(link);
    link.click();
    link.remove();
    setTimeout(() => URL.revokeObjectURL(url), 60000);
  } catch {
    failed.value = true;
  } finally {
    busy.value = false;
  }
}
</script>
<template>
  <div class="brief">
    <div class="toolbar">
      <img :src="logo" alt="StartFit" width="108" />
      <div class="jump">
        <a @click="jump" href="#market">시장과 고객</a
        ><a @click="jump" href="#landscape">경쟁·특허</a
        ><a @click="jump" href="#risks">리스크·실행</a
        ><a v-if="report.result_available" @click="jump" href="#programs"
          >지원사업</a
        ><a v-if="model.versionReview" @click="jump" href="#version-review"
          >버전 변화</a
        ><a @click="jump" href="#scores">평가 방법</a>
      </div>
      <button :disabled="busy" @click="download">
        {{
          busy
            ? "PDF 생성 중…"
            : failed
              ? "PDF 다시 다운로드"
              : "PDF 다운로드　↓"
        }}
      </button>
    </div>
    <p role="alert" v-if="failed">
      PDF를 만들지 못했습니다. 연결을 확인하고 다시 시도해 주세요.
    </p>
    <p role="status" v-for="flag in model.flags" :key="flag">{{ flag }}</p>
    <div class="report-intro">
      <div>
        <b class="eyebrow">01 / 종합 요약</b>
        <h1>
          <template v-for="(line, i) in overviewLines" :key="i">
            <br v-if="i > 0" />{{ line }}
          </template>
        </h1>
        <p>{{ model.lead }}</p>
        <small
          ><span class="hl-green">{{ model.authorNickname }}</span
          >님 · {{ model.title }} · {{ model.date }}　 /　 평가 보고서 · v{{
            report.version_no
          }}</small
        >
        <div class="archetype-banner">
          <span>나의 창업준비 유형</span>
          <strong>{{ pos.archetype }}</strong>
        </div>
      </div>

      <div class="hero-split">
        <div class="score-hero-card">
          <div class="score-banner">
            <div class="ov-ring" aria-hidden="true">
              <svg viewBox="0 0 84 84">
                <circle
                  cx="42"
                  cy="42"
                  r="34"
                  fill="none"
                  stroke="rgba(255,255,255,0.16)"
                  stroke-width="8"
                />
                <circle
                  v-if="hasOverall"
                  cx="42"
                  cy="42"
                  r="34"
                  fill="none"
                  stroke-width="8"
                  :style="ovRingStyle"
                  transform="rotate(-90 42 42)"
                />
                <circle
                  v-else
                  cx="42"
                  cy="42"
                  r="34"
                  fill="none"
                  stroke="#9CA3AF"
                  stroke-width="6"
                  stroke-dasharray="6 5"
                />
              </svg>
              <span>
                <strong :class="{ pending: !hasOverall }">{{
                  hasOverall ? report.overall_score : "보류"
                }}</strong>
                <small v-if="hasOverall">/ 100</small>
              </span>
            </div>
            <div class="ov-label">
              <small>가중 합계</small>
              <strong>종합점수</strong>
              <p>성공 확률과는 다른 지표입니다.</p>
            </div>
            <div class="ov-insight">
              <strong :class="{ warn: !hasOverall }">{{ ovInfo.title }}</strong>
              <p>{{ ovInfo.detail }}</p>
            </div>
          </div>

          <div class="radar-body">
            <div class="radar-head">
              <strong>01 영역별 준비 수준</strong>
              <span>단위 점 / 100</span>
            </div>
            <div class="radar-grid">
              <svg
                viewBox="-16 0 256 176"
                class="radar-svg"
                aria-label="5개 영역 준비 수준 레이더 차트"
              >
                <polygon
                  v-for="(pts, i) in radar.rings"
                  :key="'r' + i"
                  :points="pts"
                  :fill="i === 3 ? '#F8FAFC' : 'none'"
                  stroke="#DCE3EE"
                  stroke-width="1"
                />
                <line
                  v-for="(l, i) in radar.spokes"
                  :key="'s' + i"
                  :x1="l.x1"
                  :y1="l.y1"
                  :x2="l.x2"
                  :y2="l.y2"
                  stroke="#DCE3EE"
                  stroke-width="1"
                />
                <template v-if="radar.hasAny">
                  <polygon
                    :points="radar.polygon"
                    fill="#BCD3F7"
                    fill-opacity="0.5"
                    stroke="#3D6CB9"
                    stroke-width="2"
                    stroke-linejoin="round"
                  />
                  <circle
                    v-for="(p, i) in radar.dataPts.filter((d) => d.scored)"
                    :key="'d' + i"
                    :cx="p.x"
                    :cy="p.y"
                    r="3.5"
                    fill="#2C3037"
                    stroke="#FFFFFF"
                    stroke-width="1.2"
                  />
                </template>
                <template v-else>
                  <rect
                    x="60"
                    y="80"
                    width="104"
                    height="24"
                    rx="12"
                    fill="#FFFFFF"
                    stroke="#DCE3EE"
                  />
                  <text
                    x="112"
                    y="96"
                    text-anchor="middle"
                    font-size="10"
                    font-weight="700"
                    fill="#6E7582"
                  >
                    근거 보완 후 표시
                  </text>
                </template>
                <text
                  v-for="(lb, i) in radar.labels"
                  :key="'l' + i"
                  :x="lb.x"
                  :y="lb.y"
                  :text-anchor="lb.anchor"
                  font-size="11"
                  font-weight="700"
                  fill="#22252A"
                >
                  {{ lb.text }}
                </text>
              </svg>

              <div class="bar-list">
                <div class="bar-row" v-for="item in model.scores" :key="item.key">
                  <span>{{ chartLabel(item.label) }}</span>
                  <div class="bar-track">
                    <i
                      :style="{
                        width: (item.value ?? 0) + '%',
                        background: barColor(item.value),
                      }"
                    ></i>
                  </div>
                  <b
                    :class="{
                      pending: item.value == null,
                      low: item.value != null && item.value < 70,
                    }"
                    >{{ item.value == null ? "보류" : item.value }}</b
                  >
                </div>
              </div>
            </div>
          </div>
        </div>

        <div class="fidelity-card">
          <div class="rule">
            <b>사용자 답변 성실도</b>
          </div>
          <div class="plot-compact">
            <div class="ring-compact" aria-hidden="true">
              <svg viewBox="0 0 150 150">
                <circle
                  cx="75"
                  cy="75"
                  r="60"
                  fill="none"
                  stroke="#EBF1FC"
                  stroke-width="18"
                />
                <circle
                  cx="75"
                  cy="75"
                  r="60"
                  fill="none"
                  stroke-width="18"
                  :style="ringStyle"
                  transform="rotate(-90 75 75)"
                />
              </svg>
              <span
                ><strong>{{ fid.score }}</strong
                ><small>/ 100점</small></span
              >
            </div>
            <div class="legend">
              <div v-for="p in fid.parts" :key="p.key">
                <span>{{ p.label }}</span>
                <b :class="{ good: p.score >= 16, low: p.score < 10 }"
                  >{{ p.score }}/{{ p.max }}</b
                >
              </div>
            </div>
          </div>
          <p class="fid-note" :class="{ warn: fid.low_confidence }">
            • 기준 점수({{ fid.threshold }}점) 이하이면 분석 정확도가 낮아질 수
            있어요.
          </p>
        </div>
      </div>
    </div>

    <div class="pos-section">
      <h2>
        영역별 준비도
        <small class="sub-head"
          >스타트업 {{ BENCHMARK_STATS.total.toLocaleString("ko-KR") }}곳 대비
          포지셔닝</small
        >
      </h2>
      <div class="pos-grid">
        <div class="pos-body">
          <div class="scatter-wrap">
            <svg
              :viewBox="`0 0 ${SW} ${SH}`"
              class="scatter"
              aria-label="스타트업 임베딩 4사분면 포지셔닝 차트"
            >
              <rect
                :x="PAD_L"
                :y="PAD_T"
                :width="PW"
                :height="PH"
                rx="8"
                fill="#FCFDFC"
                stroke="#E4E9F2"
              />
              <g v-for="t in [1, 2, 3, 4]" :key="t">
                <line
                  :x1="sx(t)"
                  :y1="PAD_T"
                  :x2="sx(t)"
                  :y2="PAD_T + PH"
                  stroke="#E6ECF5"
                  stroke-dasharray="2 3"
                />
                <line
                  :x1="PAD_L"
                  :y1="sy(t)"
                  :x2="PAD_L + PW"
                  :y2="sy(t)"
                  stroke="#E6ECF5"
                  stroke-dasharray="2 3"
                />
              </g>
              <circle
                v-for="(pt, i) in BENCHMARK_POINTS"
                :key="i"
                :cx="sx(pt[0])"
                :cy="sy(pt[1])"
                r="2.5"
                fill="#BCD3F7"
                fill-opacity="0.78"
              />
              <line
                :x1="sx(pos.mean_x)"
                :y1="PAD_T"
                :x2="sx(pos.mean_x)"
                :y2="PAD_T + PH"
                stroke="#2C3037"
                stroke-opacity="0.45"
                stroke-width="1.2"
                stroke-dasharray="3 3"
              />
              <line
                :x1="PAD_L"
                :y1="sy(pos.mean_y)"
                :x2="PAD_L + PW"
                :y2="sy(pos.mean_y)"
                stroke="#2C3037"
                stroke-opacity="0.45"
                stroke-width="1.2"
                stroke-dasharray="3 3"
              />
              <circle
                :cx="sx(pos.x)"
                :cy="sy(pos.y)"
                r="14"
                fill="#FF9270"
                fill-opacity="0.26"
              />
              <polygon
                :points="starPoints"
                fill="#FF9270"
                stroke="#FFFFFF"
                stroke-width="1.6"
              />
            </svg>
            <div class="axis-x">
              <span>← 경쟁 밀집 (레드오션)</span>
              <span class="blue">차별화 여지 (블루오션) →</span>
            </div>
            <p class="pos-caption">
              ★ 나의 위치 ({{ pos.x.toFixed(1) }}, {{ pos.y.toFixed(1) }}) · Y축:
              사업화 준비도
            </p>
          </div>

          <div class="delta-col">
            <div class="delta-card">
              <span class="d-title">시장 차별화 지수</span>
              <div class="d-val" :class="pos.delta_x >= 0 ? 'up-blue' : 'down'">
                {{ pos.delta_x >= 0 ? "▲" : "▼" }}
                {{ Math.abs(pos.delta_x).toFixed(1) }}
                <small>스타트업 평균 대비</small>
              </div>
              <p>
                {{
                  pos.delta_x >= 0
                    ? "유사 기업 밀집도가 평균보다 낮아 차별화 여지가 있습니다."
                    : "유사 기업이 많은 편이라 뾰족한 차별화가 핵심입니다."
                }}
              </p>
            </div>
            <div class="delta-card">
              <span class="d-title">사업화 준비도</span>
              <div class="d-val" :class="pos.delta_y >= 0 ? 'up-green' : 'down'">
                {{ pos.delta_y >= 0 ? "▲" : "▼" }}
                {{ Math.abs(pos.delta_y).toFixed(1) }}
                <small>스타트업 평균 대비</small>
              </div>
              <p>
                {{
                  pos.delta_y >= 0
                    ? "평가 점수와 입력 구체성이 평균보다 높은 편입니다."
                    : "고객·기술·자금 검증을 채워 준비도를 끌어올려 보세요."
                }}
              </p>
            </div>
          </div>
        </div>
      </div>
    </div>

    <div class="summary-pair">
      <details
        v-if="report.executive_summary && isFallbackSummary"
        class="summary-hero fallback"
      >
        <summary>{{ model.summaryLabel }}</summary>
        <p>{{ report.executive_summary }}</p>
      </details>
      <section v-else-if="report.executive_summary" class="summary-hero">
        <h3>{{ model.summaryLabel }}</h3>
        <p>
          {{ execHl.before
          }}<mark v-if="execHl.match" class="hl-blue">{{ execHl.match }}</mark
          >{{ execHl.after }}
        </p>
      </section>

      <aside class="caution">
        <span class="caution-label">지금 바로 해볼 일</span>
        <strong v-if="model.focusTitle">{{ model.focusTitle }}</strong>
        <p>{{ model.focusNext }}</p>
      </aside>
    </div>
  </div>
</template>
<style scoped>
.toolbar,
.rule,
.plot,
.legend > div,
.axis-x,
.archetype-banner {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
}
.toolbar {
  border-bottom: 1px solid #e4e9f2;
  padding: 16px 0;
}
.jump {
  display: flex;
  gap: 24px;
  font-size: 15px;
  color: #3a3f47;
  font-weight: 500;
}
.jump a:hover {
  color: #3d6cb9;
  text-decoration: underline;
  text-underline-offset: 4px;
}
button {
  background: #2c3037;
  color: white;
  border-radius: 999px;
  font-weight: 600;
  padding: 10px 20px;
  font-size: var(--text-body);
}
.report-intro {
  display: grid;
  grid-template-columns: 1fr;
  gap: 20px;
  padding: 28px 0 24px;
  border-bottom: 1px solid #d8e5f8;
}
.report-intro > *,
.pos-grid > * {
  min-width: 0;
}
.eyebrow {
  color: #3d6cb9;
  font-size: var(--text-body);
}
.hl-green {
  background: linear-gradient(transparent 38%, #c8f6b8 38%, #c8f6b8 94%, transparent 94%);
  padding: 0 3px;
  color: #22252a;
  font-weight: 700;
}
h1 {
  font-size: clamp(30px, 3.5vw, 46px);
  letter-spacing: -0.04em;
  font-weight: 800;
  line-height: 1.22;
  margin: 12px 0;
  color: #22252a;
}
p {
  color: #3a3f47;
  margin-top: 8px;
}
.report-intro p {
  font-size: 17px;
  line-height: 1.55;
}
small {
  font-size: var(--text-body);
}
.report-intro p + small {
  display: block;
  margin-top: 12px;
  color: #6e7582;
}
.archetype-banner {
  margin-top: 18px;
  padding: 14px 20px;
  background: #ffffff;
  border: 1px solid #e4e9f2;
  border-left: 5px solid #bcd3f7;
  color: #22252a;
  border-radius: 14px;
}
.archetype-banner span {
  font-size: var(--text-body);
  font-weight: 700;
  color: #3d6cb9;
}
.archetype-banner strong {
  font-size: 20px;
  font-weight: 800;
  color: #22252a;
}
.hero-split {
  display: grid;
  grid-template-columns: 7fr 3fr;
  gap: 18px;
  align-items: stretch;
}
.score-hero-card {
  background: #ffffff;
  border: 1px solid #e4e9f2;
  border-radius: 18px;
  overflow: hidden;
  display: flex;
  flex-direction: column;
}
.score-banner {
  background: #2c3037;
  color: #ffffff;
  padding: 20px 24px;
  display: flex;
  align-items: center;
  gap: 20px;
}
.ov-ring {
  position: relative;
  width: 96px;
  height: 96px;
  flex: none;
}
.ov-ring svg {
  width: 100%;
  display: block;
}
.ov-ring span {
  position: absolute;
  inset: 0;
  display: grid;
  place-content: center;
  text-align: center;
}
.ov-ring strong {
  font-size: 30px;
  font-weight: 700;
  color: #ffffff;
  line-height: 1;
}
.ov-ring strong.pending {
  font-size: 18px;
}
.ov-ring small {
  font-size: var(--text-badge);
  color: #cbd5e1;
  margin-top: 2px;
}
.ov-label {
  flex: none;
}
.ov-label small {
  display: block;
  font-size: var(--text-meta);
  color: #cbd5e1;
}
.ov-label strong {
  display: block;
  font-size: 20px;
  color: #ffffff;
  margin: 2px 0;
}
.ov-label p {
  font-size: var(--text-body);
  color: #9ca3af;
  margin: 4px 0 0;
}
.ov-insight {
  flex: 1;
  min-width: 0;
  border-left: 1px solid rgba(255, 255, 255, 0.16);
  padding-left: 20px;
}
.ov-insight strong {
  font-size: 16px;
  color: #c8f6b8;
}
.ov-insight strong.warn {
  color: #ff9270;
}
.ov-insight p {
  font-size: var(--text-body);
  line-height: 1.55;
  color: #e5e7eb;
  margin: 6px 0 0;
}
.radar-body {
  padding: 18px 22px 20px;
  flex: 1;
}
.radar-head {
  display: flex;
  justify-content: space-between;
  align-items: center;
  font-size: var(--text-meta);
  color: #6e7582;
  margin-bottom: 10px;
}
.radar-head strong {
  color: #22252a;
  font-size: var(--text-body);
}
.radar-grid {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 20px;
  align-items: center;
}
.radar-svg {
  width: 100%;
  max-width: 296px;
  margin: 0 auto;
  display: block;
}
.bar-list {
  display: grid;
  gap: 14px;
}
.bar-row {
  display: grid;
  grid-template-columns: 7.6em 1fr 36px;
  align-items: center;
  gap: 10px;
  font-size: var(--text-body);
  color: #3a3f47;
}
.bar-track {
  height: 10px;
  border-radius: 999px;
  background: #ebf1fc;
  overflow: hidden;
}
.bar-track i {
  display: block;
  height: 100%;
  border-radius: 999px;
}
.bar-row b {
  text-align: right;
  color: #22252a;
}
.bar-row b.low {
  color: #c94d2c;
}
.bar-row b.pending {
  color: #6e7582;
  font-size: var(--text-badge);
}
.fidelity-card {
  background: #ffffff;
  border: 1px solid #e4e9f2;
  border-radius: 18px;
  padding: 18px 20px;
  display: flex;
  flex-direction: column;
  justify-content: space-between;
}
.rule {
  border-bottom: 1px solid #e4e9f2;
  padding-bottom: 8px;
  color: #2f7d3e;
  justify-content: center;
}
.plot-compact {
  margin-top: 12px;
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 10px;
}
.ring-compact {
  position: relative;
  width: 104px;
  line-height: 1.1;
}
.ring-compact svg {
  width: 100%;
  display: block;
}
.ring-compact span {
  position: absolute;
  inset: 0;
  display: grid;
  place-content: center;
  text-align: center;
}
.ring-compact strong {
  font-size: 28px;
  font-weight: 700;
  color: #22252a;
}
.ring-compact small {
  font-size: var(--text-badge);
  color: #6e7582;
}
.legend {
  width: 100%;
  font-size: var(--text-meta);
}
.legend > div {
  padding: 5px 0;
  border-bottom: 1px solid #f1f4f9;
}
.legend b {
  color: #3d6cb9;
  white-space: nowrap;
}
.legend b.good {
  color: #2f7d3e;
}
.legend b.low {
  color: #c94d2c;
}
.fid-note {
  margin-top: 10px;
  font-size: var(--text-body);
  color: #6e7582;
}
.fid-note.warn {
  color: #c94d2c;
  font-weight: 600;
}
.pos-section {
  padding: 28px 0 18px;
}
h2 {
  font-size: 24px;
  font-weight: 750;
  color: #22252a;
  margin-bottom: 16px;
}
.sub-head {
  font-size: var(--text-body);
  font-weight: 500;
  color: #6e7582;
  margin-left: 10px;
}
.pos-grid {
  display: grid;
  grid-template-columns: 1fr;
  gap: 20px;
  align-items: stretch;
  background: #ffffff;
  border: 1px solid #e4e9f2;
  border-radius: 18px;
  padding: 24px;
}
.pos-body {
  display: grid;
  grid-template-columns: 7fr 3fr;
  gap: 16px;
  align-items: stretch;
  background: #ebf1fc;
  border-radius: 14px;
  padding: 16px;
}
.scatter-wrap {
  background: #ffffff;
  border: 1px solid #d8e5f8;
  border-radius: 12px;
  padding: 14px;
  display: flex;
  flex-direction: column;
  justify-content: space-between;
}
.scatter {
  width: 100%;
  display: block;
}
.axis-x {
  font-size: var(--text-meta);
  color: #6e7582;
  padding: 6px 8px 0;
}
.axis-x .blue {
  color: #3d6cb9;
  font-weight: 600;
}
.pos-caption {
  font-size: var(--text-body);
  font-weight: 600;
  color: #22252a;
  margin-top: 6px;
  text-align: center;
}
.delta-col {
  display: grid;
  grid-template-columns: 1fr;
  gap: 14px;
}
.delta-card {
  background: #ffffff;
  border: 1px solid #d8e5f8;
  border-radius: 12px;
  padding: 18px 20px;
  display: flex;
  flex-direction: column;
  justify-content: center;
}
.d-title {
  font-size: var(--text-body);
  font-weight: 700;
  color: #22252a;
}
.d-val {
  font-size: 30px;
  font-weight: 800;
  margin: 6px 0 4px;
}
.d-val.up-blue {
  color: #3d6cb9;
}
.d-val.up-green {
  color: #2f7d3e;
}
.d-val.down {
  color: #c94d2c;
}
.d-val small {
  font-size: var(--text-body);
  font-weight: 500;
  color: #6e7582;
  margin-left: 4px;
}
.delta-card p {
  font-size: var(--text-body);
  line-height: 1.5;
  color: #3a3f47;
  margin: 0;
}
.mini-scores {
  border-top: 1px solid #e4e9f2;
  padding-top: 18px;
}
.mini-scores h3 {
  font-size: 15px;
  font-weight: 700;
  color: #22252a;
  margin-bottom: 12px;
}
.score {
  display: flex;
  justify-content: space-between;
  padding: 10px 4px;
  border-bottom: 1px solid #f1f4f9;
  font-size: 15px;
}
.score b {
  color: #3d6cb9;
}
.score b.high {
  color: #2f7d3e;
}
.score b.low {
  color: #c94d2c;
}
.score b.pending {
  color: #6e7582;
}
.total-line {
  margin-top: 12px;
}
.total-badge {
  display: inline-block;
  font-size: 16px;
  color: #ffffff;
  background: #2c3037;
  padding: 5px 14px;
  border-radius: 999px;
}
.total-line p {
  font-size: var(--text-body);
  color: #6e7582;
  margin-top: 6px;
}
.summary-pair {
  display: grid;
  grid-template-columns: 1fr;
  gap: 16px;
  margin-top: 18px;
}
.summary-hero {
  padding: 22px 24px;
  background: #ffffff;
  border: 1px solid #e4e9f2;
  border-radius: 16px;
}
.summary-hero h3,
.summary-hero summary {
  display: inline-block;
  font-size: 15.5px;
  font-weight: 700;
  padding: 5px 16px;
  border: 1.8px solid #bcd3f7;
  border-radius: 999px;
  color: #2f5ea8;
  background: #ffffff;
  cursor: pointer;
}
.summary-hero p {
  font-size: 16.5px;
  line-height: 1.72;
  color: #22252a;
  margin-top: 12px;
}
.summary-hero mark {
  font-weight: 700;
}
.caution {
  padding: 22px 24px;
  background: #3e4249;
  color: #ffffff;
  border-radius: 16px;
  display: flex;
  flex-direction: column;
  gap: 6px;
}
.caution-label {
  font-size: var(--text-body);
  font-weight: 700;
  color: #ff9270;
}
.caution strong {
  color: #ffffff;
  font-size: 17px;
  line-height: 1.35;
}
.caution p {
  color: #e5e7eb;
  font-size: var(--text-body);
  line-height: 1.6;
  margin-top: 2px;
}
@media (max-width: 960px) {
  .jump {
    display: none;
  }
  .hero-split,
  .radar-grid,
  .pos-body {
    grid-template-columns: 1fr;
  }
  .score-banner {
    flex-wrap: wrap;
  }
  .ov-insight {
    border-left: none;
    border-top: 1px solid rgba(255, 255, 255, 0.16);
    padding-left: 0;
    padding-top: 12px;
  }
  .sub-head {
    display: block;
    margin-left: 0;
    margin-top: 4px;
  }
}
</style>
