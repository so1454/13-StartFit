<script setup>
import { computed } from "vue";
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

const props = defineProps({
  review: { type: Object, required: true },
});

const isMulti = computed(() => (props.review.versions?.length || 0) >= 3);
const chainText = computed(() => versionChainText(props.review));
const omitText = computed(() => omittedLabel(props.review));
const legendItems = computed(() => versionLegendItems(props.review));
const geo = computed(() =>
  dumbbellGeometry(props.review, { width: 680, rowHeight: 48, padTop: 34, padBottom: 14 }),
);
const kpiTotal = computed(() => overallHeadlineValue(props.review.overall));
const headlineLines = computed(() => splitHeadlineTwoLines(props.review.headline));
const contribs = computed(() => props.review.contributions || []);

const metaLine = computed(() => {
  const parts = [];
  if (isMulti.value) {
    parts.push("v" + props.review.prev_version_no + "→v" + props.review.curr_version_no + " " + kpiTotal.value.meta);
  } else {
    parts.push(kpiTotal.value.meta);
  }
  if (isMulti.value && isFiniteNum(props.review.overall?.immediate_score_delta)) {
    parts.push(
      "직전 v" +
        props.review.immediate_prev_version_no +
        " 대비 " +
        formatSignedInt(props.review.overall.immediate_score_delta),
    );
  }
  if (props.review.other_changed_count > 0) {
    parts.push("외 " + props.review.other_changed_count + "개 영역 포함");
  }
  return parts.filter(Boolean).join(" · ");
});

const contribChipClass = (item, idx) => {
  if (!item) return "chip-soft";
  if (!item.newly_scored && item.weighted_delta < 0) return "chip-coral-soft";
  return idx === 0 ? "chip-blue" : "chip-green";
};

const contribValueColor = (item, idx) => {
  if (!item) return "#6E7582";
  if (!item.newly_scored && item.weighted_delta < 0) return "#C94D2C";
  return idx === 0 ? "#3D6CB9" : "#2F7D3E";
};

const contribValue = (item) => {
  if (!item) return "—";
  if (item.newly_scored) return "+" + item.weighted_delta.toFixed(2);
  return formatSigned(item.weighted_delta, 2);
};

const cellChanged = (values, i) => i > 0 && values[i] !== values[i - 1];
const cellStyle = (values, i) => {
  if (!cellChanged(values, i)) return undefined;
  const leg = legendItems.value[i];
  if (!leg) return undefined;
  return {
    backgroundColor: leg.tintBg,
    color: leg.ink,
    fontWeight: "700",
  };
};
</script>

