<script setup>
import { useRoute } from "vue-router";
import AppIcon from "./AppIcon.vue";
const route = useRoute();
defineProps({
  title: String,
  description: {
    type: String,
    default:
      "실제 분석 데이터가 연결되면 이곳에서 근거와 결과를 확인할 수 있어요.",
  },
});
</script>
<template>
  <section class="container inner-page">
    <RouterLink to="/ideas" class="back-link"
      ><AppIcon name="back" :size="16" /> 내 아이디어</RouterLink
    >
    <div class="page-heading">
      <span class="eyebrow">EVALUATION</span>
      <h1>{{ title || route.meta.title }}</h1>
      <p>{{ description }}</p>
    </div>
    <div class="panel empty-state">
      <span class="icon-tile"><AppIcon name="chart" :size="28" /></span>
      <h2>아직 연결된 평가 결과가 없어요</h2>
      <p>
        화면의 공통 틀을 먼저 준비했어요. 실제 분석 연동은 다음 개발 단계에서
        진행해요.
      </p>
      <RouterLink to="/ideas" class="button button-secondary"
        >아이디어 목록 보기<AppIcon :size="17"
      /></RouterLink>
    </div>
  </section>
</template>
