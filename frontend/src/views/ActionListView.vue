<script setup>
import { computed, ref, watch } from "vue";
import { useRoute } from "vue-router";
import { api, apiError } from "../api/client";
import { usePreview } from "../composables/usePreview";
import { reportDate, reportState, riskNames } from "../data/report";
import PendingPanel from "../components/common/PendingPanel.vue";
import IdeaSkeleton from "../components/IdeaSkeleton.vue";
import ReportPrograms from "../components/ReportPrograms.vue";
import ProgramAnswers from "../components/ProgramAnswers.vue";
import ActionTasks from "../components/ActionTasks.vue";

const route = useRoute();
const { isPreview } = usePreview();
const report = ref(null),
  error = ref(""),
  saving = ref(false);
const path = computed(() => "/reports/" + route.params.id);
const riskOrder = computed(() =>
  [...(report.value?.risk_gaps || [])].sort(
    (a, b) => a.priority_rank - b.priority_rank,
  ),
);
const pending = computed(
  () =>
    report.value?.risk_assessments?.filter(
      (r) => r.status === "NEEDS_REVIEW",
    ) || [],
);
const severity = { HIGH: "높음", MEDIUM: "중간", LOW: "낮음" };
let ticket = 0;
async function load() {
  const token = ++ticket;
  error.value = "";
  report.value = null;
  saving.value = false;
  if (isPreview.value || route.name !== "actions") return;
  if (!/^[1-9]\d*$/.test(route.params.id)) {
    error.value = "보고서 번호를 확인해 주세요.";
    return;
  }
  try {
    const { data } = await api.get(path.value + "/");
    if (token === ticket) report.value = data;
  } catch (e) {
    if (token === ticket) error.value = apiError(e);
  }
}
watch(() => [route.params.id, isPreview.value], load, { immediate: true });
</script>
<template>
  <PendingPanel
    v-if="isPreview"
    title="맞춤 추천"
    description="내 아이디어를 분석한 뒤 보고서에서 추천과 과제를 확인할 수 있어요."
  />
  <section v-else class="container inner-page detail-page actions-page">
    <RouterLink class="back-link" :to="path">← 평가 보고서</RouterLink>
    <div v-if="error" role="alert" class="panel empty-state">
      <p>{{ error }}</p>
      <button class="button button-secondary" @click="load">다시 시도</button
      ><RouterLink to="/ideas" class="quiet-button">내 아이디어</RouterLink>
    </div>
    <IdeaSkeleton v-else-if="!report" label="맞춤 추천을 불러오고 있어요" />
    <template v-else>
      <div class="page-heading">
        <span class="eyebrow"
          >{{ report.idea_title }} · v{{ report.version_no }} ·
          {{ reportDate(report.created_at) }}</span
        >
        <h1>맞춤 추천</h1>
      </div>
      <div
        v-if="
          report.status !== 'COMPLETED' ||
          report.track_b_status !== 'COMPLETED' ||
          !report.result_available
        "
        class="panel empty-state"
        role="status"
      >
        <h2>
          {{
            report.status === "COMPLETED" &&
            report.track_b_status === "COMPLETED"
              ? "추천 결과 미확인"
              : reportState(report)
          }}
        </h2>
        <p>저장된 최종 추천을 확인할 수 없어요.</p>
        <RouterLink
          class="button button-secondary"
          :to="'/ideas/' + report.idea_id + '?version=' + report.version_no"
          >분석 상태 확인</RouterLink
        >
      </div>
      <template v-else>
        <section class="panel detail-panel">
          <h2>리스크 우선순위</h2>
          <p v-if="report.result_is_current === false" role="status">
            저장 당시의 결과예요. 현재 정보와 다를 수 있어요.
          </p>
          <p
            v-if="!report.risk_assessments?.length || report.risk_gaps == null"
          >
            진단 결과를 확인할 수 없어요.
          </p>
          <p v-else-if="!riskOrder.length">
            {{
              pending.length
                ? "판단을 보류한 항목이 있어요."
                : "확인한 범위에서 발견된 리스크가 없어요."
            }}
          </p>
          <dl v-if="riskOrder.length" class="detail-list">
            <div v-for="r in riskOrder" :key="r.risk_type">
              <dt>{{ r.priority_rank }}. {{ riskNames[r.risk_type] }}</dt>
              <dd>
                <span class="tag">{{ severity[r.severity] }}</span>
                {{ r.evidence_fact }}
              </dd>
            </div>
          </dl>
          <details v-for="r in pending" :key="r.risk_type">
            <summary>{{ riskNames[r.risk_type] }} · 판단 보류</summary>
            <p>{{ r.evidence_fact }}</p>
            <p v-if="r.missing_evidence?.length">
              추가 확인 · {{ r.missing_evidence.join(" · ") }}
            </p>
          </details>
        </section>
        <ReportPrograms
          :key="report.id"
          :report="report"
          :busy="saving"
          :initial-program="
            typeof route.query.program === 'string'
              ? route.query.program
              : undefined
          "
        >
          <template #answers="{ questions, program }">
            <ProgramAnswers
              :key="program.support_program_id"
              :questions="questions"
              :report="report"
              @busy="saving = $event"
            />
          </template>
        </ReportPrograms>
        <ActionTasks :key="'tasks-' + report.id" :report="report" />
        <p class="small muted">
          완료 표시만으로 지원사업 신청이 접수되지는 않아요. 공고의 최신 자격과
          마감 시각을 원문에서 확인해 주세요.
        </p>
        <nav>
          <RouterLink class="button button-primary" :to="path"
            >보고서 돌아가기</RouterLink
          ><RouterLink
            class="button button-secondary"
            :to="'/ideas/' + report.idea_id + '?version=' + report.version_no"
            >아이디어 보완하기</RouterLink
          >
        </nav>
      </template>
    </template>
  </section>
</template>
<style scoped>
.actions-page {
  line-height: 1.7;
  overflow-wrap: anywhere;
}
.actions-page :deep(.detail-panel) {
  padding-block: 22px;
}
.actions-page :deep(.detail-panel + .detail-panel),
nav {
  margin-top: 18px;
}
.actions-page :deep(p) {
  margin-block: 12px;
}
.actions-page :deep(summary),
.actions-page :deep(a:not(.button)) {
  color: var(--lavender);
  cursor: pointer;
}
.actions-page :deep(details) {
  margin-top: 10px;
}
.actions-page :deep(dd) {
  white-space: normal;
  min-width: 0;
}
nav {
  display: flex;
  gap: 12px;
  flex-wrap: wrap;
}
</style>
