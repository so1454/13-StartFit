<script setup>
defineProps({
  label: { type: String, default: "아이디어를 불러오고 있어요" },
  layout: { type: String, default: "detail" },
  rows: { type: Number, default: 3 },
});
</script>
<template>
  <div
    role="status"
    class="placeholder"
    :class="[layout, { 'idea-grid': layout === 'ideas' }]"
    :aria-label="label"
  >
    <div v-if="layout === 'report'" class="page-heading" aria-hidden="true">
      <i></i><i></i><i></i>
    </div>
    <template v-if="layout === 'ideas' || layout === 'companies'">
      <div
        v-for="n in rows"
        :key="n"
        aria-hidden="true"
        class="panel"
        :class="layout === 'ideas' ? 'idea-card' : 'detail-panel'"
      >
        <i></i><i></i><i></i><i></i>
      </div>
    </template>
    <div
      v-else-if="
        layout === 'profile' || layout === 'comparison' || layout === 'report'
      "
      class="detail-list"
      :class="{ 'panel detail-panel': layout !== 'profile' }"
      aria-hidden="true"
    >
      <div v-for="n in rows" :key="n"><i></i><i></i></div>
    </div>
    <div
      v-else
      class="panel"
      :class="layout === 'posts' ? 'post-list' : 'detail-panel'"
      aria-hidden="true"
    >
      <div
        v-for="n in rows"
        :key="n"
        :class="layout === 'posts' ? 'post-row' : 'lines'"
      >
        <i></i><i></i><i v-if="layout === 'posts'"></i>
      </div>
    </div>
  </div>
</template>
<style scoped>
.report .page-heading i:nth-child(2) {
  width: 55%;
  height: 26px;
}
.lines {
  padding: 18px 0;
}
.companies {
  display: grid;
  gap: 18px;
}
.companies .panel {
  padding-block: 28px;
}
.post-row {
  display: block;
}
.ideas .idea-card {
  min-height: 244px;
}
@media (min-width: 721px) and (max-width: 1100px) {
  .ideas > :last-child {
    display: none;
  }
}
.detail-list > div {
  align-items: center;
}
.detail-list i + i {
  margin: 0;
}
.ideas i:first-child {
  width: 44px;
  height: 44px;
  border-radius: 12px;
}
.ideas i:last-child,
.companies i:last-child {
  width: 48%;
  margin-top: 24px;
}
.post-row i:last-child {
  width: 51%;
}
i {
  display: block;
  background: #e4e9f2;
  height: 12px;
  width: 32%;
  border-radius: 6px;
}
i + i {
  margin-top: 14px;
  width: 76%;
}
@media (prefers-reduced-motion: no-preference) {
  .placeholder i {
    animation: pulse 1.3s ease-in-out infinite alternate;
  }
}
@keyframes pulse {
  to {
    opacity: 0.52;
  }
}
</style>
