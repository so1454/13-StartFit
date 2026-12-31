<script setup>
import UiScreenshot from "./UiScreenshot.vue";
import { uiScreens } from "../../landing/uiScreens";
const topics = [
  {
    id: "feedback",
    label: "아이디어 피드백",
    title: "이런 서비스, 실제 수요가 있을까요?",
    description: "아이디어를 공유하고 다양한 의견을 받아보세요.",
  },
  {
    id: "question",
    label: "창업 고민",
    title: "MVP는 어디서부터 시작해야 할까요?",
    description: "비슷한 고민을 가진 창업자들과 소통해 보세요.",
  },
  {
    id: "information",
    label: "정보 공유",
    title: "예비 창업자가 알아두면 좋은 정보",
    description: "창업에 필요한 정보와 경험을 나눠보세요.",
  },
  {
    id: "story",
    label: "창업 이야기",
    title: "작은 아이디어에서 첫 서비스까지",
    description: "다른 창업자들의 여정을 만나보세요.",
  },
];
</script>

<template>
  <section
    id="startfit-community"
    class="community-introduction landing-reveal"
    aria-labelledby="community-introduction-title"
  >
    <div class="community-surface">
      <div class="community-heading">
        <span class="community-eyebrow">STARTFIT COMMUNITY</span>
        <h2 id="community-introduction-title">
          혼자 고민하지 않아도 괜찮아요.<br />함께 만들어가는 창업의 시작.
        </h2>
        <p>
          같은 고민을 가진 예비 창업자들과 이야기를 나누고,<br
            class="community-wide-break"
          />
          새로운 관점으로 아이디어를 발전시켜 보세요.
        </p>
      </div>
      <div class="community-body reveal-content">
        <div class="community-ui">
          <UiScreenshot :shot="uiScreens.community" />
          <p>질문과 경험을 나누고,<br />아이디어 요약은 원할 때만 공유해요.</p>
        </div>
        <div class="community-topics">
          <article
            v-for="topic in topics"
            :key="topic.id"
            class="community-topic"
          >
            <div class="community-topic-label">
              <svg
                viewBox="0 0 24 24"
                width="19"
                height="19"
                fill="none"
                stroke="currentColor"
                stroke-width="1.5"
                stroke-linecap="round"
                stroke-linejoin="round"
                aria-hidden="true"
              >
                <template v-if="topic.id === 'feedback'">
                  <path d="M14 15h3l4 3v-8h-6M3 15V5h11v8H7Z" />
                  <path d="M6 8h5" />
                </template>
                <template v-else-if="topic.id === 'question'">
                  <path
                    d="M9 17c0-3-4-3-4-7a7 7 0 0 1 14 0c0 4-4 4-4 7ZM9 20h6M10 23h4"
                  />
                </template>
                <template v-else-if="topic.id === 'information'">
                  <path
                    d="M12 6c-3-3-6-3-10-3v15c4 0 7 0 10 3 3-3 6-3 10-3V3c-4 0-7 0-10 3Zm0 0v15"
                  />
                </template>
                <template v-else>
                  <circle cx="8" cy="7" r="3" />
                  <circle cx="17" cy="8" r="2.5" />
                  <path
                    d="M2 20v-3a6 6 0 0 1 12 0v3Zm13-7a5 5 0 0 1 7 4v3h-5"
                  />
                </template>
              </svg>
              <h3>{{ topic.label }}</h3>
            </div>
            <h4>{{ topic.title }}</h4>
            <p>{{ topic.description }}</p>
          </article>
        </div>
      </div>
      <div class="community-destination">
        <RouterLink to="/community"
          >커뮤니티 둘러보기 <span aria-hidden="true">→</span></RouterLink
        >
      </div>
    </div>
  </section>
</template>

