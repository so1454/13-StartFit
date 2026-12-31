<script setup>
import PendingPanel from "../components/common/PendingPanel.vue";
import { computed, ref, watch } from "vue";
import { useRoute } from "vue-router";
import { usePreview } from "../composables/usePreview";
import { api, apiError } from "../api/client";
import IdeaSkeleton from "../components/IdeaSkeleton.vue";
import ReportSource from "../components/ReportSource.vue";
import ReportEvidence from "../components/ReportEvidence.vue";
import ReportPrograms from "../components/ReportPrograms.vue";
import { reportDate, reportState, riskNames } from "../data/report";
import { useAuthStore } from "../stores/auth";
import ReportBrief from "../report/ReportBrief.vue";
import ReportVersionReview from "../report/ReportVersionReview.vue";
import { reportModel, scoring, evidenceText } from "../report/model";
import { highlightParts } from "../report/highlight.js";
import { splitHeadlineTwoLines } from "../report/versionReview.js";
const route = useRoute();
const auth = useAuthStore();
const { isPreview } = usePreview();
const report = ref(null);
const error = ref("");
const model = computed(
  () =>
    report.value &&
    reportModel(report.value, auth.user?.nickname || auth.user?.username || ""),
);
const risksSumHl = computed(() =>
  highlightParts(
    model.value?.pageSummaries?.risks,
    report.value?.market_tech_analysis?.highlights?.risks,
  ),
);
const riskLines = computed(() =>
  splitHeadlineTwoLines(model.value?.pageHeadlines?.risks || "리스크와 실행 계획"),
);
const methodLines = computed(() =>
  splitHeadlineTwoLines(model.value?.pageHeadlines?.method || "평가 방법과 자료 출처"),
);
const methodNumber = computed(() => (model.value?.versionReview ? "07" : "06"));
const ready = computed(
  () =>
    report.value?.status === "COMPLETED" &&
    report.value.track_b_status === "COMPLETED",
);
const idea = computed(() => report.value?.track_a_handoff?.idea);
const detailPath = computed(
  () =>
    "/ideas/" + report.value.idea_id + "?version=" + report.value.version_no,
);

const statusIcon = (r) =>
  r.status === "NO_GAP_FOUND"
    ? { sym: "✓", cls: "ok" }
    : r.status === "CONFIRMED_GAP" && r.severity === "HIGH"
      ? { sym: "▲", cls: "high" }
      : r.status === "CONFIRMED_GAP" && r.severity === "MEDIUM"
        ? { sym: "■", cls: "med" }
        : { sym: "●", cls: "review" };
const interpretations = (code) =>
  (report.value.market_tech_analysis?.risk_interpretations || []).filter(
    (r) => r.risk_type === code,
  );
