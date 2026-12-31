<script setup>
import { reportDate, sourceUrl } from "../data/report";
defineProps({ source: Object });
</script>
<template>
  <small v-if="source" class="source">
    <a
      v-if="sourceUrl(source.source_url)"
      :href="sourceUrl(source.source_url)"
      target="_blank"
      rel="noopener noreferrer"
      >{{ source.source_name || "원문" }} ↗</a
    >
    <span v-else>{{ source.source_name || "출처 미확인" }}</span>
    · 수집 {{ reportDate(source.collected_at) }}</small
  >
</template>
<style scoped>
.source {
  display: block;
  font-size: var(--text-body);
  color: var(--muted);
  margin-top: 5px;
}
a {
  color: var(--lavender);
  text-decoration: underline;
  text-underline-offset: 3px;
}
</style>
