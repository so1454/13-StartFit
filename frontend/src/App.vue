<script setup>
import { usePreview } from "./composables/usePreview";
import AppHeader from "./components/common/AppHeader.vue";
import SiteBackdrop from "./components/common/SiteBackdrop.vue";
import { useAuthStore } from "./stores/auth";
import { watch, onUnmounted } from "vue";
import { useAnalysisStore } from "./stores/analysis";
const analysis = useAnalysisStore();
const auth = useAuthStore();
const { isPreview } = usePreview();
watch(
  () => (isPreview.value ? null : auth.user?.id),
  (id) => analysis.reset(id),
  { immediate: true, flush: "sync" },
);
onUnmounted(() => analysis.reset(null));
</script>
<template>
  <SiteBackdrop />
  <AppHeader />
  <div v-if="isPreview" class="review-bar" role="status">
    <span class="status-dot"></span>화면 검수 모드<span
      class="review-description"
      >예시 데이터 · 서버 저장과 실제 평가는 실행되지 않아요</span
    >
  </div>
  <main id="main" tabindex="-1">
    <p v-if="!isPreview && auth.notice" role="status" class="auth-notice">
      {{ auth.notice }}
      <button class="quiet-button" @click="auth.notice = ''">닫기</button>
    </p>
    <RouterView v-slot="{ Component }"
      ><Transition name="page" mode="out-in"
        ><component
          :is="Component"
          :key="
            $route.path.startsWith('/community') ? $route.fullPath : undefined
          " /></Transition
    ></RouterView>
  </main>
  <div class="job-notices" aria-live="polite">
    <div class="panel" v-for="job in analysis.notices" :key="job.job_id">
      <strong>{{ job.title }} v{{ job.version_no }}</strong>
      <p>
        {{
          job.status === "COMPLETED"
            ? "분석이 완료되었어요."
            : "분석을 완료하지 못했어요."
        }}
      </p>
      <RouterLink
        class="text-link"
        :to="
          job.report_id
            ? '/reports/' + job.report_id
            : '/ideas/' + job.idea_id + '?version=' + job.version_no
        "
        @click="analysis.dismiss(job.job_id)"
        >{{ job.report_id ? "보고서 보기" : "상세에서 다시 시도" }}</RouterLink
      >
      <button class="quiet-button" @click="analysis.dismiss(job.job_id)">
        닫기
      </button>
    </div>
  </div>
  <footer class="site-footer">
    <div class="container footer-inner">
      <span>StartFit</span>
      <p>가능성은 근거로, 다음 단계는 구체적으로.</p>
      <span class="footer-note">기업·시장 데이터 기반 아이디어 평가</span>
    </div>
  </footer>
</template>
<style scoped>
.job-notices {
  position: fixed;
  right: 16px;
  bottom: 16px;
  z-index: 30;
  max-width: min(340px, calc(100vw - 32px));
  max-height: 65vh;
  overflow: auto;
}
.job-notices .panel {
  padding: 18px;
  margin-top: 8px;
  overflow-wrap: anywhere;
  box-shadow: 0 10px 28px rgba(34, 37, 42, 0.12);
  border-left: 4px solid #3d6cb9;
}
.job-notices p {
  font-size: var(--text-body);
  margin: 6px 0;
}
.job-notices button {
  margin-left: 18px;
}
</style>
