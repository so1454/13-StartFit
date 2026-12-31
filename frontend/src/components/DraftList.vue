<script setup>
import { ref, onMounted } from "vue";
import { api, apiError } from "../api/client";
const emit = defineEmits(["resume"]);
const rows = ref([]),
  more = ref(false),
  error = ref(""),
  busy = ref(false);
let page = 0;
async function load(reset = false) {
  if (busy.value) return;
  busy.value = true;
  error.value = "";
  try {
    const { data } = await api.get("/ideas/drafts/", {
      params: { page: reset ? 1 : page + 1 },
    });
    rows.value = reset ? data.results : [...rows.value, ...data.results];
    more.value = Boolean(data.next);
    page = reset ? 1 : page + 1;
  } catch (e) {
    error.value = apiError(e);
  } finally {
    busy.value = false;
  }
}
onMounted(() => load(true));
async function remove(row) {
  if (
    busy.value ||
    !confirm("이 초안과 대화를 삭제할까요? 삭제하면 복구할 수 없어요.")
  )
    return;
  busy.value = true;
  try {
    await api.delete("/ideas/drafts/" + row.id + "/", {
      params: { revision: row.revision },
    });
  } catch (e) {
    error.value = e.response?.data?.error?.message || apiError(e);
    return;
  } finally {
    busy.value = false;
  }
  await load(true);
}
</script>
<template>
  <div v-if="rows.length || error" class="drafts panel detail-panel">
    <p>비공개 초안 · 이어서 작성하기</p>
    <p v-if="error" role="alert">
      {{ error }}
      <button class="quiet-button" @click="load(true)">다시 시도</button>
    </p>
    <div v-for="row in rows" :key="row.id" class="row">
      <button
        class="quiet-button"
        :disabled="busy"
        @click="emit('resume', row.id)"
      >
        <span>{{ row.title || "제목 없는 초안" }}</span><span class="separator">
          ·
        </span>
        <time :datetime="row.updated_at">{{
          new Date(row.updated_at).toLocaleString("ko-KR")
        }}</time>
      </button>
      <button class="quiet-button" :disabled="busy" @click="remove(row)">
        삭제
      </button>
    </div>
    <button v-if="more" class="quiet-button" :disabled="busy" @click="load()">
      더 보기
    </button>
  </div>
</template>
<style scoped>
.drafts {
  margin-top: 18px;
  font-size: var(--text-body);
  max-height: 35vh;
  overflow: auto;
  flex-shrink: 0;
}
.row {
  display: flex;
  justify-content: space-between;
  gap: 12px;
  margin-block: 12px;
}
.row button:first-child {
  text-align: left;
  overflow-wrap: anywhere;
  white-space: normal;
}
.row button:last-child {
  flex-shrink: 0;
}
@media (max-width: 640px) {
  .row button:first-child {
    display: grid;
    gap: 4px;
    min-width: 0;
  }
  .separator {
    display: none;
  }
  time {
    color: var(--muted);
    font-size: var(--text-meta);
    text-wrap: balance;
  }
}
</style>
