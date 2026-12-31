<script setup>
import AppIcon from "../common/AppIcon.vue";
import UiScreenshot from "./UiScreenshot.vue";
import { uiScreens } from "../../landing/uiScreens";
</script>
<template>
  <section
    id="startfit-final-cta"
    class="landing-final-cta"
    aria-labelledby="final-cta-title"
  >
    <div class="final-cta-surface">
      <div class="final-cta-copy">
        <p class="final-cta-eyebrow">
          생각으로만 남겨두기엔, 아까운 아이디어니까.
        </p>
        <h2 id="final-cta-title">
          아이디어의 가능성,<br />이제 직접 확인해 보세요.
        </h2>
        <p class="final-cta-description">
          <span class="wide-copy"
            >지금 떠오른 생각을 들려주세요.<br />시장과 경쟁사를 살펴보고,
            다음에 할 일까지 함께 정리해요.</span
          >
          <span class="compact-copy"
            >시장과 경쟁사를 살펴보고<br />다음에 할 일을 정리해요.</span
          >
        </p>
        <RouterLink to="/ideas/new" class="final-cta-button"
          >내 아이디어 검증 시작하기<AppIcon :size="22"
        /></RouterLink>
        <p class="final-cta-privacy">
          <AppIcon name="lock" :size="16" />
          <span class="wide-copy"
            >아이디어와 보고서는 기본적으로 나에게만 공개돼요.</span
          >
          <span class="compact-copy">아이디어와 보고서는 기본 비공개예요.</span>
        </p>
      </div>
      <div class="final-cta-art" aria-hidden="true">
        <div class="final-cta-orbit"></div>
        <div class="final-ui-back"><UiScreenshot :shot="uiScreens.idea" /></div>
        <div class="final-ui-front">
          <UiScreenshot :shot="uiScreens.readiness" />
        </div>
      </div>
    </div>
  </section>
</template>
<style scoped>
.landing-final-cta {
  width: min(1120px, calc(100% - 112px));
  margin: 40px auto 0;
  padding-bottom: 20px;
  color: #22252a;
  word-break: keep-all;
}
.final-cta-surface {
  position: relative;
  display: grid;
  grid-template-columns: minmax(0, 1.1fr) minmax(0, 1fr);
  gap: 24px;
  align-items: center;
  min-height: 460px;
  padding: 58px 52px;
  background: #ebf1fc;
  border: 1px solid #e0e8f5;
  border-radius: 30px;
  overflow: hidden;
  isolation: isolate;
}
.final-cta-copy {
  position: relative;
  z-index: 2;
}
.final-cta-eyebrow {
  color: #587299;
  font-size: var(--text-body);
  font-weight: 550;
  line-height: 1.8;
}
.final-cta-copy h2 {
  font-size: clamp(29px, 2.8vw, 38px);
  line-height: 1.4;
  letter-spacing: -0.055em;
  font-weight: 750;
  margin: 17px 0 20px;
}
.final-cta-description {
  color: #606f82;
  font-size: 17px;
  line-height: 1.85;
  letter-spacing: -0.025em;
}
.final-cta-button {
  display: inline-flex;
  justify-content: center;
  align-items: center;
  gap: 22px;
  background: #2c3037;
  color: #fff;
  border-radius: 999px;
  min-height: 56px;
  padding: 14px 23px;
  font-size: 16px;
  font-weight: 650;
  margin-top: 28px;
  transition:
    background 0.2s,
    transform 0.2s;
}
.final-cta-button:hover {
  background: #424952;
  transform: translateY(-2px);
}
.final-cta-button:focus-visible {
  outline: 2px solid #587299;
  outline-offset: 5px;
}
.final-cta-privacy {
  display: flex;
  align-items: flex-start;
  gap: 7px;
  font-size: var(--text-body);
  line-height: 1.8;
  color: #65768b;
  margin-top: 18px;
}
.final-cta-privacy svg {
  flex-shrink: 0;
  margin-top: 4px;
}
.final-cta-art {
  position: relative;
  height: 330px;
  min-width: 0;
}
.final-cta-orbit {
  width: 370px;
  height: 370px;
  background: #c8f6b84f;
  border: 1px solid #b9d4aa;
  border-radius: 50%;
  position: absolute;
  top: 5px;
  left: 0;
  z-index: -1;
}
.final-ui-back,
.final-ui-front {
  position: absolute;
  border: 1px solid #dbe4f0;
  border-radius: 15px;
  background: #fff;
  box-shadow: 0 15px 30px #4c64881a;
  overflow: hidden;
}
.final-ui-back {
  width: 87%;
  top: 0;
  right: -15%;
  transform: rotate(5deg);
}
.final-ui-front {
  width: 97%;
  left: -2%;
  top: 135px;
  transform: rotate(-5deg);
}
.compact-copy {
  display: none;
}
@media (max-width: 1024px) {
  .landing-final-cta {
    width: calc(100% - 72px);
  }
  .final-cta-surface {
    padding: 42px 32px;
    grid-template-columns: 1.1fr 1fr;
  }
  .final-cta-copy h2 {
    font-size: 30px;
  }
  .final-cta-art {
    height: 280px;
  }
  .final-cta-privacy {
    max-width: 350px;
  }
  .final-ui-front {
    top: 110px;
  }
}
@media (max-width: 767px) {
  .landing-final-cta {
    width: calc(100% - 40px);
    margin-top: 25px;
  }
  .final-cta-surface {
    grid-template-columns: 1fr;
    padding: 34px 24px 32px;
    border-radius: 23px;
    gap: 32px;
  }
  .final-cta-copy h2 {
    font-size: 28px;
  }
  .final-cta-description {
    font-size: 16px;
  }
  .final-cta-button {
    font-size: 15px;
    width: 100%;
    gap: 14px;
    padding-inline: 14px;
  }
  .wide-copy,
  .final-cta-eyebrow,
  .final-ui-back {
    display: none;
  }
  .compact-copy {
    display: inline;
  }
  .final-cta-copy h2 {
    margin: 0 0 12px;
  }
  .final-cta-privacy {
    margin-top: 12px;
    text-wrap: balance;
  }
  .final-cta-art {
    height: auto;
    width: 100%;
    max-width: 420px;
    margin-inline: auto;
  }
  .final-ui-front {
    position: relative;
    inset: auto;
    width: 100%;
    transform: none;
  }
  .final-cta-orbit {
    width: 70%;
    height: auto;
    aspect-ratio: 1;
    top: 50%;
    left: 50%;
    transform: translate(-50%, -50%);
  }
}
@media (max-width: 359px) {
  .final-cta-surface {
    padding-inline: 20px;
  }
  .final-cta-copy h2 {
    font-size: 25px;
  }
}
@media (prefers-reduced-motion: reduce) {
  .final-cta-button {
    transition: none;
  }
}
</style>
