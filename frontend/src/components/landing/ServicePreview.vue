<script setup>
import UiScreenshot from "./UiScreenshot.vue";
import { uiScreens } from "../../landing/uiScreens";
defineProps({ kind: { type: String, required: true } });
</script>
<template>
  <div class="service-preview" :class="'preview-' + kind">
    <div v-if="kind === 'readiness'" class="readiness-spread">
      <div class="readiness-sheet risk-sheet">
        <UiScreenshot :shot="uiScreens.risks" />
      </div>
      <div class="readiness-sheet score-sheet">
        <UiScreenshot :shot="uiScreens.readiness" />
      </div>
    </div>
    <UiScreenshot v-else :shot="uiScreens[kind]" />
  </div>
</template>
<style scoped>
.service-preview {
  min-width: 0;
  background: #fff;
  border: 1px solid #dde5ef;
  border-radius: 18px;
  overflow: hidden;
  box-shadow: 0 16px 36px #66778912;
}
.preview-readiness {
  background: transparent;
  border: 0;
  box-shadow: none;
  overflow: visible;
}
.readiness-spread {
  position: relative;
  aspect-ratio: 1.12;
  isolation: isolate;
}
.readiness-sheet {
  position: absolute;
  border: 1px solid #dce4ef;
  border-radius: 10px;
  background: #fff;
  box-shadow: 0 16px 30px #52667e22;
  overflow: hidden;
}
.risk-sheet {
  width: 72%;
  left: 20%;
  top: 4%;
  transform: rotate(7deg);
}
.score-sheet {
  width: 92%;
  left: 2%;
  top: 40%;
  transform: rotate(-4deg);
  z-index: 1;
}
@media (max-width: 767px) {
  .service-preview {
    border-radius: 13px;
  }
  .readiness-sheet {
    border-radius: 6px;
  }
}
</style>
