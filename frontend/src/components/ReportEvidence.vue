<script setup>
import { computed } from "vue";
import ReportSource from "./ReportSource.vue";
import { reportCompanies, similarity } from "../data/companies";
import { highlightParts } from "../report/highlight.js";
import { splitHeadlineTwoLines } from "../report/versionReview.js";
const props = defineProps({ report: Object, model: Object });
const marketLines = computed(() =>
  splitHeadlineTwoLines(props.model.pageHeadlines?.market || "시장과 고객"),
);
const landscapeLines = computed(() =>
  splitHeadlineTwoLines(props.model.pageHeadlines?.landscape || "경쟁 환경과 선행 특허"),
);
const bmSummaryHl = computed(() =>
  highlightParts(
    props.model.bmSummary,
    props.report?.market_tech_analysis?.highlights?.bm_summary,
  ),
);
const marketSumHl = computed(() =>
  highlightParts(
    props.model.pageSummaries.market,
    props.report?.market_tech_analysis?.highlights?.market,
  ),
);
const landscapeSumHl = computed(() =>
  highlightParts(
    props.model.pageSummaries.landscape,
    props.report?.market_tech_analysis?.highlights?.landscape,
  ),
);
const companies = computed(() => reportCompanies(props.report));
const snapshot = computed(() => props.report.track_a_handoff || {});
const sources = computed(() => snapshot.value.sources || {});
const market = computed(() => props.report.market_tech_analysis || {});
const trend = computed(() => props.report.trend_snapshot);
const companyFacts = computed(() =>
  Object.fromEntries(
    (market.value.verified_facts || []).map((f) => [f.source_ref, f.text]),
  ),
);
const bmRows = computed(() => [
  { key: "solution_summary", label: "아이디어", metric: props.model.bmMetrics.solution },
  { key: "target_customer", label: "목표 고객", metric: props.model.bmMetrics.target_customer },
  { key: "problem_statement", label: "고객 문제", metric: props.model.bmMetrics.problem },
  { key: "revenue_model", label: "수익모델", metric: props.model.bmMetrics.revenue_model },
]);
const checks = computed(() => (market.value.analytical_hypotheses || []).slice(0, 3));
const statusLabels = {
  ok: "조회 완료",
  cache_hit: "저장된 조회 결과",
  local_fallback: "저장 자료 이용",
  partial: "일부 조회",
  timeout: "시간 초과",
  error: "조회 실패",
  not_requested: "미실행",
};
</script>
<template>
  <section id="market" class="panel detail-panel">
    <span class="section-eyebrow">02 / 시장과 고객</span>
    <h2>
      <template v-for="(line, i) in marketLines" :key="i">
        <br v-if="i > 0" />{{ line }}
      </template>
    </h2>
    <dl class="detail-list bm-list">
      <div v-for="row in bmRows" :key="row.key">
        <dt>{{ row.label }}</dt>
        <dd>
          <p class="bm-input">{{ model.displayIdea[row.key] || "미확인" }}</p>
          <p class="bm-metric"><b>확인 포인트 · </b>{{ row.metric }}</p>
          <details v-if="model.displayIdea[row.key] !== model.idea[row.key]">
            <summary>입력 원문 전체 보기</summary>
            <p>{{ model.idea[row.key] }}</p>
          </details>
        </dd>
      </div>
    </dl>
    <p class="small muted">
      검색 추이 ·
      {{ statusLabels[report.external_api_status?.naver_trend] || "미확인" }}　
      관련 뉴스 ·
      {{ statusLabels[report.external_api_status?.naver_news] || "미확인" }}
    </p>
    <div v-if="trend?.series?.length" class="trend-card">
      <span class="tag">검색 지표</span> {{ trend.keywords?.join(" · ") }}
      <p>
        {{ trend.start_date }} ~ {{ trend.end_date }} · 처음
        {{ trend.series[0].ratio }} → 마지막 {{ trend.series.at(-1).ratio }}
      </p>
      <div class="series" aria-label="기간별 상대 검색 관심도">
        <div v-for="v in trend.series" :key="v.period">
          <time>{{ v.period }}</time
          ><span
            ><i
              v-if="Number.isFinite(v.ratio)"
              :style="{ height: Math.max(0, Math.min(100, v.ratio)) + '%' }"
            ></i
          ></span>
          <b>{{ v.ratio ?? "미확인" }}</b>
        </div>
      </div>
      <p class="small muted">
        검색 지수는 최고 시점=100 기준 상대값이며, 마지막 기간은 집계 일수가 짧을
        수 있습니다.
      </p>
      <ReportSource :source="sources[trend.source_ref]" />
    </div>
    <p v-else>검색 추이를 확인할 근거가 부족해요.</p>
    <p class="bm-summary">
      <b>사업모델·수요 진단 · </b>{{ bmSummaryHl.before
      }}<mark v-if="bmSummaryHl.match" class="hl-blue">{{
        bmSummaryHl.match
      }}</mark
      >{{ bmSummaryHl.after }}
    </p>
    <details v-for="news in snapshot.market_news" :key="news.source_ref">
      <summary>{{ news.title }}</summary>
      <p>{{ news.summary }}</p>
      <ReportSource :source="sources[news.source_ref]" />
    </details>
    <aside class="page-summary summary-green">
      <strong>시장과 고객 분석 요약</strong>
      <p>
        {{ marketSumHl.before
        }}<mark v-if="marketSumHl.match" class="hl-green">{{
          marketSumHl.match
        }}</mark
        >{{ marketSumHl.after }}
      </p>
    </aside>
  </section>

  <section id="landscape" class="panel detail-panel">
    <span class="section-eyebrow">03 / 경쟁 환경과 선행 특허</span>
    <h2>
      <template v-for="(line, i) in landscapeLines" :key="i">
        <br v-if="i > 0" />{{ line }}
      </template>
    </h2>
    <h3>유사 기업</h3>
    <p v-if="snapshot.company_search_summary?.scored_count">
      비교 대상
      {{
        snapshot.company_search_summary.scored_count.toLocaleString("ko-KR")
      }}곳 · 선정 {{ companies.length }}곳
    </p>
    <p v-if="!companies.length">
      {{
        snapshot.processing_status?.company_search === "ok"
          ? "수집한 자료에서 선정 기준을 충족한 기업이 없어요."
          : "기업 비교 결과를 확인할 수 없어요."
      }}
    </p>
    <p v-if="model.sampleNote">{{ model.sampleNote }}</p>
    <template v-if="model.examples.length">
      <h3>참고할 만한 사례</h3>
      <p>
        일부 기능이나 고객이 겹치는 사례입니다. 경쟁 중복 평가와 차별성 점수에서
        제외했습니다.
      </p>
      <article v-for="item in model.examples" :key="item.company_id">
        <strong>{{ item.name }}</strong>
        <p>{{ item.reason }}</p>
        <ReportSource :source="item" />
      </article>
    </template>
    <article v-for="c in companies" :key="c.company_id">
      <RouterLink :to="'/reports/' + report.id + '/companies/' + c.company_id"
        >{{ c.name }} ↗</RouterLink
      >
      · 유사도 {{ similarity(c.similarity_score) }}
      <p v-if="companyFacts['company:' + c.company_id]">
        <span class="tag">사실</span>
        {{ companyFacts["company:" + c.company_id] }}
      </p>
      <p>{{ c.recommendation_reason }}</p>
      <details v-if="c.fact_summary_json?.signals?.length">
        <summary>확인된 기업 사례와 출처</summary>
        <div v-for="s in c.fact_summary_json.signals" :key="s.source_ref">
          <p>
            <span class="tag">사실</span> {{ s.title }} {{ s.published_at }}
          </p>
          <p>{{ s.summary }}</p>
          <ReportSource :source="sources[s.source_ref]" />
        </div>
      </details>
      <p v-else class="small muted">성장·사업 중단 사례 미확인</p>
      <p v-if="c.comparison_json?.commonalities?.length">
        공통점 · {{ c.comparison_json.commonalities.join(" · ") }}
      </p>
      <p v-if="c.comparison_json?.differences?.length">
        차이점 · {{ c.comparison_json.differences.join(" · ") }}
      </p>
      <p v-if="c.hypothesis_json?.reference_strategy">
        <span class="tag">참고 전략</span>
        {{ c.hypothesis_json.reference_strategy }}
      </p>
      <ReportSource :source="sources['company:' + c.company_id] || c" />
    </article>
    <RouterLink
      v-if="companies.length"
      :to="'/reports/' + report.id + '/companies'"
      >유사 기업 목록 보기 →</RouterLink
    >
    <h3>기술과 선행 특허</h3>
    <p>{{ model.displayIdea.core_technology || "핵심 기술 미확인" }}</p>
    <details
      v-if="model.displayIdea.core_technology !== model.idea.core_technology"
    >
      <summary>핵심 기술 입력 원문 보기</summary>
      <p>{{ model.idea.core_technology }}</p>
    </details>
    <p class="small muted">
      KIPRIS ·
      {{ statusLabels[report.external_api_status?.kipris] || "미확인" }} · 검색
      후보 전체가 관련 특허로 판정된 것은 아니에요.
    </p>
    <p v-if="report.patent_review_summary?.reviewed_unique_count != null">
      초록 검토 {{ report.patent_review_summary.reviewed_unique_count }}건 ·
      관련 {{ report.patent_review_summary.related_unique_count ?? "미확인" }}건
    </p>
    <p v-if="!snapshot.patent_search?.items?.length">
      {{
        snapshot.patent_search?.total_unique_matches === 0 &&
        ["ok", "cache_hit"].includes(report.external_api_status?.kipris)
          ? "해당 검색어로 수집된 특허가 없어요."
          : "수집한 특허 후보를 확인할 수 없어요."
      }}
    </p>
    <details v-for="p in snapshot.patent_search?.items" :key="p.patent_id">
      <summary>{{ p.title }}</summary>
      <p>
        출원번호 {{ p.application_no }} ·
        {{ p.application_date || "출원일 미확인" }} ·
        {{ p.applicant_name || "출원인 미확인" }}
      </p>
      <p>{{ p.abstract || "초록 미확인" }}</p>
      <ReportSource :source="sources[p.source_ref]" />
    </details>
    <div v-if="checks.length" class="check-box">
      <strong>✓ 확인해보세요</strong>
      <ul>
        <li v-for="(h, i) in checks" :key="i">{{ h }}</li>
      </ul>
    </div>
    <aside class="page-summary summary-blue">
      <strong>경쟁 환경과 선행 특허 분석 요약</strong>
      <p>
        {{ landscapeSumHl.before
        }}<mark v-if="landscapeSumHl.match" class="hl-blue">{{
          landscapeSumHl.match
        }}</mark
        >{{ landscapeSumHl.after }}
      </p>
    </aside>
  </section>