<template>
  <section id="version-review" class="panel detail-panel vr-panel">
    <div class="vr-ch-bar">
      <span class="vr-eyebrow">
        <strong>06 / 버전 변화 리뷰</strong>
      </span>
      <span v-if="review.omitted_count > 0" class="vr-omit-pill">
        {{ omitText }} · 최근 {{ review.versions.length }}개 버전
      </span>
      <span v-else class="vr-meta">
        {{ chainText }} {{ isMulti ? "누적 변화" : "비교" }}
      </span>
    </div>

    <h2 class="vr-headline">
      <template v-for="(line, i) in headlineLines" :key="i">
        <br v-if="i > 0" />{{ line }}
      </template>
    </h2>
    <p class="vr-subcopy">{{ review.subcopy }}</p>

    <div class="vr-card vr-chart-card">
      <div class="vr-chart-head">
        <strong>영역별 변화</strong>
        <div class="vr-legend" aria-label="차트 범례">
          <span v-for="leg in legendItems" :key="leg.version_no">
            <i
              class="dot"
              :style="{ backgroundColor: leg.color, borderColor: leg.stroke }"
            ></i>{{ leg.label }}
          </span>
          <span class="vr-unit">단위 점</span>
        </div>
      </div>

      <svg
        :viewBox="`0 0 ${geo.width} ${geo.height}`"
        class="vr-dumbbell"
        :aria-label="`${chainText} 5개 영역 점수 변화 차트`"
      >
        <g v-for="tick in geo.ticks" :key="tick.val">
          <line
            :x1="tick.x"
            :y1="geo.gridTop"
            :x2="tick.x"
            :y2="geo.gridBottom"
            stroke="#DCE4F0"
            stroke-width="1"
          />
          <text
            :x="tick.x"
            :y="geo.gridTop - 10"
            text-anchor="middle"
            font-size="12"
            font-weight="600"
            fill="#6E7582"
          >
            {{ tick.val }}
          </text>
        </g>

        <g v-for="row in geo.rows" :key="row.key">
          <text
            x="10"
            :y="row.y + 4.5"
            font-size="13.5"
            font-weight="600"
            fill="#22252A"
          >
            {{ row.label }}
          </text>
          <line
            v-if="row.hasPending"
            :x1="geo.plotLeft"
            :y1="row.y"
            :x2="geo.plotRight"
            :y2="row.y"
            stroke="#CBD5E1"
            stroke-width="1.2"
            stroke-dasharray="3 4"
          />
          <line
            v-for="(seg, sIdx) in row.segments"
            :key="'s' + sIdx"
            :x1="seg.x1"
            :y1="seg.y"
            :x2="seg.x2"
            :y2="seg.y"
            :stroke="seg.color"
            :stroke-width="seg.strokeWidth"
            stroke-linecap="round"
          />
          <circle
            v-for="(dot, dIdx) in row.dots"
            :key="'d' + dIdx"
            :cx="dot.cx"
            :cy="dot.cy"
            :r="dot.r"
            :fill="dot.color"
            :stroke="dot.stroke"
            :stroke-width="dot.strokeWidth"
          />
          <text
            :x="geo.width - 10"
            :y="row.y + 4.5"
            text-anchor="end"
            font-size="13"
            :font-weight="row.badge.tone === 'same' || row.badge.tone === 'pending' ? 500 : 700"
            :fill="
              row.badge.tone === 'up'
                ? '#3D6CB9'
                : row.badge.tone === 'down'
                  ? '#C94D2C'
                  : '#6E7582'
            "
          >
            {{ row.badge.text }}
          </text>
        </g>
      </svg>
    </div>

    <div class="vr-kpi-grid">
      <div v-for="idx in [0, 1]" :key="idx" class="vr-kpi-card">
        <template v-if="contribs[idx]">
          <div class="vr-kpi-top">
            <span class="vr-kpi-label">{{ contribs[idx].label }}</span>
            <span class="vr-chip" :class="contribChipClass(contribs[idx], idx)">
              비중 {{ contribs[idx].weight }}%
            </span>
          </div>
          <strong class="vr-kpi-value" :style="{ color: contribValueColor(contribs[idx], idx) }">
            {{ contribValue(contribs[idx]) }}
          </strong>
          <small class="vr-kpi-meta">{{ formatContributionMeta(contribs[idx]) }}</small>
        </template>
        <template v-else-if="idx === 0 && !contribs.length">
          <span class="vr-kpi-label">변동 영역</span>
          <strong class="vr-kpi-value muted">0개</strong>
          <small class="vr-kpi-meta">5개 영역 점수 유지</small>
        </template>
        <template v-else>
          <span class="vr-kpi-label">기타 영역</span>
          <strong class="vr-kpi-value muted">유지</strong>
          <small class="vr-kpi-meta">추가 점수 변동 없음</small>
        </template>
      </div>

      <div class="vr-kpi-card vr-kpi-dark">
        <span class="vr-kpi-label">{{ isMulti ? "누적 가중합 변화" : "가중합 변화" }}</span>
        <strong class="vr-kpi-value" :class="'total-' + kpiTotal.tone">
          {{ kpiTotal.value }}
        </strong>
        <small class="vr-kpi-meta">{{ metaLine }}</small>
      </div>
    </div>

    <div v-if="review.input_changes?.length" class="vr-table-wrap">
      <table class="vr-table" :class="'cols-' + review.versions.length">
        <thead>
          <tr>
            <th>변경한 입력</th>
            <th v-for="(v, i) in review.versions" :key="v.version_no">
              <span class="vr-th-inner">
                <i
                  class="dot dot-sm"
                  :style="{
                    backgroundColor: legendItems[i]?.color,
                    borderColor: legendItems[i]?.stroke,
                  }"
                ></i>
                v{{ v.version_no }}
              </span>
            </th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="item in review.input_changes" :key="item.key">
            <td class="vr-col-label">{{ item.label }}</td>
            <td
              v-for="(val, i) in item.values"
              :key="i"
              :class="{ 'vr-col-first': i === 0 && !cellChanged(item.values, i) }"
              :style="cellStyle(item.values, i)"
            >
              <div class="vr-cell-inner">
                <span>{{ val }}</span>
                <em
                  v-if="!item.changed && i === item.values.length - 1"
                  class="vr-same-pill"
                >유지</em>
              </div>
            </td>
          </tr>
        </tbody>
      </table>
    </div>
    <p v-if="review.omitted_count > 0" class="vr-omit-note">
      {{ omitText }} · 최근 {{ review.versions.length }}개 버전의 점수 및 입력 변화를 표시했습니다.
    </p>

    <aside v-if="review.unchanged_note?.body" class="page-summary summary-blue">
      <strong>{{ review.unchanged_note.title || "아직 바뀌지 않은 부분" }}</strong>
      <p>
        {{ review.unchanged_note.body }}
      </p>
    </aside>
  </section>
</template>

