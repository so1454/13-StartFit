<script setup>
import { computed } from "vue";
const props = defineProps({ shot: { type: Object, required: true } });
const cropStyle = computed(() => {
  if (props.shot.fit === "contain") return {};
  const values = (crop, prefix) => {
    const [x, y, width, height] = crop;
    return {
      [prefix + "ratio"]: width + " / " + height,
      [prefix + "width"]: (props.shot.width / width) * 100 + "%",
      [prefix + "left"]: (-x / width) * 100 + "%",
      [prefix + "top"]: (-y / height) * 100 + "%",
    };
  };
  return {
    ...values(props.shot.crop, "--shot-"),
    ...values(props.shot.mobileCrop || props.shot.crop, "--mobile-shot-"),
  };
});
</script>
<template>
  <div
    class="ui-screenshot"
    :class="{ 'full-image': shot.fit === 'contain' }"
    :style="cropStyle"
  >
    <img
      :src="shot.src"
      :alt="shot.alt"
      :width="shot.width"
      :height="shot.height"
      loading="lazy"
      decoding="async"
    />
  </div>
</template>
<style scoped>
.ui-screenshot {
  position: relative;
  overflow: hidden;
  aspect-ratio: var(--shot-ratio);
  background: #fcfdfc;
  min-width: 0;
}
.ui-screenshot img {
  position: absolute;
  display: block;
  max-width: none;
  width: var(--shot-width);
  height: auto;
  left: var(--shot-left);
  top: var(--shot-top);
}
@media (max-width: 767px) {
  .ui-screenshot {
    aspect-ratio: var(--mobile-shot-ratio);
  }
  .ui-screenshot img {
    width: var(--mobile-shot-width);
    left: var(--mobile-shot-left);
    top: var(--mobile-shot-top);
  }
}
.ui-screenshot.full-image {
  aspect-ratio: auto;
}
.ui-screenshot.full-image img {
  position: static;
  width: 100%;
  max-width: 100%;
  height: auto;
  object-fit: contain;
}
</style>
