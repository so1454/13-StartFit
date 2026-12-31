<script setup>
import CompanyReport from "../components/CompanyReport.vue";
import ReportSource from "../components/ReportSource.vue";
import CompanyProfile from "../components/CompanyProfile.vue";
import { operationLabel, similarity } from "../data/companies";
import { sourceUrl, reportDate } from "../data/report";
const facts = {
  structured_customer: "목표 고객",
  structured_problem: "해결하는 문제",
  structured_tech: "핵심 기술",
  structured_bm: "수익모델",
};
const scores = {
  embedding: "의미 유사도",
  tfidf: "문구 유사도",
  industry_jaccard: "산업 태그",
  model_stage: "수익모델·단계",
};
const comparison = {
  commonalities: "공통점",
  differences: "차이점",
  differentiation_factors: "차별화 검토 요소",
};
const source = (report, key) => report.track_a_handoff?.sources?.[key];
function references(report, row) {
  const reason = row.discontinuation_reason;
  if (reason?.status !== "documented" || !reason.summary) return [];
  return (reason.source_refs || []).filter(
    (key) =>
      sourceUrl(source(report, key)?.source_url) &&
      !row.fact_summary_json?.signals?.some(
        (s) => s.source_ref === key && s.signal_type === "NTS_STATUS",
      ),
  );
}
</script>
<template>
  <CompanyReport v-slot="{ report, company: c, path }">
    <div class="page-heading">
      <span class="eyebrow"
        >{{ report.idea_title }} · v{{ report.version_no }} ·
        {{ reportDate(report.created_at) }}</span
      >
      <h1>{{ c.name }}</h1>
      <p>
        유사도 {{ similarity(c.similarity_score) }} ·
        {{ c.recommendation_reason || "추천 근거 미확인" }}
      </p>
    </div>
    <section class="panel detail-panel">
      <h2>분석 당시 기업 개요 <span class="tag">사실</span></h2>
      <p>{{ c.fact_summary_json?.one_liner || "사업 소개 미확인" }}</p>
      <p v-if="c.fact_summary_json?.industry_tags?.length">
        {{ c.fact_summary_json.industry_tags.join(" · ") }}
      </p>
      <a
        v-if="sourceUrl(c.fact_summary_json?.homepage_url)"
        :href="sourceUrl(c.fact_summary_json.homepage_url)"
        target="_blank"
        rel="noopener noreferrer"
        >분석 당시 홈페이지 ↗</a
      >
      <ReportSource :source="source(report, c.source_ref) || c" />
      <dl class="detail-list">
        <div v-for="(label, key) in facts" :key="key">
          <dt>{{ label }}</dt>
          <dd>{{ c.fact_summary_json?.[key] || "미확인" }}</dd>
        </div>
      </dl>
    </section>
    <section class="panel detail-panel">
      <h2>운영 상태와 공개 자료 <span class="tag">사실</span></h2>
      <p>
        {{ operationLabel(c.operating_status) }}
        <span v-if="c.status_verified_at"
          >· 확인 {{ reportDate(c.status_verified_at) }}</span
        >
      </p>
      <p class="small muted">
        운영 상태만으로 성장 여부나 사업 중단 원인을 판단할 수 없어요.
      </p>
      <template v-if="['INACTIVE', 'CLOSED'].includes(c.operating_status)">
        <div v-if="references(report, c).length">
          <strong>사업 중단 관련 공개 설명</strong>
          <p>{{ c.discontinuation_reason.summary }}</p>
          <ReportSource
            v-for="key in references(report, c)"
            :key="key"
            :source="source(report, key)"
          />
        </div>
        <p v-else>사업 중단 사유 미확인</p>
      </template>
      <p v-if="!c.fact_summary_json?.signals?.length">공개 자료 확인 불가</p>
      <article v-for="s in c.fact_summary_json?.signals" :key="s.source_ref">
        <strong>{{ s.title }}</strong> {{ s.published_at }}
        <p>{{ s.summary }}</p>
        <ReportSource :source="source(report, s.source_ref)" />
      </article>
    </section>
    <section class="panel detail-panel">
      <h2>내 아이디어와 비교</h2>
      <dl class="detail-list">
        <div v-for="(label, key) in comparison" :key="key">
          <dt>{{ label }}</dt>
          <dd>
            {{ c.comparison_json?.[key]?.join(" · ") || "비교 근거 미확인" }}
          </dd>
        </div>
      </dl>
      <details>
        <summary>유사도 산출 근거</summary>
        <dl class="detail-list">
          <div v-for="(label, key) in scores" :key="key">
            <dt>{{ label }}</dt>
            <dd>{{ similarity(c.score_breakdown?.[key]) }}</dd>
          </div>
        </dl>
      </details>
    </section>
    <section class="panel detail-panel">
      <h2>적용 아이디어 <span class="tag">가설</span></h2>
      <p>{{ c.hypothesis_json?.reference_strategy || "참고 전략 미확인" }}</p>
      <strong>추가로 검증할 내용</strong>
      <p v-if="!c.hypothesis_json?.validation_hypotheses?.length">
        저장된 검증 가설이 없어요.
      </p>
      <p
        v-for="(h, index) in c.hypothesis_json?.validation_hypotheses"
        :key="index"
      >
        {{ h }}
      </p>
    </section>
    <CompanyProfile :key="c.company_id" :id="c.company_id" />
    <nav aria-label="기업 상세 관련 작업">
      <RouterLink class="button button-primary" :to="path"
        >평가 보고서 보기</RouterLink
      >
      <RouterLink
        class="button button-secondary"
        :to="'/ideas/' + report.idea_id + '?version=' + report.version_no"
        >아이디어 개선하기</RouterLink
      >
    </nav>
  </CompanyReport>
</template>
<style scoped>
article {
  border-top: 1px solid var(--border);
  margin-top: 16px;
  padding-top: 16px;
}
</style>
