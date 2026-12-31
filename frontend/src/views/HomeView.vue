<script setup>
import { ref } from "vue";
import AppIcon from "../components/common/AppIcon.vue";
import ServicePreview from "../components/landing/ServicePreview.vue";
import SproutMascot from "../components/landing/SproutMascot.vue";
import LandingOutcomes from "../components/landing/LandingOutcomes.vue";
import LandingFinalCta from "../components/landing/LandingFinalCta.vue";
import { landingSteps } from "../landing/content";
import { useLandingMotion } from "../landing/useLandingMotion";
import { buildCoverLeafArtSvg } from "../report/coverArt";
const root = ref(null),
  journey = ref(null);
const {
  activeStep,
  showMascot,
  reduced,
  phase,
  walking,
  look,
  position,
  progress,
} = useLandingMotion(root, journey);
const leafArt = buildCoverLeafArtSvg(620, 420);
function explore() {
  document.querySelector("#startfit-journey")?.scrollIntoView({
    behavior: reduced.value ? "instant" : "smooth",
    block: "start",
  });
}
</script>
<template>
  <div
    ref="root"
    class="landing-page home-page"
    :class="{ 'reduced-motion': reduced }"
  >
    <section class="landing-hero" aria-labelledby="hero-title">
      <div class="hero-orbit orbit-coral" aria-hidden="true"></div>
      <div class="hero-orbit orbit-blue" aria-hidden="true"></div>
      <div class="hero-leaf-art" v-html="leafArt" aria-hidden="true"></div>
      <div class="hero-center">
        <p class="hero-kicker">
          <span aria-hidden="true"></span>예비 창업자를 위한 데이터 기반
          아이디어 검증
        </p>
        <h1 id="hero-title">
          내 아이디어,<br /><span
            >사업이 될 수 있을까?<svg
              viewBox="0 0 560 18"
              preserveAspectRatio="none"
              aria-hidden="true"
            >
              <path d="M5 12Q250 0 553 10" /></svg
          ></span>
        </h1>
        <p class="landing-hero-description">
          시장 분석부터 경쟁사 비교, 사업 가능성 진단까지.<br />
          창업하기 전 내 아이디어를 검증해 보세요.
        </p>
        <RouterLink to="/ideas/new" class="landing-start"
          >내 아이디어 분석하기 <AppIcon :size="21"
        /></RouterLink>
        <span class="hero-caption"
          >아이디어 정리부터 분석 보고서까지, StartFit</span
        >
      </div>
      <button
        class="explore-button"
        @click="explore"
        aria-label="StartFit 서비스 소개 살펴보기"
      >
        <span>조금 더 알아보기</span
        ><svg
          viewBox="0 0 24 24"
          width="22"
          height="22"
          fill="none"
          aria-hidden="true"
        >
          <path
            d="m5 9 7 7 7-7"
            stroke="currentColor"
            stroke-width="1.6"
            stroke-linecap="round"
            stroke-linejoin="round"
          />
        </svg>
      </button>
    </section>
    <section
      class="landing-intro landing-container"
      aria-labelledby="journey-intro-title"
    >
      <span class="section-eyebrow">YOUR IDEA, ONE STEP FURTHER</span>
      <h2 id="journey-intro-title">
        창업을 생각할 때 떠오르는 질문들.<br /><span
          >StartFit과 한 걸음씩 살펴봐요.</span
        >
      </h2>
      <p>
        막연한 생각을 꺼내는 순간부터<br class="intro-break" />
        다음에 할 일이 보이는 순간까지.
      </p>
    </section>
    <div
      ref="journey"
      id="startfit-journey"
      class="landing-journey landing-container"
      :data-active-step="activeStep"
      :data-progress="progress.toFixed(3)"
    >
      <div class="journey-rail" aria-hidden="true">
        <div class="journey-road">
          <div
            class="road-progress"
            :style="{ height: progress * 100 + '%' }"
          ></div>
          <div class="road-dashes"></div>
          <span
            v-for="(step, index) in landingSteps"
            :key="step.id"
            class="road-stop"
            :class="{ 'is-current': activeStep === index }"
            :style="{ top: index * 25 + 9 + '%' }"
            ><i></i
          ></span>
        </div>
      </div>
      <div
        v-if="showMascot"
        class="journey-guide"
        :style="{ transform: 'translate3d(0,' + position + 'px,0)' }"
        :data-pose="walking > 0.08 ? 'walking' : 'looking'"
        :data-phase="phase.toFixed(2)"
      >
        <div class="mascot-bubble" :key="activeStep" aria-hidden="true">
          <span>{{ landingSteps[activeStep].bubble }}</span><svg
            viewBox="0 0 30 18"
            width="30"
            height="18"
          >
            <path d="M1 0h27L9 17z" fill="currentColor" />
          </svg>
        </div>
        <div class="mascot-body">
          <SproutMascot
            :phase="phase"
            :walking="walking"
            :look="look"
            :reduced="reduced"
            :active="true"
          />
        </div>
      </div>
      <div class="journey-content">
        <section
          v-for="(step, index) in landingSteps"
          :id="'feature-' + step.id"
          :key="step.id"
          class="landing-feature"
          :class="'tone-' + step.tone"
          :aria-labelledby="'question-' + step.id"
        >
          <div class="feature-question">
            <span class="feature-index"
              >{{ step.number }}<i></i>{{ step.label }}</span
            >
            <h2 :id="'question-' + step.id">{{ step.question }}</h2>
          </div>
          <div class="feature-scene">
            <div class="scene-shape" aria-hidden="true"></div>
            <div class="feature-visual">
              <ServicePreview :kind="index === 3 ? 'programs' : step.id" />
            </div>
            <div class="feature-copy">
              <span class="solution-label">{{
                [
                  "AI 대화형 아이디어 정리",
                  "유사 기업 · 시장 · 기술 분석",
                  "사업화 준비도 · 리스크 진단",
                  "맞춤 지원사업 · 실행 과제",
                ][index]
              }}</span>
              <h3>{{ step.title }}</h3>
              <p>{{ step.description }}</p>
              <ul>
                <li v-for="point in step.points" :key="point">
                  <span aria-hidden="true">✓</span>{{ point }}
                </li>
              </ul>
              <RouterLink :to="step.to" class="feature-link"
                >{{ step.cta }}<AppIcon :size="18"
              /></RouterLink>
            </div>
          </div>
        </section>
      </div>
    </div>
    <LandingOutcomes />
    <LandingFinalCta />
    <section
      class="landing-links landing-container"
      aria-label="내 작업과 커뮤니티 바로가기"
    >
      <div>
        <p class="section-eyebrow">계속 이어가고 싶은 생각이 있다면</p>
        <h2>
          내 기록을 이어보고,<br class="links-mobile-break" />
          다른 창업자의 이야기도 만나보세요.
        </h2>
      </div>
      <div class="quiet-destinations">
        <RouterLink to="/ideas"
          >내 아이디어 · 평가 보고서<AppIcon :size="19" /></RouterLink
        ><RouterLink to="/community"
          >창업자 커뮤니티<AppIcon :size="19"
        /></RouterLink>
      </div>
      <p class="landing-privacy">
        <AppIcon name="lock" :size="13" />아이디어와 평가 보고서는 기본적으로
        나에게만 공개돼요.
      </p>
    </section>
  </div>
</template>
<style scoped src="../landing/landing.css"></style>
