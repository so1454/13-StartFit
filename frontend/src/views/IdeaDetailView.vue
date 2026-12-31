<script setup>
import { ref, computed, watch } from "vue";
import { useRoute, useRouter } from "vue-router";
import { useWorkspaceStore } from "../stores/workspace";
import { usePreview } from "../composables/usePreview";
import { api, apiError } from "../api/client";
import AppIcon from "../components/common/AppIcon.vue";
import IdeaSkeleton from "../components/IdeaSkeleton.vue";
import { copyVersionInput } from "../data/versionCopy";
import { interview } from "../data/interview";
import {
  useAnalysisStore,
  running,
  stages,
  stageLabel,
} from "../stores/analysis";
const analysis = useAnalysisStore();
const stageLabels = interview.find(
  (field) => field.key === "preparation_stage",
).choices;
const route = useRoute();
const router = useRouter();
const workspace = useWorkspaceStore();
const { isPreview } = usePreview();
const item = ref(null);
const versions = ref([]);
const latest = ref(null);
const selectedNumber = computed(() =>
  route.query.version == null
    ? latest.value?.version_no
    : Number(route.query.version),
);
const detailPath = computed(() => "/ideas/" + route.params.id);
const job = computed(() =>
  analysis.current(item.value?.id, item.value?.version_no),
);
const activeJob = computed(() => running(job.value));
const anyActive = computed(() =>
  analysis.jobs.some((j) => j.idea_id === item.value?.id && running(j)),
);
const canRefresh = computed(
  () =>
    job.value?.status !== "FAILED" &&
    ["TRACK_A_COMPLETED", "COMPLETED"].includes(
      item.value?.last_analysis_status,
    ),
);
watch(
  () => job.value?.status,
  (state, previous) => {
    if (
      (previous === "QUEUED" || previous === "RUNNING") &&
      (state === "FAILED" || state === "COMPLETED")
    )
      refreshPending.value = true;
  },
);
const error = ref("");
const loading = ref(true);
const title = ref("");
const renaming = ref(false);
const progress = ref("");
const issue = ref("");
const locked = computed(() =>
  Boolean(
    job.value ||
    item.value?.analysis_started_at ||
    item.value?.last_analysis_status,
  ),
);
const suggestions = computed(() => {
  const v = item.value;
  const confirmed = v.supplemental_inputs?.confirmed_fields || [];
  return (v.missing_fields || []).filter(
    (f) =>
      !confirmed.includes(f.field) &&
      !v.supplemental_inputs?.responses?.[f.field],
  );
});
const heading = computed(
  () =>
    ({
      TRACK_A_COMPLETED: "시장·기업 분석 완료 · 전체 보고서 준비 전",
      COMPLETED: "전체 보고서 완료",
      FAILED: "분석을 완료하지 못했어요",
      PENDING: "분석을 진행하고 있어요",
    })[item.value?.last_analysis_status] ||
    (locked.value
      ? "분석을 시작했지만 완료된 결과가 없어요"
      : "아직 실제 평가는 실행되지 않았어요"),
);
let ticket = 0;
function apply(data) {
  versions.value = data.versions;
  latest.value = data.versions.find(
    (v) => v.version_no === data.latest_version_no,
  );
  const selected = data.versions.find(
    (v) => v.version_no === selectedNumber.value,
  );
  if (!selected) {
    error.value = "선택한 버전이 없어요. 아이디어 목록에서 다시 확인해 주세요.";
    return;
  }
  item.value = { ...selected, id: data.id, title: data.title };
  if (!renaming.value) title.value = data.title;
}
const refreshPending = ref(false);
const refreshing = ref(false);
watch([refreshPending, progress, renaming], () => {
  if (refreshPending.value && !progress.value && !renaming.value) load(true);
});
const refreshError = ref("");
async function load(refresh = false) {
  const active = ++ticket;
  if (route.name !== "idea-detail") return;
  const id = route.params.id;
  error.value = "";
  refreshError.value = "";
  issue.value = "";
  refreshPending.value = false;
  refreshing.value = refresh && !!item.value;
  loading.value = !refreshing.value;
  if (!refreshing.value) {
    progress.value = "";
    renaming.value = false;
    item.value = null;
  }
  try {
    if (isPreview.value)
      item.value = workspace.ideas.find((idea) => idea.id === id);
    else {
      const { data } = await api.get("/ideas/" + id + "/");
      if (active !== ticket) return;
      apply(data);
      if (!item.value) return;
      if (history.state?.refreshVersion === item.value.version_no) {
        history.replaceState({ ...history.state, refreshVersion: null }, "");
        if (canRefresh.value) runAnalysis();
      } else if (history.state?.startAnalysis) {
        history.replaceState({ ...history.state, startAnalysis: false }, "");
        if (!locked.value) runAnalysis();
      }
    }
  } catch (e) {
    if (active === ticket) {
      if (refreshing.value && ![401, 403, 404].includes(e.response?.status))
        refreshError.value = apiError(e);
      else {
        item.value = null;
        error.value = apiError(e);
      }
    }
  } finally {
    if (active === ticket) {
      refreshing.value = false;
      loading.value = false;
    }
  }
}
watch(
  () => [route.params.id, route.query.version, isPreview.value],
  () => load(),
  {
    immediate: true,
  },
);
async function manage(remove = false) {
  if (progress.value) return;
  const active = ticket;
  const url = "/ideas/" + item.value.id + "/";
  issue.value = "";
  if (
    remove &&
    !confirm(
      "‘" +
        item.value.title +
        "’의 모든 버전과 연결된 보고서를 삭제할까요? 복구할 수 없어요.",
    )
  )
    return;
  progress.value = remove ? "삭제 중…" : "저장 중…";
  try {
    if (remove) {
      await api.delete(url);
      if (active === ticket) await router.replace("/ideas");
    } else {
      const { data } = await api.patch(url, {
        title: title.value.trim(),
        revision: latest.value.revision,
      });
      if (active === ticket) {
        apply(data);
        renaming.value = false;
      }
    }
  } catch (e) {
    if (active === ticket)
      issue.value =
        e.response?.status === 409
          ? e.response.data.error.message
          : apiError(e);
  } finally {
    if (active === ticket) progress.value = "";
  }
}
async function copyVersion() {
  const v = item.value;
  if (
    progress.value ||
    !confirm(
      "v" +
        v.version_no +
        "의 답변과 대화를 새 버전으로 저장할까요? 기존 버전과 보고서는 유지돼요.",
    )
  )
    return;
  const active = ticket;
  progress.value = "새 버전을 저장하고 있어요…";
  issue.value = "";
  try {
    const { data } = await api.post(
      detailPath.value + "/versions/",
      copyVersionInput(v),
    );
    if (active === ticket)
      await router.push({
        path: detailPath.value + "/edit",
        query: { version: data.version_no },
        state: { copiedFrom: v.version_no },
      });
  } catch (e) {
    if (active === ticket)
      issue.value =
        e.response?.data?.error?.message && e.response.status === 409
          ? e.response.data.error.message
          : apiError(e);
  } finally {
    if (active === ticket) progress.value = "";
  }
}
async function deleteVersion() {
  const v = item.value;
  if (
    progress.value ||
    !confirm(
      "v" +
        v.version_no +
        "와 연결된 보고서·추천·실행 과제를 삭제할까요? 복구할 수 없어요.",
    )
  )
    return;
  const active = ticket;
  const url = detailPath.value + "/";
  progress.value = "버전을 삭제하고 있어요…";
  issue.value = "";
  try {
    if (versions.value.length === 1) {
      if (
        !confirm(
          "마지막 버전이에요. ‘" +
            v.title +
            "’ 아이디어와 모든 보고서까지 삭제할까요?",
        )
      )
        return;
      await api.delete(url, {
        params: {
          expected_last_version_no: v.version_no,
          revision: v.revision,
        },
      });
      if (active === ticket) await router.replace("/ideas");
    } else {
      await api.delete(url + "versions/" + v.version_no + "/", {
        params: { revision: v.revision },
      });
      if (active !== ticket) return;
      if (route.query.version != null) await router.replace(detailPath.value);
      else await load();
    }
  } catch (e) {
    if (active === ticket)
      issue.value = e.response?.data?.error?.message || apiError(e);
  } finally {
    if (active === ticket) progress.value = "";
  }
}
async function runAnalysis() {
  if (progress.value || activeJob.value || isPreview.value) return;
  const active = ticket;
  const v = item.value;
  const url = "/ideas/" + v.id + "/";
  const params = { version_no: v.version_no, revision: v.revision };
  const refresh = canRefresh.value;
  if (
    refresh &&
    !confirm(
      "v" +
        v.version_no +
        "의 입력 그대로 다시 분석할까요? 기존 보고서는 이력에 남아요.",
    )
  )
    return;
  issue.value = "";
  try {
    progress.value = "분석을 요청하고 있어요…";
    const data = await analysis.start(url + "analyze/", {
      ...params,
      force_refresh: refresh,
    });
    if (active !== ticket || !data || running(data)) return;
    v.last_analysis_status = data.status;
    if (data.status === "COMPLETED") v.latest_report_id = data.report_id;
  } catch (e) {
    if (active !== ticket) return;
    issue.value =
      "입력은 저장됐어요. " + (e.response?.data?.error?.message || apiError(e));
    try {
      const { data } = await api.get(url);
      if (active === ticket) apply(data);
    } catch {
      if (active === ticket) error.value = "저장 상태를 다시 확인해 주세요.";
    }
  } finally {
    if (active === ticket) progress.value = "";
  }
}
function answer(value) {
  return value === true ? "있어요" : value === false ? "없어요" : "미확인";
}
</script>
<template>
  <section class="container inner-page detail-page">
    <RouterLink to="/ideas" class="back-link"
      ><AppIcon name="back" :size="16" />내 아이디어</RouterLink
    >
    <p v-if="refreshing" role="status" class="small muted">
      분석 상태를 갱신하고 있어요.
    </p>
    <p v-if="refreshError" role="alert">
      {{ refreshError }}
      <button
        class="quiet-button"
        :disabled="!!progress || renaming"
        @click="load(true)"
      >
        다시 시도
      </button>
    </p>
    <IdeaSkeleton v-if="loading" />
    <div v-else-if="!item || error" class="panel empty-state" role="alert">
      <h1>아이디어를 불러오지 못했어요</h1>
      <p>
        {{
          error || "화면 검수에서 입력한 아이디어는 새로고침하면 초기화돼요."
        }}
      </p>
      <button v-if="!isPreview" class="quiet-button" @click="load()">
        다시 시도
      </button>
      <RouterLink to="/ideas" class="button button-secondary"
        >목록으로</RouterLink
      >
    </div>
    <template v-else
      ><div class="page-heading heading-row">
        <div>
          <span class="eyebrow">MY IDEA · 비공개</span>
          <form v-if="renaming" class="tools" @submit.prevent="manage()">
            <input
              aria-label="아이디어 이름"
              v-model="title"
              maxlength="150"
              required
            />
            <button
              class="button button-primary"
              :disabled="!!progress || !title.trim()"
            >
              저장
            </button>
            <button
              type="button"
              class="quiet-button"
              @click="renaming = false"
            >
              취소
            </button>
          </form>
          <h1 v-else>{{ item.title }}</h1>
          <p>입력한 내용을 확인하고 필요한 부분을 수정해보세요.</p>
        </div>
        <RouterLink
          v-if="isPreview || (!locked && !progress && !renaming)"
          :to="{
            path: detailPath + '/edit',
            query: isPreview ? {} : { version: item.version_no },
          }"
          class="button button-secondary"
          >내용 수정</RouterLink
        >
      </div>
      <div v-if="!isPreview" class="tools" :inert="refreshing">
        <select
          aria-label="아이디어 버전"
          class="version-picker"
          :disabled="!!progress || renaming"
          :value="item.version_no"
          @change="
            router.push({
              path: detailPath,
              query: { version: $event.target.value },
            })
          "
        >
          <option v-for="v in versions" :key="v.id" :value="v.version_no">
            v{{ v.version_no
            }}{{ v.version_no === latest.version_no ? " · 최신" : "" }}
          </option>
        </select>
        <button
          class="button button-secondary"
          :disabled="!!progress || renaming"
          @click="copyVersion"
        >
          새 버전
        </button>
        <RouterLink
          v-if="versions.length > 1 && !progress"
          class="quiet-link"
          :to="{
            path: detailPath + '/compare',
            query: { target: item.version_no },
          }"
          >버전 비교</RouterLink
        >
        <button
          class="quiet-button"
          :disabled="!!progress || renaming || activeJob"
          @click="deleteVersion"
        >
          버전 삭제
        </button>
        <button
          v-if="!renaming"
          class="quiet-button"
          :disabled="!!progress || anyActive"
          @click="
            title = item.title;
            renaming = true;
          "
        >
          제목 수정
        </button>
        <button
          class="quiet-button"
          :disabled="!!progress || anyActive"
          @click="versions.length === 1 ? deleteVersion() : manage(true)"
        >
          아이디어 삭제
        </button>
        <button
          v-if="
            !renaming && !activeJob && item.last_analysis_status !== 'PENDING'
          "
          class="button button-primary"
          :disabled="!!progress"
          @click="runAnalysis"
        >
          {{
            canRefresh
              ? "재분석"
              : locked || issue
                ? "다시 분석하기"
                : "분석 시작"
          }}
        </button>
        <RouterLink
          v-if="item.latest_report_id"
          class="button button-secondary"
          :to="'/reports/' + item.latest_report_id"
          >보고서 보기</RouterLink
        >
      </div>
      <p v-if="issue" role="alert" class="form-error">
        {{ issue }}
        <button
          class="quiet-button"
          :disabled="!!progress || renaming"
          @click="load(true)"
        >
          최신본 확인
        </button>
      </p>
      <p v-if="progress" role="status">{{ progress }}</p>
      <p v-if="analysis.stale" role="status" class="small muted">
        분석 상태를 다시 확인하고 있어요.
      </p>
      <section v-if="activeJob" class="panel detail-panel">
        <strong role="status"
          >v{{ item.version_no }} · {{ stageLabel(job) }}</strong
        >
        <p class="small muted">다른 화면을 이용해도 분석은 계속돼요.</p>
        <ol class="job-stages">
          <li
            v-for="(label, key, i) in stages"
            :key="key"
            :class="{ now: key === job.stage }"
          >
            {{
              job.status === "QUEUED"
                ? "○"
                : i < Object.keys(stages).indexOf(job.stage)
                  ? "✓"
                  : key === job.stage
                    ? "●"
                    : "○"
            }}
            {{ label }}
          </li>
        </ol>
      </section>
      <p v-else-if="job?.status === 'FAILED'" class="form-error" role="alert">
        {{ stages[job.stage] }} 단계에서 분석이 중단됐어요. 같은 버전으로 다시
        시도해주세요.
      </p>
      <div class="panel detail-panel">
        <dl class="detail-list">
          <div>
            <dt>아이디어 설명</dt>
            <dd>{{ item.solution_summary }}</dd>
          </div>
          <div>
            <dt>해결하려는 문제</dt>
            <dd>{{ item.problem_statement }}</dd>
          </div>
          <div>
            <dt>목표 고객</dt>
            <dd>{{ item.target_customer }}</dd>
          </div>
          <div>
            <dt>핵심 기능·기술</dt>
            <dd>{{ item.core_technology || "미확인" }}</dd>
          </div>
          <div>
            <dt>수익모델</dt>
            <dd>{{ item.revenue_model || "미확인" }}</dd>
          </div>
          <div v-if="item.preparation_stage">
            <dt>제품 준비 단계</dt>
            <dd>{{ stageLabels[item.preparation_stage] || "미확인" }}</dd>
          </div>
          <div>
            <dt>MVP</dt>
            <dd>{{ answer(item.has_mvp) }}</dd>
          </div>
          <div>
            <dt>자금 지원 필요 여부</dt>
            <dd>
              {{
                item.has_funding_need === true
                  ? "지원 필요"
                  : item.has_funding_need === false
                    ? "현재 예산으로 진행 가능 (사용자 응답)"
                    : "미확인"
              }}
            </dd>
          </div>
        </dl>
      </div>
      <div class="notice-panel">
        <AppIcon name="chart" :size="22" />
        <div>
          <h2>
            {{
              progress ||
              (activeJob
                ? stageLabel(job)
                : job?.status === "FAILED"
                  ? "분석 실패"
                  : heading)
            }}
          </h2>
          <p v-if="locked">
            분석을 시작한 본문은 보존돼요. 답변을 바꾸려면 새 버전이 필요해요.
          </p>
          <template v-if="!progress && suggestions.length"
            ><p v-for="field in suggestions" :key="field.field">
              {{ field.question }}
            </p></template
          >
          <p v-if="!locked && !progress">
            {{
              isPreview
                ? "검수용으로만 저장했어요. 새로고침하면 사라져요."
                : "아이디어를 비공개로 저장했어요. 평가 점수와 보고서는 분석을 실행한 후 확인할 수 있어요."
            }}
          </p>
        </div>
      </div></template
    >
  </section>
</template>
<style scoped>
.version-picker {
  width: auto;
  max-width: 100%;
}
.tools {
  display: flex;
  gap: 14px;
  align-items: center;
  flex-wrap: wrap;
  margin-bottom: 16px;
}
h1 {
  overflow-wrap: anywhere;
}
</style>
<style scoped>
.job-stages {
  list-style: none;
  line-height: 1.9;
  color: var(--muted);
  margin-top: 12px;
  padding: 0;
  font-size: var(--text-body);
}
.job-stages .now {
  color: var(--lavender);
  font-weight: 600;
}
</style>
