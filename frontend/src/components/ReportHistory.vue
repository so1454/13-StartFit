<script setup>
import { ref, watch } from "vue";
import { api, apiError } from "../api/client";
import { reportState, reportDate } from "../data/report";
import IdeaSkeleton from "./IdeaSkeleton.vue";

const props = defineProps({
  ideaId: Number,
  title: String,
  refreshKey: String,
});
const open = ref(false),
  rows = ref([]),
  loading = ref(false),
  error = ref("");
let ticket = 0;
async function load() {
  const token = ++ticket;
  if (!open.value) {
    rows.value = [];
    return;
  }
  loading.value = true;
  error.value = "";
  try {
    const { data } = await api.get("/ideas/" + props.ideaId + "/reports/");
    if (token === ticket) rows.value = data.results ?? data;
  } catch (e) {
    if (token === ticket) {
      if ([401, 403, 404].includes(e.response?.status)) rows.value = [];
      error.value = apiError(e);
    }
  } finally {
    if (token === ticket) loading.value = false;
  }
}
watch(() => [open.value, props.refreshKey], load);
</script>
<template>
  <div class="history">
    <button
      class="quiet-button"
      :aria-expanded="open"
      :aria-label="title + ' 평가 보고서 이력'"
      @click="open = !open"
    >
      평가 보고서 이력 {{ open ? "접기" : "보기" }}
    </button>
    <template v-if="open">
      <IdeaSkeleton
        v-if="loading && !rows.length"
        label="보고서 이력을 불러오고 있어요"
      />
      <p v-else-if="loading" role="status">보고서 이력을 갱신하고 있어요.</p>
      <p v-else-if="error" role="alert">
        {{ error }}
        <button class="quiet-button" @click="load">다시 시도</button>
      </p>
      <p v-else-if="!rows.length">
        아직 보고서가 없어요.
        <RouterLink :to="'/ideas/' + ideaId"
          >아이디어 상세에서 분석 시작하기</RouterLink
        >
      </p>
      <template v-if="rows.length">
        <RouterLink
          v-for="row in rows"
          :key="row.report_id"
          class="entry"
          :to="
            row.status === 'COMPLETED' && row.track_b_status === 'COMPLETED'
              ? '/reports/' + row.report_id
              : '/ideas/' + ideaId + '?version=' + row.version_no
          "
        >
          <span>v{{ row.version_no }} · {{ reportDate(row.created_at) }}</span>
          <span
            >{{ reportState(row) }} ·
            {{
              row.status === "COMPLETED" && row.track_b_status === "COMPLETED"
                ? "보고서 보기"
                : "상태 확인"
            }}</span
          >
        </RouterLink>
      </template>
    </template>
  </div>
</template>
<style scoped>
.history {
  margin-top: 12px;
  font-size: var(--text-body);
  line-height: 1.65;
  overflow-wrap: anywhere;
}
.history a {
  color: var(--lavender);
}
.entry {
  display: grid;
  gap: 3px;
  border-top: 1px solid var(--border);
  padding: 10px 0;
}
.entry span:first-child {
  color: var(--muted);
}
</style>
