<script setup>
import { computed } from "vue";
import { useRoute } from "vue-router";
import { leafPath } from "../../report/coverArt.js";

const route = useRoute();

const isReport = computed(
  () =>
    route.path.startsWith("/reports/") &&
    !route.path.includes("/companies") &&
    !route.path.includes("/actions"),
);
const isChat = computed(
  () => route.name === "idea-new" || route.name === "idea-edit",
);
const modeClass = computed(() => (isChat.value ? "is-chat" : "is-default"));

// Full StartFit signature composition from coverArt.js placed cleanly on the right edge
const blueOuter = leafPath({ cx: 248, cy: 278, scale: 11.4, flipX: true, rotate: -10 });
const blueInner = leafPath({ cx: 248, cy: 278, scale: 8.9, flipX: true, rotate: -10 });
const whiteLeaf = leafPath({ cx: 320, cy: 382, scale: 5.5, flipX: false, rotate: 16 });
const greenFill = leafPath({ cx: 422, cy: 192, scale: 12.6, flipX: false, rotate: -4 });
const greenWire = leafPath({ cx: 446, cy: 214, scale: 12.0, flipX: false, rotate: -4 });
const coralLeaf = leafPath({ cx: 622, cy: 114, scale: 4.8, flipX: false, rotate: 8 });
const topSprout = leafPath({ cx: 562, cy: 36, scale: 1.9, flipX: false, rotate: -10 });
const blueSprout = leafPath({ cx: 642, cy: 312, scale: 2.0, flipX: true, rotate: 18 });
</script>

<template>
  <div
    v-if="!isReport"
    class="site-backdrop"
    :class="modeClass"
    aria-hidden="true"
  >
    <svg
      class="cluster cluster-corner"
      xmlns="http://www.w3.org/2000/svg"
      viewBox="110 0 660 520"
    >
      <circle
        cx="486"
        cy="272"
        r="212"
        fill="none"
        stroke="#9AA2AE"
        stroke-width="1.4"
        stroke-opacity="0.65"
      />
      <circle
        cx="572"
        cy="496"
        r="196"
        fill="none"
        stroke="#D8DDE5"
        stroke-width="3.5"
        stroke-opacity="0.78"
      />
      <path
        :d="blueOuter"
        fill="#EBF1FC"
        fill-opacity="0.72"
        stroke="#BCD3F7"
        stroke-width="8.8"
        stroke-linejoin="round"
      />
      <path
        :d="blueInner"
        fill="none"
        stroke="#BCD3F7"
        stroke-width="2.1"
        stroke-opacity="0.78"
        stroke-linejoin="round"
      />
      <path :d="greenFill" fill="#C8F6B8" fill-opacity="0.88" />
      <path
        :d="greenWire"
        fill="none"
        stroke="#9AA2AE"
        stroke-width="1.4"
        stroke-opacity="0.7"
        stroke-linejoin="round"
      />
      <path
        :d="whiteLeaf"
        fill="#FFFFFF"
        fill-opacity="0.96"
        stroke="#BCD3F7"
        stroke-width="7.2"
        stroke-linejoin="round"
      />
      <path :d="coralLeaf" fill="#FF9270" fill-opacity="0.95" />
      <path :d="topSprout" fill="#C8F6B8" fill-opacity="0.88" />
      <path :d="blueSprout" fill="#BCD3F7" fill-opacity="0.85" />
    </svg>
  </div>
</template>

<style scoped>
.site-backdrop {
  position: fixed;
  inset: 0;
  overflow: hidden;
  pointer-events: none;
  z-index: 0;
}
.cluster {
  position: absolute;
  display: block;
  user-select: none;
}
.cluster-corner {
  top: 78px;
  right: -96px;
  width: 470px;
  opacity: 0.58;
  transition: opacity 0.25s ease;
}
.is-chat .cluster-corner {
  opacity: 0.3;
}

@media (max-width: 1180px) {
  .cluster-corner {
    top: 78px;
    right: -135px;
    width: 380px;
    opacity: 0.3;
  }
  .is-chat .cluster-corner {
    opacity: 0.16;
  }
}

@media (max-width: 720px) {
  .cluster-corner {
    top: 96px;
    right: -135px;
    width: 280px;
    opacity: 0.18;
  }
  .is-chat .cluster-corner {
    opacity: 0.1;
  }
}
</style>
