<script setup>
import { onBeforeUnmount, ref, watch } from "vue";
const props = defineProps({
  message: String,
  sequence: Number,
  bottom: { type: Number, default: 24 },
});
const visible = ref(false);
let timer;
watch(
  () => [props.sequence, props.message],
  () => {
    clearTimeout(timer);
    visible.value = Boolean(props.message);
    if (visible.value)
      timer = setTimeout(() => {
        visible.value = false;
      }, 3500);
  },
  { immediate: true },
);
onBeforeUnmount(() => clearTimeout(timer));
</script>

<template>
  <Teleport to="body">
    <Transition name="chat-toast">
      <div
        v-if="visible"
        class="chat-toast"
        :style="{ bottom: bottom + 'px' }"
        role="status"
        aria-live="polite"
        data-testid="chat-toast"
      >
        <span class="toast-mark" aria-hidden="true">!</span>
        <span>{{ message }}</span>
        <button type="button" aria-label="안내 닫기" @click="visible = false">
          ×
        </button>
      </div>
    </Transition>
  </Teleport>
</template>

<style scoped>
.chat-toast {
  position: fixed;
  z-index: 1200;
  right: max(20px, env(safe-area-inset-right));
  bottom: max(24px, env(safe-area-inset-bottom));
  display: flex;
  align-items: flex-start;
  gap: 10px;
  width: max-content;
  max-width: min(440px, calc(100vw - 32px));
  padding: 14px 16px;
  border: 1px solid #e6b949;
  border-radius: 12px;
  background: #fff9ec;
  color: #5c4209;
  box-shadow: 0 8px 24px rgba(34, 37, 42, 0.12);
  font-size: var(--text-body);
  line-height: 1.65;
  white-space: pre-line;
  overflow-wrap: anywhere;
}
.toast-mark {
  flex: none;
  width: 19px;
  height: 19px;
  margin-top: 2px;
  border: 1px solid #e6b949;
  border-radius: 50%;
  background: #fef3c7;
  color: #b7791f;
  text-align: center;
  line-height: 18px;
  font-size: var(--text-badge);
  font-weight: 700;
}
.chat-toast button {
  flex: none;
  padding: 0 3px;
  background: none;
  color: #5c4209;
  font-size: 20px;
  line-height: 1.1;
}
.chat-toast-enter-active,
.chat-toast-leave-active {
  transition:
    opacity 0.22s ease,
    transform 0.22s ease;
}
.chat-toast-enter-from,
.chat-toast-leave-to {
  opacity: 0;
  transform: translateY(14px);
}
@media (max-width: 640px) {
  .chat-toast {
    left: 16px;
    right: 16px;
    width: auto;
    max-width: none;
    font-size: var(--text-body);
  }
}
@media (prefers-reduced-motion: reduce) {
  .chat-toast-enter-active,
  .chat-toast-leave-active {
    transition: none;
  }
}
</style>
