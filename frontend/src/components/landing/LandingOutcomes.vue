<script setup>
import ReportPreviewGallery from "./ReportPreviewGallery.vue";
import LandingCommunity from "./LandingCommunity.vue";
import { analysisSources } from "../../landing/outcomes";
import UiScreenshot from "./UiScreenshot.vue";
import { uiScreens } from "../../landing/uiScreens";
</script>

<template>
  <div class="landing-outcomes">
    <section
      id="report-preview"
      class="outcome-section report-section landing-reveal"
      aria-labelledby="report-preview-title"
    >
      <div class="outcome-container">
        <div class="outcome-heading centered">
          <span class="outcome-eyebrow"><i></i> THE RESULT OF YOUR IDEA</span>
          <h2 id="report-preview-title">
            내 아이디어는<br class="small-break" />
            어떤 결과를 만나게 될까요?
          </h2>
          <p>
            유사 기업 분석부터 리스크 진단, 맞춤 실행 과제까지<br
              class="wide-break"
            />
            하나의 보고서에서 확인할 수 있어요.
          </p>
        </div>
        <figure class="report-preview-surface reveal-content">
          <ReportPreviewGallery />
        </figure>
        <div class="report-bottom-note">
          <span>막연했던 아이디어가, 다음 행동이 보이는 기록으로.</span
          ><RouterLink to="/ideas" class="outcome-link"
            >내 보고서 확인하기 <span aria-hidden="true">↗</span></RouterLink
          >
        </div>
      </div>
    </section>

    <section
      id="analysis-sources"
      class="outcome-section sources-section landing-reveal"
      aria-labelledby="analysis-sources-title"
    >
      <div class="outcome-container">
        <div class="sources-heading">
          <div class="outcome-heading">
            <span class="outcome-eyebrow"
              ><i></i> EVIDENCE, NOT JUST AN ANSWER</span
            >
            <h2 id="analysis-sources-title">
              감이 아닌,<br />데이터로 시작하는 창업.
            </h2>
          </div>
          <p class="sources-introduction">
            실제 기업 정보와 시장 동향, 특허, 공시,<br class="wide-break" />
            창업지원사업 데이터를 기반으로 아이디어를 분석해요.
          </p>
        </div>
        <div
          class="source-flow reveal-content"
          aria-label="데이터 출처와 분석 활용 흐름"
        >
          <div class="source-flow-labels" aria-hidden="true">
            <span>어디에서 온 데이터인가요?</span
            ><span>어떤 근거를 살펴보나요?</span
            ><span>무엇을 알 수 있나요?</span>
          </div>
          <div
            v-for="source in analysisSources"
            :key="source.name"
            class="source-flow-row"
            :class="'source-' + source.tone"
          >
            <div class="source-identity">
              <div class="source-logo">
                <img
                  :src="source.logo"
                  alt=""
                  loading="lazy"
                  decoding="async"
                />
              </div>
              <div>
                <h3>{{ source.name }}</h3>
                <p>{{ source.type }}</p>
              </div>
            </div>
            <p class="source-evidence">{{ source.evidence }}</p>
            <div class="source-result">
              <span class="flow-arrow" aria-hidden="true">→</span
              ><span>{{ source.result }}</span>
            </div>
          </div>
        </div>
        <div class="evidence-principles">
          <p>
            <span class="principle-mark" aria-hidden="true">✓</span
            ><strong>근거와 출처를 함께</strong
            ><span>확인한 자료를 바탕으로 해석해요.</span>
          </p>
          <p>
            <span class="principle-mark" aria-hidden="true">…</span
            ><strong>모르는 것은 미확인으로</strong
            ><span>근거가 부족한 부분은 따로 구분해요.</span>
          </p>
        </div>
        <p class="source-footnote">
          데이터 확보·조회 상태에 따라 활용 범위가 달라져요. 검색 관심도는 상대
          지표이며, 특허 비교는 선행 기술을 검토하는 참고 자료예요.
        </p>
      </div>
    </section>

    <LandingCommunity />
    <section
      id="idea-improvement"
      class="outcome-section improvement-section landing-reveal"
      aria-labelledby="idea-improvement-title"
    >
      <div class="outcome-container">
        <div class="outcome-heading centered">
          <span class="outcome-eyebrow"><i></i> A BETTER NEXT VERSION</span>
          <h2 id="idea-improvement-title">
            한 번의 분석으로<br class="small-break" />
            끝나지 않으니까.
          </h2>
          <p>
            발견한 문제를 보완하고 다시 분석해 보세요.<br />달라진 아이디어와
            평가 결과를 비교할 수 있어요.
          </p>
        </div>
        <div class="version-workspace reveal-content">
          <div class="version-summary">
            <p class="version-summary-label">
              아이디어를 보완하고, 다시 분석하면
            </p>
            <div
              class="version-score-change"
              aria-label="첫 평가 68점에서 다음 평가 84점으로 변화"
            >
              <span
                ><small>VERSION 1</small><strong>68<em>점</em></strong></span
              >
              <span class="version-score-arrow" aria-hidden="true">→</span>
              <span
                ><small>VERSION 2</small><strong>84<em>점</em></strong></span
              >
            </div>
            <p>
              시제품을 만들고 기술·가격 가정을 확인한 뒤,<br
                class="wide-break"
              />어떤 영역이 달라졌는지 함께 살펴볼 수 있어요.
            </p>
          </div>
          <div class="version-ui-captures">
            <UiScreenshot :shot="uiScreens.version" />
            <UiScreenshot
              class="version-input-capture"
              :shot="uiScreens.versionInputs"
            />
            <table class="version-mobile">
              <caption>
                영역별 변화 (점)
              </caption>
              <thead>
                <tr>
                  <th>평가 영역</th>
                  <th>v1</th>
                  <th>v2</th>
                </tr>
              </thead>
              <tbody>
                <tr>
                  <th scope="row">시장성</th>
                  <td>50</td>
                  <td>50</td>
                </tr>
                <tr>
                  <th scope="row">차별성</th>
                  <td>100</td>
                  <td>100</td>
                </tr>
                <tr>
                  <th scope="row">기술 준비도</th>
                  <td>50</td>
                  <td>75</td>
                </tr>
                <tr>
                  <th scope="row">사업모델 구체성</th>
                  <td>50</td>
                  <td>100</td>
                </tr>
                <tr>
                  <th scope="row">실행 준비도</th>
                  <td>75</td>
                  <td>100</td>
                </tr>
              </tbody>
            </table>
            <dl class="version-mobile">
              <dt>시제품</dt>
              <dd>미보유 → 보유</dd>
              <dt>기술 검증</dt>
              <dd>미시험 → 기본 시험 완료, 제한적 점검만 남음</dd>
              <dt>가격 반응</dt>
              <dd>미검증 → 가격 검증 완료</dd>
            </dl>
          </div>
          <p class="version-meaning">
            점수의 변화와 함께, 바꾼 입력과 아직 확인할 부분까지 기록으로
            남아요.
          </p>
        </div>
        <div class="improvement-footer">
          <p>다음 버전은, 지금의 질문에서 시작돼요.</p>
          <RouterLink to="/ideas" class="outcome-link"
            >내 아이디어 이어보기 <span aria-hidden="true">↗</span></RouterLink
          >
        </div>
      </div>
    </section>
  </div>
