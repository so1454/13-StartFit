<script setup>
import { ref, computed, watch } from "vue";
import { useRoute } from "vue-router";
import { api, apiError } from "../api/client";
import { usePreview } from "../composables/usePreview";
import { reportCompanies } from "../data/companies";
import { reportState } from "../data/report";
import IdeaSkeleton from "./IdeaSkeleton.vue";
import PendingPanel from "./common/PendingPanel.vue";

const route = useRoute();
const { isPreview } = usePreview();
const report = ref(null),
  error = ref("");
const path = computed(() => "/reports/" + route.params.id);
const rows = computed(() =>
  report.value ? reportCompanies(report.value) : [],
);
const detail = computed(() => route.name === "company-detail");
const company = computed(() =>
  rows.value.find((c) => String(c.company_id) === route.params.companyId),
);
let request = 0;
async function load() {
  const ticket = ++request;
  report.value = null;
  error.value = "";
  if (isPreview.value || !["companies", "company-detail"].includes(route.name))
    return;
  if (!/^[1-9]\d*$/.test(route.params.id)) {
    error.value = "보고서 번호를 확인해 주세요.";
    return;
  }
  try {
    // The report endpoint includes the source map, search status and saved comparisons together.
    const { data } = await api.get(path.value + "/");
    if (ticket === request) report.value = data;
  } catch (e) {
    if (ticket === request) error.value = apiError(e);
  }
}
watch(() => [route.params.id, isPreview.value], load, { immediate: true });
</script>
<template>
  <PendingPanel
    v-if="isPreview"
    :title="detail ? '기업 상세' : '유사 기업'"
    description="내 아이디어를 분석하면 보고서에서 비교 결과를 확인할 수 있어요."
  />
  <section v-else class="container inner-page detail-page companies">
    <RouterLink class="back-link" :to="detail ? path + '/companies' : path"
      >← {{ detail ? "유사 기업 목록" : "평가 보고서" }}</RouterLink
    >
    <div v-if="error" class="panel empty-state" role="alert">
      <p>{{ error }}</p>
      <button class="button button-secondary" @click="load">다시 시도</button>
      <RouterLink to="/ideas" class="quiet-button">내 아이디어</RouterLink>
    </div>
    <IdeaSkeleton
      v-else-if="!report"
      :layout="detail ? 'detail' : 'companies'"
      label="기업 비교 자료를 불러오고 있어요"
    />
    <div
      v-else-if="
        report.status !== 'COMPLETED' || report.track_b_status !== 'COMPLETED'
      "
      class="panel empty-state"
      role="status"
    >
      <h2>{{ reportState(report) }}</h2>
      <p>최종 보고서가 준비되면 기업 비교를 확인할 수 있어요.</p>
      <RouterLink
        class="button button-secondary"
        :to="'/ideas/' + report.idea_id + '?version=' + report.version_no"
        >분석 상태 확인</RouterLink
      >
    </div>
    <div v-else-if="detail && !company" class="panel empty-state" role="alert">
      <h2>이 보고서에 포함되지 않은 기업이에요.</h2>
      <RouterLink class="button button-secondary" :to="path + '/companies'"
        >목록에서 기업 선택</RouterLink
      >
    </div>
    <slot
      v-else
      :report="report"
      :rows="rows"
      :company="company"
      :path="path"
    />
  </section>
</template>
<style scoped>
.companies {
  overflow-wrap: anywhere;
  line-height: 1.7;
}
.companies :deep(.detail-panel) {
  padding-block: 22px;
}
.companies :deep(.detail-panel + .detail-panel),
.companies :deep(nav) {
  margin-top: 18px;
}
.companies :deep(.detail-panel p) {
  margin: 10px 0;
}
.companies :deep(dd) {
  min-width: 0;
  white-space: normal;
}
.companies :deep(summary),
.companies :deep(a:not(.button)) {
  color: var(--lavender);
  cursor: pointer;
}
.companies :deep(nav) {
  display: flex;
  flex-wrap: wrap;
  gap: 12px;
}
.companies :deep(.tag) {
  display: inline-block;
}
</style>
