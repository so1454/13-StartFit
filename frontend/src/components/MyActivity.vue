<script setup>
import { ref, watch } from "vue";
import { api, apiError } from "../api/client";
import { reportDate } from "../data/report";
import { useAnalysisStore } from "../stores/analysis";
import ReportHistory from "./ReportHistory.vue";
import IdeaSkeleton from "./IdeaSkeleton.vue";

const labels = {
  ideas: "아이디어·분석 이력",
  posts: "작성한 글",
  shared: "공유한 요약",
};
const empty = {
  ideas: "아직 등록한 아이디어가 없어요.",
  posts: "아직 작성한 글이 없어요.",
  shared: "현재 공유 중인 요약이 없어요.",
};
const analysis = useAnalysisStore();
const section = ref("ideas");
const page = ref(1);
const rows = ref([]);
const next = ref(false);
const loading = ref(false);
const error = ref("");
const retry = ref(0);

function select(key) {
  if (section.value === key) return;
  section.value = key;
  page.value = 1;
}

watch(
  [section, page, retry],
  async ([key, number], _, onCleanup) => {
    const controller = new AbortController();
    onCleanup(() => controller.abort());
    const { signal } = controller;
    rows.value = [];
    loading.value = true;
    next.value = false;
    error.value = "";
    try {
      const { data } =
        key === "ideas"
          ? await api.get("/ideas/", { signal })
          : await api.get("/community/posts/", {
              signal,
              params: {
                mine: true,
                shared: key === "shared" || undefined,
                page: number,
              },
            });
      if (signal.aborted) return;
      rows.value = data.results ?? data;
      next.value = Boolean(data.next);
    } catch (e) {
      if (!signal.aborted) error.value = apiError(e);
    } finally {
      if (!signal.aborted) loading.value = false;
    }
  },
  { immediate: true },
);
</script>
<template>
  <section
    class="panel detail-panel activity"
    aria-labelledby="activity-heading"
  >
    <h2 id="activity-heading">내 활동</h2>
    <div class="filter-tabs" role="group" aria-label="내 활동 분류">
      <button
        v-for="(label, key) in labels"
        :key="key"
        :class="{ active: section === key }"
        :aria-pressed="section === key"
        @click="select(key)"
      >
        {{ label }}
      </button>
    </div>
    <IdeaSkeleton v-if="loading" label="내 활동을 불러오고 있어요" />
    <div v-else-if="error" role="alert">
      <p>{{ error }}</p>
      <button class="quiet-button" @click="retry++">다시 시도</button>
    </div>
    <p v-else-if="!rows.length" class="muted" role="status">
      {{ empty[section] }}
    </p>
    <template v-else-if="section === 'ideas'">
      <article v-for="idea in rows" :key="idea.id">
        <RouterLink :to="'/ideas/' + idea.id">
          <strong>{{ idea.title }}</strong>
          <span class="small muted"
            >v{{ idea.latest_version_no }} ·
            {{ reportDate(idea.updated_at) }} 수정</span
          >
        </RouterLink>
        <ReportHistory
          :idea-id="idea.id"
          :title="idea.title"
          :refresh-key="
            analysis.jobs
              .filter((job) => job.idea_id === idea.id)
              .map((job) => job.job_id + job.status)
              .join(',')
          "
        />
      </article>
    </template>
    <template v-else>
      <article v-for="post in rows" :key="post.id">
        <RouterLink :to="'/community/' + post.id">
          <strong>{{ post.title }}</strong>
          <span class="small muted"
            >{{ reportDate(post.created_at) }} 작성 · 댓글
            {{ post.comment_count }}개</span
          >
          <span v-if="section === 'shared'" class="summary">{{
            post.public_summary
          }}</span>
        </RouterLink>
      </article>
    </template>
    <nav
      v-if="!loading && (page > 1 || next)"
      aria-label="내 활동 페이지"
      class="form-actions"
    >
      <button class="quiet-button" :disabled="page === 1" @click="page--">
        이전
      </button>
      <span>{{ page }} 페이지</span>
      <button class="quiet-button" :disabled="!next" @click="page++">
        다음
      </button>
    </nav>
  </section>
</template>
<style scoped>
.activity {
  margin-top: 24px;
  overflow-wrap: anywhere;
}
.filter-tabs {
  flex-wrap: wrap;
  margin: 10px 0;
}
article {
  border-top: 1px solid var(--border);
  padding: 16px 0;
}
article > a {
  display: grid;
  gap: 6px;
  line-height: 1.6;
}
article > a:hover strong {
  color: var(--lavender);
}
.summary {
  white-space: pre-wrap;
}
</style>