let request = 0;
async function load() {
  const id = ++request;
  report.value = null;
  error.value = "";
  if (isPreview.value || route.name !== "report") return;
  try {
    const { data } = await api.get("/reports/" + route.params.id + "/");
    if (request === id) report.value = data;
  } catch (e) {
    if (request === id) error.value = apiError(e);
  }
}
watch(() => [route.params.id, isPreview.value], load, { immediate: true });
</script>
<template>
  <PendingPanel
    v-if="isPreview"
    title="평가 보고서"
    description="유사 기업·시장·기술 근거와 리스크·추천 결과를 같은 아이디어 버전으로 연결할 예정이에요."
  />
  <section v-else :class="ready ? 'paper' : 'container inner-page detail-page'">
    <RouterLink
      class="back-link"
      :to="
        report
          ? '/ideas/' + report.idea_id + '?version=' + report.version_no
          : '/ideas'
      "
      >← 내 아이디어</RouterLink
    >
    <div v-if="error" role="alert" class="panel empty-state">
      {{ error }} <button class="quiet-button" @click="load">다시 시도</button>
    </div>
    <IdeaSkeleton
      v-else-if="!report"
      layout="report"
      :rows="5"
      label="평가 보고서를 불러오고 있어요"
    />
    <template v-else>
      <div v-if="!ready" class="page-heading">
        <span class="eyebrow"
          >평가 보고서 · v{{ report.version_no }} ·
          {{ reportDate(report.created_at) }}</span
        >
        <h1>{{ report.idea_title }}</h1>
        <p v-if="idea">{{ idea.solution_summary }}</p>
        <p v-if="idea">
          {{ idea.target_customer }} · {{ idea.problem_statement }}
        </p>
      </div>
      <p v-if="!ready" role="status">
        {{ reportState(report) }} · 아직 최종 보고서가 준비되지 않았어요.
        <RouterLink :to="detailPath">진행 상태 및 재시도</RouterLink>
      </p>
      <div v-else class="results">
        <ReportBrief :key="report.id" :report="report" :model="model" />
        <ReportEvidence :report="report" :model="model" />
        <section id="risks" class="panel detail-panel">
          <span class="section-eyebrow coral">04 / 리스크와 실행 계획</span>
          <h2>
            <template v-for="(line, i) in riskLines" :key="i">
              <br v-if="i > 0" />{{ line }}
            </template>
          </h2>
          <p
            v-if="!report.result_available || !report.risk_assessments?.length"
          >
            진단 결과를 확인할 수 없어요.
          </p>
          <dl v-else class="detail-list">
            <div v-for="r in model.risks" :key="r.risk_type">
              <dt>{{ r.name }}</dt>
              <dd>
                <strong class="risk-status" :class="statusIcon(r).cls">
                  <span class="ico">{{ statusIcon(r).sym }}</span>
                  {{
                    r.status === "NO_GAP_FOUND"
                      ? "확인된 공백 없음"
                      : r.status === "CONFIRMED_GAP"
                        ? "리스크 " + r.label
                        : "판단 보류"
                  }}
                </strong>
                <p>{{ r.display_fact || r.evidence_fact }}</p>
                <p
                  v-for="h in interpretations(r.risk_type).slice(0, 1)"
                  :key="h.hypothesis_detail"
                  class="pill-row"
                >
                  <span class="pill pill-warn">주의</span>
                  <span>{{ h.hypothesis_detail }}</span>
                </p>
                <p v-if="r.action" class="pill-row">
                  <span class="pill pill-tip">실행 팁</span>
                  <span>{{ r.action }}</span>
                </p>
                <details v-if="r.questions?.length">
                  <summary>보완 질문</summary>
                  <p v-for="q in r.questions" :key="q">{{ q }}</p>
                </details>
              </dd>
            </div>
          </dl>
        </section>
        <section id="plan" class="panel detail-panel">
          <h2>실행 로드맵</h2>
          <p v-if="!report.result_available || report.recommendations == null">
            저장된 추천 결과를 확인할 수 없어요.
          </p>
          <p v-else-if="!report.recommendations.length">
            추천된 실행 과제가 없어요.
          </p>
          <dl v-else class="detail-list">
            <div v-for="(task, idx) in model.coreTasks" :key="task.task_key">
              <dt>
                우선순위 {{ idx + 1 }} ·
                {{ task.phase }}
              </dt>
              <dd>
                <strong>{{ task.title }}</strong>
                <p>{{ task.description }}</p>
                <p v-if="task.match_reason">
                  추천 이유 · {{ task.match_reason }}
                </p>
                <p v-if="task.deadline_note">{{ task.deadline_note }}</p>
                <template v-if="task.suggestion">
                  <p class="pill-row">
                    <span class="pill pill-tip">실행 팁</span>
                    <span>{{ task.suggestion.method }}</span>
                  </p>
                  <p class="pill-row">
                    <span class="pill pill-check">확인 포인트</span>
                    <span>{{ task.suggestion.observe }}</span>
                  </p>
                </template>
              </dd>
            </div>
          </dl>
          <p v-if="model.programTaskCount > 0" class="small muted">
            지원사업 공고 검토 {{ model.programTaskCount }}건은 아래
            <a href="#programs">지원사업</a> 섹션에 정리했습니다.
          </p>
          <RouterLink
            v-if="report.result_available"
            :to="'/reports/' + report.id + '/actions'"
            >맞춤 추천 보기 →</RouterLink
          >
          <aside class="page-summary summary-coral">
            <strong>리스크와 실행 계획 분석 요약</strong>
            <p>
              {{ risksSumHl.before
              }}<mark v-if="risksSumHl.match" class="hl-coral">{{
                risksSumHl.match
              }}</mark
              >{{ risksSumHl.after }}
            </p>
          </aside>
        </section>
        <ReportPrograms
          id="programs"
          :conclusion="model.pageSummaries.programs"
          :headline="model.pageHeadlines.programs"
          v-if="report.result_available"
          :key="report.id"
          :report="report"
        />
        <ReportVersionReview
          v-if="model.versionReview"
          :review="model.versionReview"
        />
        <section class="panel detail-panel" id="scores">
          <span class="section-eyebrow">{{ methodNumber }} / 평가 방법과 자료 출처</span>
          <h2>
            <template v-for="(line, i) in methodLines" :key="i">
              <br v-if="i > 0" />{{ line }}
            </template>
          </h2>
          <h3>영역별 평가 근거</h3>
          <dl class="detail-list">
            <div
              v-for="{ label, key, proof, weight } in model.scores"
              :key="key"
            >
              <dt>{{ label }} · {{ weight }}%</dt>
              <dd>
                {{
                  report.score_breakdown?.[key] == null
                    ? "근거 부족 · 보류"
                    : report.score_breakdown[key] + "점"
                }}
                <details v-if="proof.length">
                  <summary>{{ label }} 평가 근거</summary>
                  <div v-for="(r, i) in proof" :key="i">
                    <p>
                      <span v-if="r.risk_type" class="tag">{{
                        riskNames[r.risk_type]
                      }}</span>
                      {{ evidenceText(r) }}
                      <span v-if="r.impact">· {{ r.impact }}</span>
                    </p>
                    <p v-if="r.missing_evidence?.length">
                      추가 확인 · {{ r.missing_evidence.join(" · ") }}
                    </p>
                    <ReportSource
                      :source="report.track_a_handoff?.sources?.[r.source_ref]"
                    />
                  </div>
                </details>
                <span v-else class="small muted"> · 저장된 근거 없음</span>
              </dd>
            </div>
          </dl>
          <h3>점수 산출 기준</h3>
          <p v-for="line in scoring" :key="line">{{ line }}</p>
          <p v-if="model.calculation">
            {{
              model.scores
                .map((s) => s.value + " × " + s.weight + "%")
                .join(" + ")
            }}
            = {{ model.calculation }}
          </p>
          <h3>출처 및 분석 한계</h3>
          <p class="source-list">
            <span v-for="(name, i) in model.sources.split(' · ')" :key="i">{{
              name
            }}</span>
          </p>
          <p>
            {{ report.analysis_limitations || "기록된 분석 한계가 없어요." }}
          </p>
          <aside class="page-summary summary-blue">
            <strong>{{
              report.overall_score == null
                ? "종합점수가 보류된 이유와 다음 단계"
                : model.total + " · 점수 활용 안내"
            }}</strong>
            <p>
              {{ model.pendingExplain }}
            </p>
          </aside>
        </section>
        <nav aria-label="보고서 관련 작업">
          <RouterLink class="button button-primary" :to="detailPath"
            >아이디어 개선하기</RouterLink
          >
          <RouterLink
            class="button button-secondary"
            :to="
              '/ideas/' +
              report.idea_id +
              '/compare?target=' +
              report.version_no
            "
            >버전 비교</RouterLink
          >
          <RouterLink class="button button-secondary" to="/ideas"
            >보고서 이력</RouterLink
          >
        </nav>
      </div>
    </template>
  </section>
