<script setup>
import { computed, ref, watch } from "vue";
import { useRoute } from "vue-router";
import { api, apiError } from "../api/client";
import { usePreview } from "../composables/usePreview";
import { evidenceFields } from "../data/evidence";
import { interview } from "../data/interview";
import { stages } from "../data/profile";
import IdeaSkeleton from "../components/IdeaSkeleton.vue";
import AppIcon from "../components/common/AppIcon.vue";

const route = useRoute();
const { isPreview } = usePreview();
const path = computed(() => "/ideas/" + route.params.id);
const idea = ref(null),
  base = ref(null),
  target = ref(null),
  result = ref(null),
  busy = ref(false),
  error = ref("");
const versions = computed(() => idea.value?.versions || []);
import { riskNames } from "../data/report";
const productStages = interview.find(
  (f) => f.key === "preparation_stage",
).choices;
const severity = {
  NO_GAP_FOUND: "공백 없음",
  HIGH: "높음",
  MEDIUM: "중간",
  LOW: "낮음",
  NEEDS_REVIEW: "미확인",
};
const transition = {
  IMPROVED: "완화",
  WORSENED: "악화",
  RESOLVED: "해소",
  UNCHANGED: "유지",
  NEEDS_REVIEW: "판단 보류",
};
const riskReady = computed(
  () =>
    result.value.base_version.high_risk_count != null &&
    result.value.target_version.high_risk_count != null,
);
const names = (items) => items?.join(", ") || "없음";
function show(key, value) {
  if (value == null || value === "") return "미확인";
  if (key === "preparation_stage") return productStages[value] || "미확인";
  if (key === "has_funding_need")
    return value ? "지원 필요" : "현재 예산으로 가능";
  if (key === "has_mvp") return value ? "있음" : "없음";
  if (key === "applicant_context")
    return (
      [
        stages[value.startup_stage],
        value.business_region,
        value.founded_on,
        value.team_size && value.team_size + "명",
      ]
        .filter(Boolean)
        .join(" · ") || "미확인"
    );
  if (key === "supplemental_inputs") {
    const labels = {
      has_mvp: "MVP",
      has_funding_need: "자금 지원",
      "funding.currency": "통화",
      "funding.estimated_cost": "예상 비용",
      "funding.available_budget": "확보 예산",
    };
    const statuses = { NONE: "없음", UNKNOWN: "미확인", UNANSWERED: "미응답" };
    const lines = Object.entries(value.responses || {}).map(
      ([name, answer], idx) => {
        const field = evidenceFields.find((f) => f.key === name);
        const label = field?.label || labels[name] || "보완 답변 " + (idx + 1);
        const v = answer.value;
        const text =
          statuses[answer.answer_status] ??
          field?.choices?.[v] ??
          (typeof v === "boolean"
            ? (field?.choices?.[v ? "YES" : "NO"] ?? show(name, v))
            : typeof v === "number" && name.startsWith("funding.")
              ? v.toLocaleString("ko-KR") + "원"
              : typeof v === "string" && !/^[A-Z_]+$/.test(v)
                ? v
                : "응답함");
        return label + " · " + text;
      },
    );
    if (value.confirmed_fields?.length)
      lines.push("확인 항목 " + value.confirmed_fields.length + "개");
    return lines.join(" / ") || "미응답";
  }
  return value;
}
let ticket = 0;
async function load() {
  const active = ++ticket;
  idea.value = null;
  result.value = null;
  error.value = "";
  busy.value = false;
  if (route.name !== "idea-compare" || isPreview.value) return;
  busy.value = true;
  try {
    const { data } = await api.get(path.value + "/");
    if (ticket !== active) return;
    idea.value = data;
    const numbers = data.versions.map((v) => v.version_no);
    if (numbers.length < 2) return;
    target.value = numbers.includes(Number(route.query.target))
      ? Number(route.query.target)
      : data.latest_version_no;
    base.value =
      numbers.filter((n) => n < target.value).at(-1) ??
      numbers.find((n) => n !== target.value);
    await compare();
  } catch (e) {
    if (active === ticket) error.value = apiError(e);
  } finally {
    if (active === ticket) busy.value = false;
  }
}
async function compare() {
  if (base.value === target.value || isPreview.value) return;
  const active = ++ticket;
  busy.value = true;
  error.value = "";
  try {
    const { data } = await api.get(path.value + "/compare/", {
      params: { base: base.value, target: target.value },
      timeout: 60000,
    });
    if (active === ticket) result.value = data;
  } catch (e) {
    if (active === ticket) {
      if ([401, 403, 404].includes(e.response?.status)) {
        idea.value = null;
        result.value = null;
      }
      error.value = apiError(e);
    }
  } finally {
    if (active === ticket) busy.value = false;
  }
}
watch(() => [route.params.id, route.query.target, isPreview.value], load, {
  immediate: true,
});
</script>
<template>
  <section class="container inner-page detail-page">
    <RouterLink class="back-link" :to="path"
      ><AppIcon name="back" :size="16" />아이디어 상세</RouterLink
    >
    <div class="page-heading">
      <span class="eyebrow">VERSION · 비공개</span>
      <h1>버전 비교</h1>
      <p>{{ idea?.title }}</p>
    </div>
    <div v-if="isPreview" class="notice-panel">
      검수 모드에서는 실제 버전을 비교하지 않아요.
    </div>
    <div v-else-if="idea && versions.length < 2" class="notice-panel">
      상세 화면에서 새 버전을 만들면 두 버전을 비교할 수 있어요.
    </div>
    <form
      v-else-if="idea"
      class="panel detail-panel selectors"
      @submit.prevent="compare"
    >
      <label class="field"
        >기준 버전<select
          v-model="base"
          :disabled="busy"
          @change="
            result = null;
            error = '';
          "
        >
          <option v-for="v in versions" :key="v.id" :value="v.version_no">
            v{{ v.version_no }}
          </option>
        </select></label
      >
      <label class="field"
        >비교 버전<select
          v-model="target"
          :disabled="busy"
          @change="
            result = null;
            error = '';
          "
        >
          <option v-for="v in versions" :key="v.id" :value="v.version_no">
            v{{ v.version_no }}
          </option>
        </select></label
      >
      <button class="button button-primary" :disabled="busy || base === target">
        비교하기
      </button>
      <p v-if="base === target" class="field-hint">
        서로 다른 버전을 선택해 주세요.
      </p>
    </form>
    <IdeaSkeleton
      v-if="busy && !result"
      layout="comparison"
      :rows="5"
      label="버전 비교 결과를 불러오고 있어요"
    />
    <p v-else-if="busy" role="status" class="small muted">
      비교 결과를 갱신하고 있어요.
    </p>
    <div v-else-if="error" role="alert" class="notice-panel">
      {{ error }}
      <button class="quiet-button" @click="idea ? compare() : load()">
        다시 시도
      </button>
    </div>
    <template v-if="result">
      <div class="notice-panel" role="status">
        <div>
          <h2>v{{ base }} → v{{ target }}</h2>
          <p>{{ result.ai_diff_summary }}</p>
          <p>{{ result.next_focus }}</p>
        </div>
      </div>
      <div class="panel detail-panel results">
        <h2>입력 변경점</h2>
        <p v-if="!result.changed_fields.length">변경된 입력이 없어요.</p>
        <dl class="detail-list">
          <div v-for="change in result.changed_fields" :key="change.field">
            <dt>{{ change.label }}</dt>
            <dd>
              {{ show(change.field, change.before) }} →
              {{ show(change.field, change.after) }}
            </dd>
          </div>
        </dl>
      </div>
      <div
        v-if="result.comparison_available"
        class="panel detail-panel results"
      >
        <h2>평가 변화</h2>
        <dl class="detail-list">
          <div>
            <dt>종합 점수</dt>
            <dd v-if="result.score_delta != null">
              {{ result.base_version.overall_score }} →
              {{ result.target_version.overall_score }} ({{
                result.score_delta > 0 ? "+" : ""
              }}{{ result.score_delta }}점)
            </dd>
            <dd v-else>점수 미확인</dd>
          </div>
          <div>
            <dt>새 유사 기업</dt>
            <dd>{{ names(result.added_companies) }}</dd>
          </div>
          <div>
            <dt>제외된 유사 기업</dt>
            <dd>{{ names(result.removed_companies) }}</dd>
          </div>
          <template v-if="riskReady">
            <div v-for="row in result.risk_changes || []" :key="row.risk_type">
              <dt>{{ riskNames[row.risk_type] || row.risk_type }}</dt>
              <dd>
                {{ severity[row.before] }} → {{ severity[row.after] }} ({{
                  transition[row.change]
                }})
              </dd>
            </div>
            <div>
              <dt>고위험 항목</dt>
              <dd>
                {{ result.base_version.high_risk_count }}건 →
                {{ result.target_version.high_risk_count }}건
              </dd>
            </div>
            <div>
              <dt>해소된 고위험 항목</dt>
              <dd>
                {{ names(result.resolved_risks.map((r) => riskNames[r] || r)) }}
              </dd>
            </div>
            <div>
              <dt>비교 버전의 고위험 항목</dt>
              <dd>
                {{
                  names(result.remaining_risks.map((r) => riskNames[r] || r))
                }}
              </dd>
            </div>
          </template>
          <div v-else>
            <dt>리스크</dt>
            <dd>비교 자료가 부족해요.</dd>
          </div>
          <template v-if="result.recommendation_changes">
            <div
              v-for="(label, key) in {
                added: '추가된 추천',
                removed: '제외된 추천',
                updated: '변경된 추천',
              }"
              :key="key"
            >
              <dt>{{ label }}</dt>
              <dd>{{ names(result.recommendation_changes[key]) }}</dd>
            </div>
          </template>
          <div v-else>
            <dt>추천 과제</dt>
            <dd>비교 자료가 부족해요.</dd>
          </div>
        </dl>
      </div>
      <div class="form-actions">
        <RouterLink
          v-if="result.target_version.report_id"
          class="button button-primary"
          :to="{
            path,
            query: { version: target },
            state: { refreshVersion: target },
          }"
          >v{{ target }} 재분석</RouterLink
        >
        <RouterLink
          v-for="n in [base, target]"
          :key="n"
          :to="{ path, query: { version: n } }"
          class="button button-secondary"
          >v{{ n }} 상세·분석</RouterLink
        >
      </div>
    </template>
  </section>
</template>
<style scoped>
.selectors {
  display: flex;
  align-items: end;
  flex-wrap: wrap;
  gap: 16px;
  padding-block: 22px;
}
.selectors .field {
  flex: 1 1 110px;
  margin: 0;
}
.results {
  margin-top: 20px;
}
.results h2 {
  font-size: 17px;
  margin: 12px 0;
}
.detail-page {
  overflow-wrap: anywhere;
}
.form-actions {
  flex-wrap: wrap;
}
</style>