<style scoped>
.vr-ch-bar {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  font-size: var(--text-body);
  color: #3d6cb9;
  margin-bottom: 10px;
}
.vr-meta {
  color: #6e7582;
  font-size: var(--text-meta);
  position: relative;
  top: 6px;
}
.vr-omit-pill {
  font-size: var(--text-meta);
  font-weight: 700;
  color: #1f3a66;
  background: #ffffff;
  border: 1px solid #c6d8f4;
  border-radius: 999px;
  padding: 3px 10px;
  position: relative;
  top: 6px;
}
.vr-omit-note {
  margin: 8px 2px 0 !important;
  font-size: var(--text-body);
  color: #6e7582;
}
.vr-headline {
  font-size: clamp(24px, 2.4vw, 28px) !important;
  line-height: 1.3;
  letter-spacing: -0.025em;
  color: #22252a;
  margin-bottom: 8px !important;
}
.vr-subcopy {
  color: #3a3f47;
  font-size: 15px;
  line-height: 1.6;
  margin: 0 0 20px !important;
}
.vr-card {
  background: #ffffff;
  border: 1px solid #e4e9f2;
  border-radius: 18px;
  padding: 20px 22px;
}
.vr-chart-head {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  margin-bottom: 12px;
}
.vr-chart-head strong {
  font-size: 15px;
  color: #22252a;
}
.vr-legend {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 14px;
  font-size: var(--text-meta);
  color: #3a3f47;
}
.vr-legend span {
  display: inline-flex;
  align-items: center;
  gap: 6px;
}
.vr-unit {
  color: #6e7582;
}
.dot {
  display: inline-block;
  width: 11px;
  height: 11px;
  border-radius: 999px;
  border: 1.6px solid transparent;
}
.dot-sm {
  width: 9px;
  height: 9px;
  border-width: 1.4px;
}
.vr-dumbbell {
  width: 100%;
  height: auto;
  display: block;
}
.vr-kpi-grid {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 14px;
  margin-top: 18px;
}
.vr-kpi-card {
  background: #ffffff;
  border: 1px solid #e4e9f2;
  border-radius: 18px;
  padding: 18px 20px;
  display: flex;
  flex-direction: column;
  gap: 5px;
  min-width: 0;
}
.vr-kpi-top {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
}
.vr-kpi-label {
  font-size: var(--text-body);
  font-weight: 700;
  color: #22252a;
}
.vr-chip {
  display: inline-block;
  border-radius: 999px;
  padding: 2px 9px;
  font-size: var(--text-badge);
  font-weight: 700;
  white-space: nowrap;
}
.chip-blue {
  background: #bcd3f7;
  color: #1f3a66;
}
.chip-green {
  background: #c8f6b8;
  color: #1e5429;
}
.chip-coral-soft {
  background: #ffe6dd;
  color: #a83a1c;
}
.chip-soft {
  background: #f4f7fc;
  color: #6e7582;
}
.vr-kpi-value {
  font-size: clamp(24px, 2.4vw, 32px);
  line-height: 1.15;
  color: #22252a;
  letter-spacing: -0.02em;
}
.vr-kpi-value.muted {
  color: #6e7582;
}
.vr-kpi-meta {
  font-size: var(--text-meta);
  color: #6e7582;
}
.vr-kpi-dark {
  background: #3e4249;
  border-color: #3e4249;
  color: #ffffff;
}
.vr-kpi-dark .vr-kpi-label {
  color: #ff9270;
}
.vr-kpi-dark .vr-kpi-value {
  color: #ffffff;
}
.vr-kpi-dark .vr-kpi-value.total-up {
  color: #c8f6b8;
}
.vr-kpi-dark .vr-kpi-value.total-down {
  color: #ff9270;
}
.vr-kpi-dark .vr-kpi-meta {
  color: #e5e7eb;
}
.vr-table-wrap {
  margin-top: 18px;
  border: 1px solid #e4e9f2;
  border-radius: 18px;
  overflow-x: auto;
  background: #ffffff;
}
.vr-table {
  width: 100%;
  border-collapse: collapse;
  font-size: var(--text-body);
  min-width: 460px;
}
.vr-table th {
  background: #f4f7fc;
  color: #6e7582;
  font-size: var(--text-meta);
  font-weight: 700;
  text-align: left;
  padding: 11px 14px;
  border-bottom: 1px solid #e4e9f2;
}
.vr-th-inner {
  display: inline-flex;
  align-items: center;
  gap: 6px;
}
.vr-table td {
  padding: 11px 14px;
  border-bottom: 1px solid #eef2f7;
  vertical-align: middle;
  color: #3a3f47;
}
.vr-table tbody tr:last-child td {
  border-bottom: none;
}
.vr-col-label {
  width: 18%;
  font-weight: 700;
  color: #22252a !important;
  white-space: nowrap;
}
.vr-col-first {
  color: #6e7582 !important;
}
.vr-cell-inner {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
}
.vr-same-pill {
  font-style: normal;
  font-size: var(--text-badge);
  font-weight: 700;
  color: #6e7582;
  background: #f4f7fc;
  border: 1px solid #e4e9f2;
  border-radius: 999px;
  padding: 2px 8px;
  flex: none;
}
@media (max-width: 720px) {
  .vr-kpi-grid {
    grid-template-columns: 1fr;
  }
  .vr-ch-bar {
    flex-direction: column;
    align-items: flex-start;
  }
}
</style>
