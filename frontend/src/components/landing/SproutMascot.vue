<script setup>
import { onMounted, onBeforeUnmount, ref, watch } from "vue";
import fallbackUrl from "../../assets/landing/fitto-front.png";
const props = defineProps({
  phase: Number,
  walking: Number,
  look: Number,
  reduced: Boolean,
  active: Boolean,
});
const canvas = ref(null),
  ready = ref(false);
let scene,
  disposed = false;
const greeting = ref(false);
let frame,
  started,
  wave = 0;
function greet() {
  cancelAnimationFrame(frame);
  started = performance.now();
  greeting.value = true;
  function animate(now) {
    const progress = Math.min(1, (now - started) / 1600);
    wave = props.reduced ? 0 : progress;
    draw();
    if (progress < 1) frame = requestAnimationFrame(animate);
    else greeting.value = false;
  }
  frame = requestAnimationFrame(animate);
}
function draw() {
  scene?.render({ ...props, wave });
}
watch(() => [props.phase, props.walking, props.look, props.reduced], draw);
onMounted(async () => {
  try {
    const { createMascotScene } = await import("../../landing/mascotScene");
    if (disposed) return;
    scene = await createMascotScene(canvas.value);
    if (disposed) {
      scene.dispose();
      return;
    }
    ready.value = true;
    draw();
    canvas.value.addEventListener("webglcontextlost", onContextLost);
  } catch {
    ready.value = false;
  }
});
function onContextLost(event) {
  event.preventDefault();
  ready.value = false;
}
onBeforeUnmount(() => {
  disposed = true;
  cancelAnimationFrame(frame);
  canvas.value?.removeEventListener("webglcontextlost", onContextLost);
  scene?.dispose();
});
</script>
<template>
  <button
    type="button"
    class="sprout-mascot"
    :data-renderer="ready ? 'webgl' : 'fallback'"
    aria-label="새싹 캐릭터와 인사하기"
    @click="greet"
  >
    <canvas ref="canvas" :class="{ ready }"></canvas>
    <img v-if="!ready" class="mascot-fallback" :src="fallbackUrl" alt="" />
    <span role="status">{{ greeting ? "안녕하세요!" : "" }}</span>
  </button>
</template>
<style scoped>
.sprout-mascot {
  pointer-events: auto;
  cursor: pointer;
  border: 0;
  padding: 0;
  background: transparent;
  display: block;
  width: 100%;
  height: 100%;
  position: relative;
}
.sprout-mascot::before {
  content: "";
  position: absolute;
  width: 52%;
  height: 10%;
  left: 24%;
  top: 85%;
  border-radius: 50%;
  background: radial-gradient(
    ellipse,
    #29472c61,
    #39593229 48%,
    transparent 72%
  );
}
.sprout-mascot span:not(:empty) {
  position: absolute;
  bottom: 100%;
  left: 50%;
  transform: translateX(-50%);
  white-space: nowrap;
  padding: 5px 8px;
  background: #e4f7d9;
  color: #345331;
  border-radius: 12px;
  font-size: var(--text-body);
}
.sprout-mascot canvas,
.mascot-fallback {
  width: 100%;
  height: 100%;
  display: block;
  position: absolute;
  inset: 0;
}
.sprout-mascot canvas {
  opacity: 0;
  transition: opacity 0.25s;
}
.sprout-mascot canvas.ready {
  opacity: 1;
}
.mascot-fallback {
  padding: 18px 25px;
  filter: drop-shadow(0 14px 9px #7c9b7620);
}
@media (prefers-reduced-motion: reduce) {
  .sprout-mascot canvas {
    transition: none;
  }
}
</style>