</template>
<style scoped>
.results :deep(:is(h1, h2, h3, h4)) {
  word-break: keep-all;
  overflow-wrap: anywhere;
  text-wrap: balance;
}
.source-list span {
  display: inline-block;
  max-width: 100%;
  overflow-wrap: anywhere;
}
.source-list span + span::before {
  content: "·";
  margin: 0 0.45em;
}
.paper {
  background-color: #fcfdfc;
  background-image: linear-gradient(
    to bottom,
    #ebf1fc 0%,
    #ebf1fc 380px,
    #fcfdfc 380px,
    #fcfdfc 100%
  );
  color: #22252a;
  color-scheme: light;
  --muted: #6e7582;
  --border: #e4e9f2;
  --lavender: #3d6cb9;
  --surface: #ffffff;
  --purple: #3d6cb9;
  --radius: 14px;
  padding: 18px max(5%, calc((100% - 1160px) / 2)) 68px;
  overflow-wrap: anywhere;
  letter-spacing: -0.02em;
  font-size: 16px;
}
.results :deep(.page-summary) {
  position: relative;
  background: transparent;
  border: none;
  border-top: 1.5px solid #dce4f0;
  border-radius: 0;
  padding: 20px 2px 4px;
  margin-top: 28px;
}
.results :deep(.page-summary::before) {
  content: "";
  position: absolute;
  top: -2px;
  left: 0;
  width: 56px;
  height: 3px;
  border-radius: 999px;
  background: #5e92e0;
}
.results :deep(.page-summary.summary-green::before) {
  background: #62c370;
}
.results :deep(.page-summary.summary-green strong) {
  color: #2f7d3e;
}
.results :deep(.page-summary.summary-coral::before) {
  background: #ff9270;
}
.results :deep(.page-summary.summary-coral strong) {
  color: #c94d2c;
}
.results :deep(.page-summary.summary-blue::before) {
  background: #5e92e0;
}
.results :deep(.page-summary strong) {
  color: #3d6cb9;
  font-size: 20px;
  font-weight: 700;
  display: block;
  margin-bottom: 8px;
}
.results :deep(.page-summary p) {
  color: #22252a;
  font-size: 16px;
  font-weight: 400;
  line-height: 1.68;
  margin: 0;
}
.results :deep(.page-summary mark) {
  font-weight: 700;
}
.results :deep(.hl-blue),
.results :deep(.hl-green),
.results :deep(.hl-coral) {
  color: #22252a;
  padding: 0 2px;
}
.results :deep(.hl-blue) {
  background: linear-gradient(transparent 38%, #bcd3f7 38%, #bcd3f7 94%, transparent 94%);
}
.results :deep(.hl-green) {
  background: linear-gradient(transparent 36%, #c8f6b8 36%, #c8f6b8 94%, transparent 94%);
}
.results :deep(.hl-coral) {
  background: linear-gradient(
    transparent 40%,
    rgba(255, 146, 112, 0.42) 40%,
    rgba(255, 146, 112, 0.42) 94%,
    transparent 94%
  );
}
.risk-status {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  padding: 3px 10px;
  border-radius: 999px;
  font-size: var(--text-body);
}
.risk-status.high {
  background: #ff9270;
  color: #22252a;
}
.risk-status.med {
  background: #ffe6dd;
  color: #a83a1c;
}
.risk-status.review {
  background: #bcd3f7;
  color: #1f3a66;
}
.risk-status.ok {
  background: #c8f6b8;
  color: #1e5429;
}
.pill-row {
  display: flex;
  align-items: baseline;
  gap: 8px;
  color: #22252a !important;
}
.pill {
  flex: none;
  display: inline-block;
  padding: 2px 10px;
  border-radius: 999px;
  font-size: var(--text-body);
  font-weight: 700;
  background: #ffffff;
  line-height: 1.45;
}
.pill-warn {
  border: 1.5px solid #ff9270;
  color: #c94d2c;
}
.pill-tip {
  border: 1.5px solid #bcd3f7;
  color: #2f5ea8;
}
.pill-check {
  border: 1.5px solid #8ad974;
  color: #286b35;
}
.paper .back-link {
  display: inline-block;
  margin: 0;
  font-size: var(--text-body);
  color: #6e7582;
}
.results :deep(.takeaway) {
  border-left: 4px solid #bcd3f7;
  background: #f4f7fc;
  border-radius: 12px;
  padding: 18px 22px;
  margin-top: 24px;
  font-size: 16px;
}
.results {
  line-height: 1.7;
}
.results :deep(.detail-panel) {
  background: linear-gradient(
    to bottom,
    #ebf1fc 0%,
    #ebf1fc 30%,
    #fcfdfc 30%,
    #fcfdfc 100%
  );
  border: 1px solid #e4e9f2;
  box-shadow: none;
  border-radius: 20px;
  padding: 32px 34px;
  margin: 26px 0;
}
.results :deep(.detail-panel h2) {
  font-size: 24px;
  line-height: 1.3;
  margin-bottom: 18px;
  font-weight: 750;
  color: #22252a;
}
.results :deep(.section-eyebrow) {
  display: block;
  font-size: var(--text-body);
  font-weight: 700;
  color: #3d6cb9;
  margin-bottom: 6px;
}
.results :deep(.section-eyebrow.coral) {
  color: #c94d2c;
}
.results :deep(.section-eyebrow.green) {
  color: #2f7d3e;
}
.results :deep(.detail-panel p) {
  margin: 10px 0;
  color: #3a3f47;
  line-height: 1.72;
}
.results :deep(.detail-panel a),
.results :deep(summary) {
  cursor: pointer;
  text-decoration: underline;
  text-underline-offset: 4px;
}
.results :deep(details) {
  margin: 12px 0;
}
.results :deep(.detail-panel article) {
  background: #ffffff;
  border: 1px solid #e4e9f2;
  border-radius: 16px;
  padding: 18px 22px;
  margin: 12px 0;
}
.results :deep(.detail-panel h3) {
  margin: 22px 0 10px;
  font-size: 18px;
  color: #22252a;
}
.results :deep(.detail-list > div) {
  display: grid;
  grid-template-columns: 1fr;
  padding: 18px 22px;
  margin: 12px 0;
  background: #ffffff;
  border: 1px solid #e4e9f2;
  border-radius: 16px;
  gap: 8px;
}
.results :deep(dt) {
  font-size: 15px;
  font-weight: 700;
  color: #22252a;
}
.results :deep(dd) {
  font-size: 15px;
  white-space: normal;
  min-width: 0;
  margin: 0;
  text-align: left;
}
.results :deep(.tag) {
  background: #ebf1fc;
  color: #1f3a66;
  border: 0;
  border-radius: 999px;
  padding: 3px 9px;
}
.results :deep(.quiet-button) {
  padding: 8px 16px;
  min-height: 40px;
  justify-content: center;
}
.results :deep(.quiet-button),
nav .button {
  color: #22252a;
  border: 1px solid #d5ddea;
  background: #ffffff;
  border-radius: 999px;
}
nav .button-primary {
  background: #2c3037;
  border-color: #2c3037;
  color: #ffffff;
}
nav {
  margin-top: 32px;
  display: flex;
  flex-wrap: wrap;
  gap: 12px;
}
@media (max-width: 700px) {
  .results :deep(.detail-list > div) {
    grid-template-columns: 1fr;
    gap: 8px;
  }
  .paper {
    font-size: 15px;
  }
  .results :deep(.detail-panel) {
    padding: 25px 0;
  }
}
</style>
