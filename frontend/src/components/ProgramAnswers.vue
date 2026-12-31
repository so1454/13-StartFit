<script setup>
import { computed, ref, reactive, onBeforeUnmount } from "vue";
import { useRouter } from "vue-router";
import { api, apiError } from "../api/client";
import { copyVersionInput, applyProgramAnswers } from "../data/versionCopy";
const props = defineProps({ report: Object, questions: Array });
const emit = defineEmits(["busy"]);
const router = useRouter();
const answers = reactive(
  Object.fromEntries(
    props.questions.map((q) => [q.field, { answer_status: "", value: "" }]),
  ),
);
const selected = computed(() =>
  props.questions.filter((q) => answers[q.field].answer_status),
);
const statuses = {
  ANSWERED: "직접 답변",
  UNKNOWN: "잘 모르겠어요",
  NONE: "해당 없음",
};
const error = ref(""),
  saving = ref(false),
  saved = ref(null);
let active = true;
onBeforeUnmount(() => {
  active = false;
});
function describe(q) {
  const { answer_status, value } = answers[q.field];
  if (answer_status !== "ANSWERED") return statuses[answer_status];
  return typeof value === "boolean" ? (value ? "예" : "아니요") : value;
}
async function submit() {
  if (saving.value || saved.value || !selected.value.length) return;
  error.value = "";
  for (const q of selected.value) {
    const a = answers[q.field];
    if (a.answer_status !== "ANSWERED") continue;
    if (typeof a.value === "string") a.value = a.value.trim();
    if (
      a.value === "" ||
      (q.input_type === "number" && !Number.isSafeInteger(a.value))
    ) {
      error.value = q.label + " 답변을 확인해 주세요.";
      return;
    }
  }
  const summary = selected.value
    .map((q) => q.label + " · " + describe(q))
    .join("\n");
  const r = props.report;
  if (
    !confirm(
      "v" +
        r.version_no +
        "을 기준으로 아래 답변을 새 버전에 저장하고 분석할까요?\n" +
        summary +
        "\n이전 보고서와 과제 기록은 유지돼요.",
    )
  )
    return;
  saving.value = true;
  emit("busy", true);
  try {
    const path = "/ideas/" + r.idea_id;
    const { data } = await api.get(path + "/");
    if (!active) return;
    const version = data.versions.find((v) => v.version_no === r.version_no);
    if (!version) {
      error.value = "원본 버전을 찾을 수 없어요.";
      return;
    }
    const body = applyProgramAnswers(
      copyVersionInput(version),
      selected.value,
      answers,
    );
    const response = await api.post(path + "/versions/", body);
    saved.value = response.data.version_no;
    if (active)
      await router.push({
        path,
        query: { version: saved.value },
        state: { startAnalysis: true },
      });
  } catch (e) {
    if (active)
      error.value = e.response || e.isAxiosError ? apiError(e) : e.message;
  } finally {
    saving.value = false;
    emit("busy", false);
  }
}
</script>
<template>
  <form v-if="!saved" @submit.prevent="submit">
    <p class="small muted">
      선택한 답변은 새 버전의 다른 공고 검토에도 사용돼요. 답하지 않을 항목은
      건너뛰세요.
    </p>
    <fieldset v-for="q in questions" :key="q.field" :disabled="saving">
      <legend>{{ q.label }}</legend>
      <p>{{ q.why_needed }}</p>
      <p v-if="q.evidence_quote" class="small muted">
        공고 원문 · {{ q.evidence_quote }}
      </p>
      <select
        v-model="answers[q.field].answer_status"
        :aria-label="q.label + ' 답변 방식'"
      >
        <option value="">건너뛰기</option>
        <option v-for="s in q.answer_statuses" :key="s" :value="s">
          {{ statuses[s] }}
        </option>
      </select>
      <template v-if="answers[q.field].answer_status === 'ANSWERED'">
        <select
          v-if="q.input_type === 'boolean'"
          required
          v-model="answers[q.field].value"
          :aria-label="q.label"
        >
          <option value="">선택해 주세요</option>
          <option :value="true">예</option>
          <option :value="false">아니요</option>
        </select>
        <input
          v-else-if="q.input_type === 'number'"
          type="number"
          step="1"
          :min="q.field === 'team_size' ? 1 : 0"
          required
          v-model.number="answers[q.field].value"
          :aria-label="q.label"
        />
        <input
          v-else
          :type="q.input_type === 'date' ? 'date' : 'text'"
          :maxlength="q.field === 'business_region' ? 100 : undefined"
          :list="q.options?.length ? 'choices-' + q.field : undefined"
          required
          :aria-label="q.label"
          v-model="answers[q.field].value"
        />
        <datalist v-if="q.options?.length" :id="'choices-' + q.field">
          <option v-for="v in q.options" :key="v" :value="v" />
        </datalist>
      </template>
    </fieldset>
    <p v-if="error" role="alert" class="form-error">{{ error }}</p>
    <button
      class="button button-primary"
      type="submit"
      :disabled="!selected.length || saving"
    >
      {{ saving ? "저장 중…" : "새 버전에 저장하고 분석" }}
    </button>
  </form>
  <RouterLink v-else :to="'/ideas/' + report.idea_id + '?version=' + saved"
    >저장한 v{{ saved }} 확인</RouterLink
  >
</template>
<style scoped>
fieldset {
  min-width: 0;
  border: none;
  border-top: 1px solid var(--border);
  padding: 12px 0;
  margin: 12px 0;
}
legend {
  font-weight: 600;
}
select,
input {
  margin-top: 8px;
}
</style>
