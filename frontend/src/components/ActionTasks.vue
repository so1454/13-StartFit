<script setup>
import { computed, reactive } from "vue";
import { api, apiError } from "../api/client";
import { reportDate, riskNames } from "../data/report";
import ReportSource from "./ReportSource.vue";
const props = defineProps({ report: Object });
const busy = reactive(new Set()),
  errors = reactive({});
const tasks = computed(() =>
  [...(props.report.recommendations || [])].sort(
    (a, b) => a.priority_rank - b.priority_rank,
  ),
);
const completed = computed(
  () => tasks.value.filter((t) => t.is_completed).length,
);
const byKey = computed(() => new Map(tasks.value.map((t) => [t.task_key, t])));
const coverageLabels = {
  NOT_REQUESTED: "특허 검색을 실행하지 않았어요.",
  UNAVAILABLE: "특허 조회에 실패해 결과를 확인할 수 없어요.",
  PARTIAL: "일부 특허 자료만 확인할 수 있어요.",
  COMPLETE: "수집한 특허 후보 범위에서 검토했어요.",
};
const coverage = computed(() => props.report.patent_review_summary);
async function toggle(task) {
  if (busy.has(task.id)) return;
  busy.add(task.id);
  delete errors[task.id];
  try {
    const { data } = await api.patch("/recommendations/" + task.id + "/", {
      is_completed: !task.is_completed,
    });
    task.is_completed = data.is_completed;
    task.completed_at = data.completed_at;
  } catch (e) {
    errors[task.id] = apiError(e);
  } finally {
    busy.delete(task.id);
  }
}
</script>
<template>
  <section class="panel detail-panel">
    <h2>실행 과제</h2>
    <p v-if="report.recommendations == null">과제 목록을 확인할 수 없어요.</p>
    <p v-else-if="!tasks.length">추천된 실행 과제가 없어요.</p>
    <p v-else role="status">
      {{ tasks.length }}개 중 {{ completed }}개 완료 · 이 보고서에만 기록돼요.
    </p>
    <article v-for="t in tasks" :key="t.id" :id="'task-' + t.id">
      <div class="idea-card-top">
        <span class="tag">우선순위 {{ t.priority_rank }}</span>
        <span v-if="t.is_completed" class="small">
          완료 · {{ reportDate(t.completed_at) }}
        </span>
      </div>
      <h3>{{ t.title }}</h3>
      <p class="small muted" v-if="t.related_risk_types?.length">
        {{ t.related_risk_types.map((code) => riskNames[code]).join(" · ") }}
      </p>
      <p>{{ t.description }}</p>
      <p v-if="t.match_reason">추천 이유 · {{ t.match_reason }}</p>
      <p v-if="t.official_deadline">
        저장 당시 마감일 · {{ t.official_deadline }} {{ t.deadline_note }}
      </p>
      <p v-for="key in t.prerequisites" :key="key">
        선행 과제 · {{ byKey.get(key)?.title || "과제 확인 필요" }}
        {{ byKey.get(key)?.is_completed ? "(완료)" : "" }}
      </p>
      <details v-if="t.patent_snapshot">
        <summary>
          {{
            t.patent_review_status === "CONFIRMED_RELATED"
              ? "관련 기능 확인"
              : "관련성 미확인"
          }}
          · {{ t.patent_snapshot.title }}
        </summary>
        <p>
          출원번호 {{ t.patent_snapshot.application_no }} ·
          {{ t.patent_snapshot.application_date || "출원일 미확인" }} ·
          {{ t.patent_snapshot.applicant_name || "출원인 미확인" }}
        </p>
        <p>{{ t.patent_snapshot.abstract || "초록 미확인" }}</p>
        <p v-if="t.patent_review?.evidence_quote">
          검토한 구절 · {{ t.patent_review.evidence_quote }}
        </p>
        <ReportSource :source="t.patent_snapshot.source" />
      </details>
      <details v-if="t.completion_conditions?.length">
        <summary>완료 기준</summary>
        <ul>
          <li v-for="condition in t.completion_conditions" :key="condition">
            {{ condition }}
          </li>
        </ul>
      </details>
      <p v-if="errors[t.id]" role="alert" class="form-error">
        {{ errors[t.id] }}
      </p>
      <button
        type="button"
        class="button button-secondary"
        :aria-label="
          t.title + ' ' + (t.is_completed ? '완료 취소' : '완료 표시')
        "
        :disabled="busy.has(t.id) || t.is_active === false"
        @click="toggle(t)"
      >
        {{
          busy.has(t.id)
            ? "저장 중…"
            : t.is_completed
              ? "완료 취소"
              : "완료 표시"
        }}
      </button>
    </article>
  </section>
  <section class="panel detail-panel">
    <h2>선행 기술 검토 범위</h2>
    <p>
      {{
        coverageLabels[coverage?.source_coverage_status] ||
        "특허 조회 상태를 확인할 수 없어요."
      }}
    </p>
    <p v-if="coverage?.delivered_unique_count">
      후보 {{ coverage.delivered_unique_count }}건 중
      {{ coverage.reviewed_unique_count }}건 검토
      <span v-if="coverage.reviewed_unique_count">
        · 관련 {{ coverage.related_unique_count }}건</span
      >
    </p>
    <p v-if="coverage?.deferred_task_count">
      과제 선정을 보류한 후보 {{ coverage.deferred_task_count }}건
    </p>
    <p
      v-if="
        coverage?.source_coverage_status === 'COMPLETE' &&
        coverage.task_count === 0
      "
    >
      이번 검토에서 선정된 특허 과제가 없어요.
    </p>
    <p class="small muted">
      원문과 핵심 기능을 대조하는 참고 자료예요. 특허 침해 여부는 판단하지
      않아요.
    </p>
  </section>
</template>
<style scoped>
article {
  padding: 20px 0;
  border-top: 1px solid var(--border);
}
h3,
details,
button {
  margin-top: 12px;
}
ul {
  padding-left: 20px;
}
</style>
