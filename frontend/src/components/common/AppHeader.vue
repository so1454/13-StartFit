<script setup>
import { computed, ref } from "vue";
import { useRoute, useRouter } from "vue-router";
import { useAuthStore } from "../../stores/auth";
import { usePreview } from "../../composables/usePreview";
import { useAnalysisStore } from "../../stores/analysis";
import logoUrl from "../../report/f3.svg";
import brandMarkUrl from "../../assets/brand-mark.svg";
const analysis = useAnalysisStore();
const route = useRoute();
const router = useRouter();
const auth = useAuthStore();
const { isPreview } = usePreview();
const active = computed(() =>
  route.path.startsWith("/community")
    ? "community"
    : route.path.startsWith("/ideas") || route.path.startsWith("/reports")
      ? "ideas"
      : "home",
);
const dev = import.meta.env.DEV;
const authQuery = computed(() =>
  ["login", "signup"].includes(route.name) ? route.query : {},
);
const leaving = ref(false);
function review() {
  router.push({ path: route.path, query: { ...route.query, preview: "1" } });
}
async function leave() {
  if (isPreview.value) {
    await router.replace({ name: "home", query: { preview: "0" } });
    return;
  }
  if (leaving.value) return;
  leaving.value = true;
  try {
    void auth.logout();
    await router.replace("/");
  } finally {
    leaving.value = false;
  }
}
</script>
<template>
  <a class="skip-link" href="#main">본문으로 이동</a>
  <header class="site-header">
    <div class="header-inner">
      <RouterLink to="/" class="wordmark" aria-label="StartFit 홈"
        ><img :src="brandMarkUrl" alt="" class="brand-mark" /><img
          :src="logoUrl"
          alt=""
          class="brand-logo"
      /></RouterLink>
      <nav class="main-nav" aria-label="주 메뉴">
        <RouterLink
          to="/"
          :class="{ selected: active === 'home' }"
          :aria-current="active === 'home' ? 'page' : undefined"
          >아이디어 평가</RouterLink
        >
        <RouterLink
          to="/ideas"
          :class="{ selected: active === 'ideas' }"
          :aria-current="active === 'ideas' ? 'page' : undefined"
          >내 평가 내역<span
            v-if="analysis.count"
            class="job-count"
            :aria-label="'분석 중 ' + analysis.count + '건'"
          >
            ● {{ analysis.count }}</span
          ></RouterLink
        >
        <RouterLink
          to="/community"
          :class="{ selected: active === 'community' }"
          :aria-current="active === 'community' ? 'page' : undefined"
          >커뮤니티</RouterLink
        >
      </nav>
      <div class="account-nav">
        <template v-if="isPreview || auth.user"
          ><RouterLink to="/mypage" class="quiet-link">마이페이지</RouterLink
          ><button class="quiet-button" :disabled="leaving" @click="leave">
            {{ isPreview ? "검수 종료" : "로그아웃" }}
          </button></template
        >
        <template v-else
          ><button v-if="dev" class="review-trigger" @click="review">
            화면 검수</button
          ><RouterLink
            :to="{ path: '/login', query: authQuery }"
            class="quiet-link"
            >로그인</RouterLink
          ><RouterLink
            :to="{ path: '/signup', query: authQuery }"
            class="button button-outline button-small"
            >회원가입</RouterLink
          ></template
        >
      </div>
    </div>
  </header>
</template>
<style scoped>
.job-count {
  font-size: var(--text-badge);
  color: #3d6cb9;
}
.main-nav .selected .job-count {
  color: #c8f6b8;
}
</style>