<style scoped>
.community-introduction {
  width: min(1120px, calc(100% - 112px));
  margin-inline: auto;
  padding-block: 14px 55px;
  color: #22252a;
  word-break: keep-all;
  scroll-margin-top: 30px;
}
.community-surface {
  border: 1px solid #eaf1e6;
  background: #f0f6ed;
  border-radius: 28px;
  padding: 52px 44px 37px;
}
.community-heading {
  text-align: center;
}
.community-eyebrow {
  font-size: var(--text-body);
  letter-spacing: 0.07em;
  color: #839082;
}
.community-heading h2 {
  font-size: clamp(27px, 2.7vw, 36px);
  line-height: 1.45;
  font-weight: 750;
  letter-spacing: -0.055em;
  margin: 18px 0 16px;
}
.community-heading > p {
  font-size: 16px;
  line-height: 1.9;
  color: #657460;
  letter-spacing: -0.025em;
}
.community-body {
  display: grid;
  grid-template-columns: minmax(0, 0.9fr) minmax(0, 1.25fr);
  gap: 24px;
  align-items: center;
  margin-top: 32px;
}
.community-ui {
  min-width: 0;
  border-radius: 17px;
  background: #fff;
  border: 1px solid #dfe7db;
  overflow: hidden;
}
.community-ui > p {
  font-size: var(--text-reading);
  color: #66765f;
  line-height: 1.8;
  padding: 18px 20px;
  border-top: 1px solid #edf2e9;
}
.community-topics {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 13px;
  margin-top: 0;
  transition:
    opacity 0.7s,
    transform 0.7s cubic-bezier(0.2, 0.7, 0.2, 1);
}
.community-topic {
  min-width: 0;
  border-radius: 15px;
  background: #fff;
  padding: 23px 24px 22px;
  box-shadow: 0 2px 10px #81977903;
}
.community-topic-label {
  display: flex;
  align-items: center;
  gap: 8px;
  color: #637f59;
}
.community-topic-label h3 {
  font-size: var(--text-reading);
  line-height: 1.6;
  letter-spacing: -0.02em;
  font-weight: 500;
}
.community-topic-label svg {
  flex-shrink: 0;
  width: 16px;
  height: 16px;
}
.community-topic h4 {
  font-size: var(--text-list-title);
  font-weight: 550;
  letter-spacing: -0.035em;
  line-height: 1.8;
  margin: 12px 0 5px;
}
.community-topic > p {
  font-size: 16px;
  line-height: 1.8;
  color: #697566;
  letter-spacing: -0.02em;
}
.community-destination {
  text-align: center;
  margin-top: 26px;
}
.community-destination > a {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: 12px;
  min-height: 46px;
  border: 1px solid #b1c2a8;
  padding: 10px 21px;
  border-radius: 999px;
  font-size: var(--text-body);
  font-weight: 550;
  color: #586a50;
  transition:
    transform 0.2s,
    background 0.2s;
}
.community-destination > a:hover {
  transform: translateY(-2px);
  background: #e7f0e1;
}
.community-destination > a:focus-visible {
  outline: 2px solid #6b885d;
  outline-offset: 5px;
}
@media (prefers-reduced-motion: no-preference) {
  .landing-reveal:not(.is-revealed) .reveal-content {
    opacity: 0.8;
    transform: translateY(22px);
  }
  .landing-reveal.is-revealed .reveal-content {
    opacity: 1;
    transform: none;
  }
}
@media (prefers-reduced-motion: reduce) {
  .community-introduction * {
    transition: none !important;
    animation: none !important;
  }
}
@media (max-width: 1024px) {
  .community-introduction {
    width: calc(100% - 72px);
  }
  .community-surface {
    padding: 42px 28px 32px;
  }
  .community-heading h2 {
    font-size: 31px;
  }
  .community-body {
    grid-template-columns: 1fr;
  }
  .community-ui {
    max-width: 560px;
    width: 100%;
    margin-inline: auto;
  }
  .community-topic {
    padding: 22px 20px;
  }
  .community-topic > p {
    font-size: 16px;
  }
}
@media (max-width: 767px) {
  .community-introduction {
    width: calc(100% - 40px);
    padding-block: 7px 35px;
  }
  .community-surface {
    border-radius: 21px;
    padding: 34px 20px 29px;
  }
  .community-eyebrow {
    font-size: var(--text-body);
  }
  .community-heading h2 {
    font-size: 25px;
    line-height: 1.5;
    margin: 16px 0 15px;
  }
  .community-heading > p {
    font-size: 16px;
    line-height: 1.9;
  }
  .community-wide-break {
    display: none;
  }
  .community-topics {
    grid-template-columns: 1fr;
    gap: 10px;
    margin-top: 25px;
  }
  .community-topic {
    padding: 21px 20px;
    border-radius: 13px;
  }
  .community-topic h4 {
    margin-top: 10px;
  }
  .community-topic > p {
    font-size: 16px;
    line-height: 1.85;
  }
  .community-destination {
    margin-top: 22px;
  }
  .community-destination > a {
    font-size: var(--text-body);
    min-height: 44px;
    padding: 10px 17px;
  }
}
@media (max-width: 359px) {
  .community-surface {
    padding: 32px 15px 27px;
  }
  .community-heading h2 {
    font-size: 22px;
  }
  .community-heading > p {
    font-size: 16px;
  }
  .community-topic {
    padding: 20px 17px;
  }
  .community-topic > p {
    font-size: 16px;
  }
}
</style>
