<script setup>
import UiScreenshot from "./UiScreenshot.vue";
import { uiScreens } from "../../landing/uiScreens";
const previews = [
  uiScreens.reportMarket,
  uiScreens.reportSummary,
  uiScreens.reportPatents,
];
const chapters = [
  { title: "종합 요약", detail: "내 아이디어의 준비 수준과 강점" },
  { title: "시장과 고객", detail: "수요 흐름과 고객·사업모델 검토" },
  { title: "기업·특허", detail: "유사 기업과 선행 기술 비교" },
  { title: "리스크와 실행 계획", detail: "보완할 부분과 먼저 해볼 일" },
  { title: "추천 지원사업", detail: "현재 단계에 맞는 공고와 신청 조건" },
  { title: "버전 변화·평가 근거", detail: "개선 전후의 변화와 자료 출처" },
];
</script>

<template>
  <div class="report-showcase" aria-label="분석 보고서 세 장과 주요 목차">
    <div class="report-preview-art">
      <div class="report-spread">
        <div
          v-for="(page, index) in previews"
          :key="page.src"
          class="report-sheet"
          :class="'sheet-' + index"
        >
          <UiScreenshot :shot="page" />
        </div>
      </div>
      <div class="report-preview-labels" aria-label="미리보기 구성">
        <span>종합 요약</span><span>시장과 고객</span><span>기업·특허</span>
      </div>
    </div>
    <div class="report-contents">
      <p class="report-contents-kicker">아이디어의 현재부터, 다음 행동까지</p>
      <h3>이런 내용을<br />확인할 수 있어요.</h3>
      <ul>
        <li v-for="chapter in chapters" :key="chapter.title">
          <span class="chapter-mark" aria-hidden="true">✓</span>
          <div>
            <strong>{{ chapter.title }}</strong>
            <p>{{ chapter.detail }}</p>
          </div>
        </li>
      </ul>
    </div>
  </div>
</template>

<style scoped>
.report-showcase {
  display: grid;
  grid-template-columns: minmax(0, 1.35fr) minmax(0, 1fr);
  gap: 48px;
  align-items: center;
  text-align: left;
  color: #22252a;
}
.report-preview-art {
  min-width: 0;
}
.report-spread {
  position: relative;
  width: 100%;
  aspect-ratio: 1.25;
  isolation: isolate;
}
.report-spread::before {
  content: "";
  position: absolute;
  inset: 15% 1% 0;
  border-radius: 50%;
  background: #e5eefb;
  filter: blur(20px);
  z-index: -1;
}
.report-sheet {
  position: absolute;
  width: 42%;
  left: 29%;
  top: 7%;
  border: 1px solid #dce4ef;
  border-radius: 10px;
  background: #fff;
  box-shadow: 0 20px 38px #52667e20;
  overflow: hidden;
}
.sheet-0 {
  transform: translate(-54%, 11%) rotate(-10deg);
  z-index: 1;
}
.sheet-1 {
  z-index: 3;
  width: 68%;
  left: 16%;
  top: 25%;
}
.sheet-2 {
  transform: translate(54%, 11%) rotate(10deg);
  z-index: 2;
}
.report-preview-labels {
  display: flex;
  gap: 9px;
  flex-wrap: wrap;
  justify-content: center;
  margin-top: 8px;
}
.report-preview-labels span {
  border: 1px solid #d9e3f1;
  padding: 6px 11px;
  border-radius: 999px;
  background: #fcfdfc;
  font-size: var(--text-reading);
  color: #607994;
}
.report-contents-kicker {
  font-size: var(--text-reading);
  color: #617a95;
  line-height: 1.8;
}
.report-contents h3 {
  font-size: 30px;
  letter-spacing: -0.05em;
  line-height: 1.45;
  margin: 12px 0 24px;
}
.report-contents ul {
  padding: 0;
  margin: 0;
  list-style: none;
  display: grid;
  gap: 17px;
}
.report-contents li {
  display: flex;
  align-items: flex-start;
  gap: 12px;
}
.chapter-mark {
  width: 22px;
  height: 22px;
  display: grid;
  place-items: center;
  flex-shrink: 0;
  background: #eaf3e3;
  color: #69865a;
  border-radius: 7px;
  font-size: var(--text-body);
  margin-top: 3px;
}
.report-contents strong {
  font-size: var(--text-list-title);
  font-weight: 650;
}
.report-contents li p {
  font-size: var(--text-reading);
  text-wrap: pretty;
  color: #697986;
  line-height: 1.7;
  margin-top: 3px;
}
@media (max-width: 1024px) {
  .report-showcase {
    grid-template-columns: 1fr;
    gap: 38px;
  }
  .report-preview-art {
    max-width: 660px;
    width: 100%;
    margin-inline: auto;
  }
  .report-contents ul {
    grid-template-columns: 1fr 1fr;
    gap: 22px 24px;
  }
  .report-contents h3 br {
    display: none;
  }
}
@media (max-width: 767px) {
  .report-showcase {
    gap: 32px;
  }
  .report-spread {
    aspect-ratio: 1.2;
  }
  .report-sheet {
    border-radius: 6px;
  }
  .report-preview-labels {
    gap: 6px;
  }
  .report-preview-labels span {
    padding: 5px 9px;
  }
  .report-contents h3 {
    font-size: 25px;
    margin-bottom: 22px;
  }
  .report-contents ul {
    grid-template-columns: 1fr;
    gap: 17px;
  }
}
</style>