</template>

<style scoped>
.landing-outcomes {
  color: var(--ink, #22252a);
  --muted: #77817e;
  --line: #e2e8e3;
  word-break: keep-all;
  overflow-wrap: break-word;
}
.outcome-container {
  width: min(1120px, calc(100% - 112px));
  margin-inline: auto;
}
.outcome-section {
  padding-block: 105px;
  scroll-margin-top: 30px;
}
.outcome-heading h2 {
  font-size: clamp(29px, 3.1vw, 41px);
  line-height: 1.45;
  letter-spacing: -0.055em;
  font-weight: 750;
  margin: 18px 0;
}
.outcome-heading > p,
.sources-introduction {
  font-size: 16px;
  line-height: 1.95;
  color: var(--muted);
  letter-spacing: -0.025em;
}
.outcome-eyebrow {
  display: flex;
  gap: 9px;
  align-items: center;
  font-size: var(--text-body);
  letter-spacing: 0.12em;
  font-weight: 600;
  color: #839086;
}
.outcome-eyebrow i {
  display: inline-block;
  width: 22px;
  height: 5px;
  border-radius: 4px;
  background: #bcd3f7;
}
.centered {
  text-align: center;
}
.centered > .outcome-eyebrow {
  justify-content: center;
}
.small-break {
  display: none;
}
.report-section {
  background: linear-gradient(180deg, #fcfdfc 0%, #f2f6fc 62%, #fcfdfc 100%);
  padding-top: 125px;
}
.report-preview-surface {
  margin: 43px 0 0;
  position: relative;
}
.report-preview-surface > img {
  display: block;
  width: 100%;
  height: auto;
  border: 1px solid #dfe6ef;
  border-radius: 22px;
  box-shadow: 0 22px 60px #5168820c;
}
.report-preview-surface figcaption {
  display: flex;
  gap: 7px;
  align-items: flex-start;
  justify-content: center;
  font-size: var(--text-body);
  line-height: 1.8;
  color: #87939f;
  margin-top: 17px;
}
.example-dot {
  height: 5px;
  width: 5px;
  background: #a4b9d4;
  border-radius: 50%;
  flex-shrink: 0;
  margin-top: 6px;
}
.report-bottom-note {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 22px;
  margin-top: 25px;
}
.report-bottom-note > span {
  color: #778585;
  font-size: var(--text-reading);
  line-height: 1.8;
}
.outcome-link {
  display: inline-flex;
  align-items: center;
  justify-content: space-between;
  gap: 25px;
  min-height: 44px;
  border-bottom: 1px solid #98a69a;
  font-size: var(--text-body);
  line-height: 1.8;
  font-weight: 550;
  color: #526354;
  text-decoration: none;
  transition:
    transform 0.2s,
    color 0.2s;
  flex-shrink: 0;
}
.outcome-link > span {
  font-size: 19px;
  font-weight: 400;
}
.outcome-link:hover {
  color: #253e2c;
  transform: translateX(3px);
}
.outcome-link:focus-visible {
  outline: 2px solid #465c47;
  outline-offset: 6px;
}
.sources-section {
  padding-top: 100px;
  padding-bottom: 105px;
}
.sources-heading {
  display: grid;
  grid-template-columns: 1.1fr 1fr;
  align-items: end;
  gap: 60px;
  margin-bottom: 38px;
}
.sources-heading .outcome-heading h2 {
  margin-bottom: 0;
}
.sources-heading .outcome-eyebrow i {
  background: #c8f6b8;
}
.sources-introduction {
  padding-bottom: 5px;
}
.source-flow {
  border-top: 1px solid #cfd9d3;
}
.source-flow-labels,
.source-flow-row {
  display: grid;
  grid-template-columns: 1.15fr 1fr 0.85fr;
  column-gap: 27px;
  align-items: center;
}
.source-flow-labels {
  padding: 17px 0;
  color: #626f65;
  font-size: var(--text-body);
  border-bottom: 1px solid var(--line);
}
.source-flow-row {
  padding: 23px 0;
  border-bottom: 1px solid var(--line);
  --source-accent: #ff9270;
  --source-tint: #fff0eb;
  --source-ink: #98644e;
}
.source-green {
  --source-accent: #c8f6b8;
  --source-tint: #f0f8eb;
  --source-ink: #6d885c;
}
.source-blue {
  --source-accent: #bcd3f7;
  --source-tint: #edf3ff;
  --source-ink: #6682a7;
}
.source-identity {
  display: flex;
  gap: 14px;
  align-items: center;
  min-width: 0;
}
.source-logo {
  width: 78px;
  height: 46px;
  flex-shrink: 0;
  display: grid;
  place-items: center;
  background: #fff;
  border: 1px solid #e6ece5;
  border-radius: 9px;
  padding: 8px;
}
.source-logo img {
  display: block;
  width: 100%;
  height: 100%;
  max-height: 28px;
  object-fit: contain;
}
.source-identity > div:last-child {
  min-width: 0;
}
.source-coral:first-of-type .source-logo img {
  width: 28px;
}
.source-identity > i {
  width: 8px;
  height: 25px;
  border-radius: 5px;
  background: var(--source-accent);
  flex-shrink: 0;
}
.source-identity h3 {
  font-size: var(--text-list-title);
  font-weight: 650;
  letter-spacing: -0.035em;
  line-height: 1.5;
}
.source-identity p {
  font-size: var(--text-reading);
  color: #657365;
  line-height: 1.8;
  margin-top: 4px;
}
.source-evidence {
  font-size: 16px;
  line-height: 1.8;
  color: #7e8982;
}
.source-result {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
}
.flow-arrow {
  color: #afb9b1;
  font-size: 20px;
  font-weight: 400;
}
.source-result > span:last-child {
  color: var(--source-ink);
  background: var(--source-tint);
  padding: 9px 14px;
  font-size: var(--text-reading);
  border-radius: 7px;
  line-height: 1.7;
  min-width: 172px;
  text-align: center;
}
.evidence-principles {
  display: flex;
  gap: 50px;
  margin-top: 30px;
}
.evidence-principles > p {
  display: grid;
  grid-template-columns: 22px 1fr;
  gap: 4px 8px;
  align-items: center;
}
.principle-mark {
  grid-row: span 2;
  width: 21px;
  height: 24px;
  color: #76996a;
  background: #f0f7eb;
  border-radius: 6px;
  display: grid;
  place-items: center;
  font-size: var(--text-body);
}
.evidence-principles strong {
  font-size: var(--text-list-title);
  font-weight: 550;
  color: #667763;
}
.evidence-principles p > span:last-child {
  font-size: var(--text-reading);
  line-height: 1.7;
  color: #657462;
}
.source-footnote {
  font-size: var(--text-reading);
  line-height: 1.9;
  color: #69786b;
  margin-top: 23px;
}
.improvement-section {
  background: linear-gradient(180deg, #fcfdfc, #f4f9f0 65%, #fcfdfc);
  padding-top: 98px;
  padding-bottom: 72px;
}
.improvement-section .outcome-eyebrow i {
  background: #ff9270;
}
.version-workspace {
  margin-top: 43px;
}
.version-summary {
  text-align: center;
  margin: 0 0 32px;
}
.version-summary-label {
  color: #64735f;
  font-size: var(--text-reading);
}
.version-score-change {
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 36px;
  margin: 23px 0;
}
.version-score-change > span {
  display: grid;
  gap: 4px;
}
.version-score-change small {
  font-size: var(--text-body);
  color: #6a7b8d;
  letter-spacing: 0.06em;
}
.version-score-change strong {
  font-size: 60px;
  line-height: 1.2;
  font-weight: 750;
  color: #6585b3;
}
.version-score-change > span:last-child strong {
  color: #4c7540;
}
.version-score-change em {
  font-size: 20px;
  font-style: normal;
  margin-left: 5px;
}
.version-score-change .version-score-arrow {
  color: #8d9e85;
  font-size: 32px;
}
.version-summary > p:last-child {
  color: #667560;
  font-size: 17px;
  line-height: 1.85;
}
.version-ui-captures {
  border: 1px solid #dfe6ef;
  border-radius: 22px;
  background: #fff;
  padding: 24px;
  display: grid;
  gap: 20px;
  overflow: hidden;
}
.version-input-capture {
  border-top: 1px solid #e6edf5;
}
.version-mobile {
  display: none;
}
.version-meaning {
  text-align: center;
  font-size: 16px;
  line-height: 1.85;
  color: #65765e;
  margin-top: 25px;
}
.improvement-footer {
  text-align: center;
  margin-top: 35px;
}
.improvement-footer > p {
  font-size: var(--text-reading);
  line-height: 1.8;
  color: #84907f;
  margin-bottom: 13px;
}
.improvement-footer .outcome-link {
  gap: 32px;
}
.reveal-content {
  transition:
    transform 0.7s cubic-bezier(0.2, 0.7, 0.2, 1),
    opacity 0.7s;
}
@media (prefers-reduced-motion: no-preference) {
  .landing-reveal:not(.is-revealed) .reveal-content {
    transform: translateY(22px);
    opacity: 0.8;
  }
  .landing-reveal.is-revealed .reveal-content {
    transform: none;
    opacity: 1;
  }
}
@media (prefers-reduced-motion: reduce) {
  .landing-outcomes * {
    animation: none !important;
    transition: none !important;
    scroll-behavior: auto !important;
  }
}
@media (max-width: 1024px) {
  .outcome-container {
    width: calc(100% - 72px);
  }
  .outcome-section {
    padding-block: 85px;
  }
  .outcome-heading h2 {
    font-size: 33px;
  }
  .sources-heading {
    gap: 30px;
    grid-template-columns: 1fr 1fr;
  }
  .source-flow-labels,
  .source-flow-row {
    grid-template-columns: 1.2fr 0.85fr 0.95fr;
    gap: 18px;
  }
  .source-identity {
    gap: 10px;
  }
  .source-result > span:last-child {
    min-width: 0;
    padding: 9px 10px;
  }
  .source-evidence {
    font-size: 16px;
  }
  .evidence-principles {
    gap: 30px;
  }
}
@media (max-width: 767px) {
  .outcome-container {
    width: calc(100% - 40px);
  }
  .outcome-section {
    padding-block: 66px;
  }
  .outcome-heading h2 {
    font-size: 27px;
    line-height: 1.5;
    margin: 15px 0;
  }
  .outcome-eyebrow {
    font-size: var(--text-body);
    letter-spacing: 0.1em;
    gap: 7px;
  }
  .outcome-eyebrow i {
    width: 16px;
    height: 4px;
  }
  .outcome-heading > p,
  .sources-introduction {
    font-size: 16px;
    line-height: 1.9;
  }
  .small-break {
    display: block;
  }
  .wide-break {
    display: none;
  }
  .report-preview-surface {
    margin-top: 30px;
  }
  .report-preview-surface figcaption {
    font-size: var(--text-body);
    justify-content: flex-start;
    margin-top: 14px;
  }
  .report-preview-surface > img {
    border-radius: 15px;
  }
  .report-bottom-note {
    flex-direction: column;
    align-items: flex-start;
    gap: 10px;
    margin-top: 20px;
  }
  .outcome-link {
    font-size: var(--text-body);
    gap: 30px;
  }
  .sources-heading {
    grid-template-columns: 1fr;
    gap: 19px;
    margin-bottom: 27px;
  }
  .sources-heading h2 > br {
    display: none;
  }
  .sources-heading .outcome-heading h2 {
    max-width: 370px;
  }
  .sources-introduction {
    padding: 0;
    max-width: 460px;
  }
  .source-flow-labels {
    display: none;
  }
  .source-flow-row {
    grid-template-columns: 1fr 1fr;
    padding: 20px 0;
    gap: 13px 14px;
  }
  .source-identity {
    grid-column: 1/-1;
    align-items: flex-start;
  }
  .source-identity > i {
    width: 5px;
    height: 21px;
    margin-top: 3px;
  }
  .source-identity p {
    line-height: 1.8;
    margin-top: 3px;
  }
  .source-evidence {
    padding-left: 15px;
    font-size: 16px;
  }
  .source-result {
    gap: 7px;
    justify-content: flex-end;
  }
  .flow-arrow {
    font-size: 16px;
  }
  .source-result > span:last-child {
    padding: 7px 9px;
    line-height: 1.8;
  }
  .evidence-principles {
    flex-direction: column;
    gap: 18px;
    margin-top: 25px;
  }
  .source-footnote {
    line-height: 1.9;
    margin-top: 22px;
  }
  .version-workspace {
    margin-top: 30px;
  }
  .version-meaning {
    padding: 22px 0 0;
    font-size: 16px;
    gap: 8px;
  }
  .version-meaning > span:first-child {
    font-size: 19px;
  }
  .improvement-footer {
    margin-top: 28px;
  }
  .version-ui-captures {
    padding: 12px;
    border-radius: 16px;
    gap: 14px;
  }
  .version-summary > p:last-child {
    font-size: 16px;
  }
  .version-score-change {
    gap: 24px;
  }
  .version-score-change strong {
    font-size: 48px;
  }
  .report-section {
    padding-top: 74px;
  }
}
@media (max-width: 767px) {
  .version-ui-captures .ui-screenshot {
    display: none;
  }
  .version-mobile {
    font-size: var(--text-body);
    line-height: 1.6;
    font-variant-numeric: tabular-nums;
    color: var(--ink);
  }
  table.version-mobile {
    display: table;
    width: 100%;
    border-collapse: collapse;
    text-align: right;
  }
  .version-mobile caption,
  .version-mobile th,
  .version-mobile td {
    padding: 7px 4px;
  }
  .version-mobile caption,
  .version-mobile th:first-child {
    text-align: left;
  }
  .version-mobile caption {
    font-weight: 700;
  }
  .version-mobile thead {
    background: var(--surface-soft);
  }
  .version-mobile th {
    font-weight: 500;
  }
  .version-mobile td:last-child {
    color: var(--blue-ink);
    font-weight: 700;
  }
  dl.version-mobile {
    display: grid;
    grid-template-columns: auto 1fr;
    gap: 10px 14px;
    margin: 0;
    padding: 16px 4px 4px;
    border-top: 1px solid var(--border);
    word-break: keep-all;
    overflow-wrap: anywhere;
  }
  .version-mobile dt {
    font-weight: 600;
  }
  .version-mobile dd {
    margin: 0;
  }
}
@media (max-width: 359px) {
  .outcome-heading h2 {
    font-size: 24px;
  }
  .outcome-heading > p,
  .sources-introduction {
    font-size: 16px;
  }
  .source-flow-row {
    grid-template-columns: 1fr;
    gap: 10px;
  }
  .source-identity {
    grid-column: 1;
  }
  .source-result {
    justify-content: flex-start;
    padding-left: 15px;
  }
  .source-evidence {
    font-size: 16px;
  }
  .version-meaning {
    font-size: 16px;
  }
}
</style>
