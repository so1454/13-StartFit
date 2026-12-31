<script setup>
import { ref, onMounted } from "vue";
import { api, apiError } from "../api/client";
import { operationLabel } from "../data/companies";
import { sourceUrl } from "../data/report";
import IdeaSkeleton from "./IdeaSkeleton.vue";
import ReportSource from "./ReportSource.vue";
const props = defineProps({ id: Number });
const data = ref(null),
  error = ref("");
async function load() {
  error.value = "";
  try {
    const response = await api.get("/datasets/startups/" + props.id + "/");
    data.value = response.data;
  } catch (e) {
    error.value = apiError(e);
  }
}
onMounted(load);
</script>
<template>
  <section class="panel detail-panel">
    <h2>현재 등록된 기업 정보</h2>
    <p class="small muted">
      분석 이후 정보가 바뀌었을 수 있어요. 위 비교 결과는 분석 당시 자료를
      기준으로 해요.
    </p>
    <p v-if="error" role="alert">
      현재 기업 정보를 불러오지 못했어요. {{ error }}
      <button class="quiet-button" @click="load">다시 시도</button>
    </p>
    <IdeaSkeleton v-else-if="!data" label="현재 기업 정보를 불러오고 있어요" />
    <template v-else>
      <strong
        >{{ data.company_name }} ·
        {{ operationLabel(data.operating_status) }}</strong
      >
      <p>{{ data.summary_ko || data.description || "공개 자료 확인 불가" }}</p>
      <a
        v-if="sourceUrl(data.homepage_url)"
        :href="sourceUrl(data.homepage_url)"
        target="_blank"
        rel="noopener noreferrer"
        >기업 홈페이지 ↗</a
      >
      <ReportSource :source="data" />
      <details v-if="data.signals?.length">
        <summary>현재 등록된 공개 자료 {{ data.signals.length }}건</summary>
        <article v-for="s in data.signals" :key="s.id">
          <strong>{{ s.title }}</strong> {{ s.published_at }}
          <p>{{ s.summary }}</p>
          <ReportSource :source="s" />
        </article>
      </details>
    </template>
  </section>
</template>
<style scoped>
details,
article {
  margin-top: 16px;
}
</style>