</template>

<style scoped>
.bm-input {
  color: #22252a;
  font-weight: 500;
}
.bm-metric {
  margin-top: 6px;
  font-size: var(--text-body);
  color: #22252a;
  background: #ebf1fc;
  border-radius: 10px;
  padding: 9px 14px;
}
.bm-metric b {
  color: #3d6cb9;
}
.bm-summary {
  background: #ffffff;
  border: 1px solid #e4e9f2;
  border-radius: 16px;
  padding: 16px 20px;
  color: #22252a;
}
.trend-card {
  background: #ffffff;
  border: 1px solid #e4e9f2;
  border-radius: 18px;
  padding: 20px 24px;
  margin: 14px 0;
}
.series {
  display: flex;
  overflow-x: auto;
  gap: 16px;
  margin: 20px 0 10px;
  max-width: 700px;
}
.series > div {
  flex: 1 0 82px;
  display: flex;
  flex-direction: column-reverse;
  text-align: center;
  font-size: var(--text-body);
  gap: 7px;
}
.series span {
  height: 130px;
  display: flex;
  align-items: flex-end;
  justify-content: center;
  border-bottom: 1.5px solid #22252a;
  background: repeating-linear-gradient(#e6ecf5 0 1px, transparent 1px 25%);
}
.series i {
  width: min(48%, 54px);
  background: #bcd3f7;
  border-radius: 6px 6px 0 0;
}
.series > div:last-child i {
  background: #2c3037;
}
.check-box {
  margin-top: 20px;
  background: #ebf1fc;
  border: 1px solid #d8e5f8;
  border-radius: 16px;
  padding: 18px 22px;
}
.check-box strong {
  color: #22252a;
  font-size: 16px;
}
.check-box ul {
  margin: 10px 0 0;
  padding-left: 18px;
  color: #22252a;
}
.check-box li {
  margin: 6px 0;
}
</style>
