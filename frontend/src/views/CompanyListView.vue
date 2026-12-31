<script setup>
import CompanyReport from "../components/CompanyReport.vue";
import { operationLabel, similarity } from "../data/companies";
import { reportDate } from "../data/report";
</script>
<template>
  <CompanyReport v-slot="{ report, rows, path }">
    <div class="page-heading">
      <span class="eyebrow"
        >{{ report.idea_title }} · v{{ report.version_no }} ·
        {{ reportDate(report.created_at) }}</span
      >
      <h1>유사 기업</h1>
      <p
        v-if="
          rows.length ||
          report.track_a_handoff?.processing_status?.company_search === 'ok'
        "
      >
        <span v-if="report.track_a_handoff?.company_search_summary"
          >기업
          {{
            report.track_a_handoff.company_search_summary.scored_count.toLocaleString(
              "ko-KR",
            )
          }}곳을 비교해
        </span>
        {{ rows.length }}곳을 선정했어요. 유사도 35% 이상인 기업 중 최대 5곳을
        보여줘요.
      </p>
      <p
        v-if="report.track_a_handoff?.company_scoring_mode === 'tfidf_fallback'"
        class="small"
      >
        이 보고서는 임베딩 대신 공개 소개 문구와 산업 태그 등을 기준으로
        비교했어요.
      </p>
    </div>
    <div v-if="!rows.length" class="panel empty-state" role="status">
      <h2
        v-if="
          report.track_a_handoff?.processing_status?.company_search === 'ok'
        "
      >
        선정 기준을 충족한 기업이 없어요.
      </h2>
      <h2
        v-else-if="
          report.track_a_handoff?.processing_status?.company_search ===
          'not_requested'
        "
      >
        기업 비교를 실행하지 않았어요.
      </h2>
      <h2 v-else>기업 조회 결과를 확인할 수 없어요.</h2>
      <p>수집한 자료만으로 경쟁 기업이 없다고 판단할 수는 없어요.</p>
      <RouterLink
        class="button button-secondary"
        :to="'/ideas/' + report.idea_id + '?version=' + report.version_no"
        >아이디어와 분석 상태 확인</RouterLink
      >
    </div>
    <article
      v-for="row in rows"
      :key="row.company_id"
      class="panel detail-panel"
    >
      <div class="idea-card-top">
        <span class="tag">{{ operationLabel(row.operating_status) }}</span>
        <strong>유사도 {{ similarity(row.similarity_score) }}</strong>
      </div>
      <h2>
        <RouterLink :to="path + '/companies/' + row.company_id"
          >{{ row.rank_order }}. {{ row.name }}</RouterLink
        >
      </h2>
      <p v-if="row.fact_summary_json?.one_liner">
        {{ row.fact_summary_json.one_liner }}
      </p>
      <dl class="detail-list">
        <div>
          <dt>추천 이유</dt>
          <dd>{{ row.recommendation_reason || "근거 미확인" }}</dd>
        </div>
        <div>
          <dt>공통점</dt>
          <dd>{{ row.comparison_json?.commonalities?.[0] || "미확인" }}</dd>
        </div>
        <div>
          <dt>차이점</dt>
          <dd>{{ row.comparison_json?.differences?.[0] || "미확인" }}</dd>
        </div>
      </dl>
      <RouterLink
        class="button button-secondary"
        :aria-label="row.name + ' 기업 상세 보기'"
        :to="path + '/companies/' + row.company_id"
        >기업 상세 보기</RouterLink
      >
    </article>
  </CompanyReport>
</template>
<style scoped>
h2 {
  margin-top: 12px;
}
</style>
