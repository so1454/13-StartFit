<script setup>
import { ref, watch } from "vue";
import { useWorkspaceStore } from "../stores/workspace";
import { usePreview } from "../composables/usePreview";
import { api, apiError } from "../api/client";
import AppIcon from "../components/common/AppIcon.vue";
import IdeaSkeleton from "../components/IdeaSkeleton.vue";
import ReportHistory from "../components/ReportHistory.vue";
import {
  useAnalysisStore,
  running,
  stages,
  stageLabel,
} from "../stores/analysis";
const analysis = useAnalysisStore();
const jobsFor = (id) => analysis.jobs.filter((j) => j.idea_id === id);
const target = (item) => {
  const candidates = jobsFor(item.id);
  const job =
    candidates.find(running) ||
    (candidates[0]?.status === "FAILED" ? candidates[0] : null);
  return "/ideas/" + item.id + (job ? "?version=" + job.version_no : "");
};
const workspace = useWorkspaceStore();
const { isPreview } = usePreview();
const items = ref([]);
const loading = ref(false);
const loaded = ref(false);
const error = ref("");
let ticket = 0;
async function load() {
  const active = ++ticket;
  error.value = "";
  loading.value = false;
  if (isPreview.value) {
    items.value = workspace.ideas;
    return;
  }
  loading.value = true;
  try {
    const { data } = await api.get("/ideas/");
    if (active === ticket) {
      items.value = data.results ?? data;
      loaded.value = true;
    }
  } catch (e) {
    if (active === ticket) {
      if ([401, 403].includes(e.response?.status)) items.value = [];
      error.value = apiError(e);
    }
  } finally {
    if (active === ticket) loading.value = false;
  }
}
watch(
  isPreview,
  () => {
    items.value = [];
    loaded.value = false;
    load();
  },
  { immediate: true },
);
watch(
  () => analysis.jobs,
  (jobs, previous) => {
    if (
      !isPreview.value &&
      jobs.some(
        (j) =>
          !running(j) &&
          previous.some((old) => old.job_id === j.job_id && running(old)),
      )
    )
      load();
  },
);
</script>
<template>
  <section class="container inner-page">
    <div class="page-heading heading-row">
      <div>
        <span class="eyebrow">MY IDEAS</span>
        <h1>내 아이디어와 평가</h1>
        <p>입력한 아이디어와 평가 이력을 한곳에서 확인해요.</p>
      </div>
      <RouterLink
        to="/ideas/new"
        class="button button-primary"
        @click="workspace.startDraft()"
        ><AppIcon name="plus" :size="17" />새 아이디어</RouterLink
      >
    </div>
    <p v-if="analysis.stale" role="status" class="small muted">
      분석 상태를 다시 확인하고 있어요.
    </p>
    <IdeaSkeleton
      v-if="loading && !loaded"
      layout="ideas"
      label="아이디어 목록을 불러오고 있어요"
    />
    <p v-else-if="loading" class="small muted" role="status">
      목록을 갱신하고 있어요.
    </p>
    <div v-else-if="error" class="panel empty-state" role="alert">
      <p>{{ error }}</p>
      <button
        class="button button-secondary"
        @click="
          error = '';
          load();
        "
      >
        다시 시도
      </button>
    </div>
    <div v-if="!items.length && !loading && !error" class="panel empty-state">
      <span class="icon-tile"><AppIcon name="idea" :size="29" /></span>
      <h2>첫 아이디어를 남겨보세요</h2>
      <p>어떤 고객의 어떤 문제를 해결하는지부터 시작해요.</p>
      <RouterLink
        to="/ideas/new"
        class="button button-primary"
        @click="workspace.startDraft()"
        >아이디어 입력<AppIcon :size="17"
      /></RouterLink>
    </div>
    <div v-else-if="items.length" class="idea-grid">
      <article v-for="item in items" :key="item.id" class="panel idea-card">
        <div class="idea-card-top">
          <span class="icon-tile"><AppIcon name="idea" :size="25" /></span
          ><span class="tag">{{
            item.preview ? "검수용 입력" : "등록한 아이디어"
          }}</span>
        </div>
        <h2>
          <RouterLink class="idea-link" :to="target(item)">{{
            item.title
          }}</RouterLink>
        </h2>
        <p>
          {{ item.solution_summary || item.current_version?.solution_summary }}
        </p>
        <div
          v-for="job in jobsFor(item.id).filter(running)"
          :key="job.job_id"
          class="small job-stage"
        >
          v{{ job.version_no }} · {{ stageLabel(job) }}
          <progress
            :value="
              job.status === 'QUEUED'
                ? 0
                : Object.keys(stages).indexOf(job.stage)
            "
            :max="Object.keys(stages).length"
            aria-label="완료한 분석 단계"
          ></progress>
        </div>
        <div
          v-if="!jobsFor(item.id).some(running) && jobsFor(item.id).length"
          class="small job-stage"
        >
          v{{ jobsFor(item.id)[0].version_no }} ·
          {{
            jobsFor(item.id)[0].status === "FAILED"
              ? "분석 실패 · 다시 시도 가능"
              : "분석 완료"
          }}
        </div>
        <div class="idea-card-bottom">
          <span>{{
            item.preview ? "서버에 저장되지 않음" : "비공개"
          }}</span><AppIcon :size="18" />
        </div>
        <ReportHistory
          v-if="!isPreview"
          :idea-id="item.id"
          :title="item.title"
          :refresh-key="
            jobsFor(item.id)
              .map((j) => j.job_id + j.status)
              .join(',')
          "
        />
      </article>
    </div>
  </section>
</template>
<style scoped>
.idea-card {
  position: relative;
  align-self: start;
}
.idea-link::after {
  content: "";
  position: absolute;
  inset: 0;
}
.history {
  position: relative;
}
.job-stage {
  margin-top: 12px;
  color: var(--lavender);
}
progress {
  display: block;
  width: 100%;
  height: 6px;
  margin-top: 8px;
  accent-color: var(--purple);
}
</style>
