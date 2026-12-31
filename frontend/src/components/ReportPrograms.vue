<script setup>
import { ref, computed, onMounted, nextTick } from "vue";
import { api, apiError } from "../api/client";
import ReportSource from "./ReportSource.vue";
import IdeaSkeleton from "./IdeaSkeleton.vue";
import { programCopy } from "../report/reading.js";
import { highlightParts } from "../report/highlight.js";
import { splitHeadlineTwoLines } from "../report/versionReview.js";
import { riskNames } from "../data/report";

const props = defineProps({
  report: Object,
  conclusion: String,
  headline: String,
  busy: Boolean,
  initialProgram: String,
});
const headlineLines = computed(() =>
  splitHeadlineTwoLines(props.headline || "추천 지원사업"),
);
const conclusionHl = computed(() =>
  highlightParts(
    props.conclusion,
    props.report?.market_tech_analysis?.highlights?.programs,
  ),
);
const periods = {
  OPEN: "접수 중",
  SCHEDULED: "접수 예정",
  CLOSED: "접수 종료",
  UNKNOWN: "접수 상태 미확인",
};
const archive = ref(null),
  loading = ref(false),
  error = ref("");
const selected = ref(null),
  detail = ref(null),
  detailError = ref("");
let ticket = 0;
async function loadArchive() {
  if (loading.value || archive.value) return;
  loading.value = true;
  error.value = "";
  try {
    // Only the saved Track B snapshot distinguishes "not requested" from a successful empty search.
    const { data } = await api.get("/reports/" + props.report.id + "/track-b/");
    archive.value = {
      status: data.result?.component_status?.program_recommendations,
      reference_programs: data.reference_programs,
      upcoming_programs: data.upcoming_programs,
    };
  } catch (e) {
    error.value = apiError(e);
  } finally {
    loading.value = false;
  }
}
onMounted(async () => {
  await loadArchive();
  const card = props.report.program_recommendations?.find(
    (p) => String(p.support_program_id) === props.initialProgram,
  );
  if (card?.detail_available && archive.value?.status !== "NOT_REQUESTED") {
    await nextTick();
    document
      .getElementById("program-" + card.support_program_id)
      ?.scrollIntoView({ block: "start" });
    await select(card.support_program_id);
  }
});
async function select(id) {
  if (props.busy) return;
  const token = ++ticket;
  selected.value = id === selected.value && !detailError.value ? null : id;
  detail.value = null;
  detailError.value = "";
  if (!selected.value) return;
  try {
    const { data } = await api.get(
      "/reports/" + props.report.id + "/programs/" + id + "/",
    );
    if (token === ticket) detail.value = data;
  } catch (e) {
    if (token === ticket) detailError.value = apiError(e);
  }
}
</script>
<template>
  <section class="panel detail-panel">
    <span class="section-eyebrow green">05 / 추천 지원사업</span>
    <h2>
      <template v-for="(line, i) in headlineLines" :key="i">
        <br v-if="i > 0" />{{ line }}
      </template>
    </h2>
    <p class="small muted">
      분석 당시의 접수 상태예요. 신청 전 최신 공고에서 자격과 일정을 확인해
      주세요.
    </p>
    <IdeaSkeleton v-if="loading" label="공고를 불러오고 있어요" />
    <p v-else-if="archive?.status === 'NOT_REQUESTED'">
      이 분석에서는 지원사업 추천을 요청하지 않았어요.
    </p>
    <template v-else>
      <p v-if="error" role="alert">
        공고 조회 상태와 추가 모집 정보를 확인하지 못했어요. {{ error }}
        <button class="quiet-button" @click="loadArchive">다시 시도</button>
      </p>
      <template
        v-for="(label, key) in {
          program_recommendations: '추천 공고',
          upcoming_programs: '공식 접수 예정',
          reference_programs: '지난 모집 참고',
        }"
        :key="key"
      >
        <h3>{{ label }}</h3>
        <p v-if="!(archive?.[key] ?? report[key])?.length">
          {{
            archive?.status === "COMPLETED" &&
            (archive?.[key] ?? report[key]) != null
              ? "해당하는 공고가 없어요."
              : "조회 결과를 확인할 수 없어요."
          }}
        </p>
        <article
          :id="'program-' + p.support_program_id"
          v-for="p in archive?.[key] ?? report[key]"
          :key="p.support_program_id"
        >
          <strong>{{ p.title }}</strong>
          <p
            v-if="$slots.answers && p.related_risk_types?.length"
            class="small"
          >
            {{
              p.related_risk_types.map((code) => riskNames[code]).join(" · ")
            }}
          </p>
          <div class="small">
            {{ periods[p.application_status] || periods.UNKNOWN }} ·
            {{ p.start_date || "시작일 미확인" }} ~
            {{ p.deadline || "마감일 미확인" }}
          </div>
          <p>{{ programCopy(p).summary }}</p>
          <details v-if="p.support_summary?.length > 100">
            <summary>지원 내용 전체 보기</summary>
            <p>{{ p.support_summary }}</p>
          </details>
          <p v-if="p.application_target">
            신청 대상 · {{ p.application_target }}
          </p>
          <p v-if="p.match_reason || p.matched_topics?.length">
            <strong>추천 이유 · </strong>{{ programCopy(p).reason }}
          </p>
          <p class="small muted">
            {{
              p.schedule_note ||
              p.condition_summary?.message ||
              "신청 전 조건을 확인해 주세요."
            }}
          </p>
          <ReportSource :source="p" />
          <p v-if="$slots.answers && p.deadline_note" class="small muted">
            {{ p.deadline_note }}
          </p>
          <button
            v-if="p.detail_available"
            :disabled="busy"
            class="quiet-button"
            :aria-expanded="selected === p.support_program_id"
            @click="select(p.support_program_id)"
          >
            {{
              selected === p.support_program_id ? "조건 접기" : "신청 조건 확인"
            }}
          </button>
          <div v-if="selected === p.support_program_id">
            <p v-if="detailError" role="alert">
              {{ detailError }}
              <button
                class="quiet-button"
                @click="select(p.support_program_id)"
              >
                다시 시도
              </button>
            </p>
            <IdeaSkeleton
              v-else-if="!detail"
              label="신청 조건을 확인하고 있어요"
            />
            <template v-else>
              <p
                v-if="
                  detail.eligibility_status === 'NEEDS_REVIEW' &&
                  !detail.questions?.length
                "
              >
                저장된 정보만으로는 자격을 확정할 수 없어요.
              </p>
              <p v-if="detail.eligibility_status === 'MATCHED'">
                저장 당시 확인한 조건과 일치해요. 최종 자격은 공식 원문에서
                확인해 주세요.
              </p>
              <strong v-if="detail.questions?.length"
                >신청자가 확인할 내용</strong
              >
              <slot
                v-if="
                  detail.questions?.length && key === 'program_recommendations'
                "
                name="answers"
                :questions="detail.questions"
                :program="p"
              >
                <p v-for="q in detail.questions" :key="q.field">
                  {{ q.label }} · {{ q.why_needed }}<br />{{ q.evidence_quote }}
                </p>
                <RouterLink
                  :to="
                    '/reports/' +
                    report.id +
                    '/actions?program=' +
                    p.support_program_id
                  "
                  >맞춤 추천에서 답변 보완하기 →</RouterLink
                >
              </slot>
              <template v-else>
                <p v-for="q in detail.questions" :key="q.field">
                  {{ q.label }} · {{ q.why_needed }}<br />{{ q.evidence_quote }}
                </p>
              </template>
              <p v-if="detail.source_items_to_verify?.length">
                공식 원문 확인 · {{ detail.source_note }}
              </p>
              <p class="small muted">{{ detail.detail_note }}</p>
            </template>
          </div>
        </article>
      </template>
    </template>
    <aside
      v-if="conclusion && report.program_recommendations?.length"
      class="page-summary summary-green"
    >
      <strong>추천 지원사업 분석 요약</strong>
      <p>
        {{ conclusionHl.before
        }}<mark v-if="conclusionHl.match" class="hl-green">{{
          conclusionHl.match
        }}</mark
        >{{ conclusionHl.after }}
      </p>
    </aside>
  </section>
</template>
<style scoped>
article {
  scroll-margin-top: 100px;
  padding: 18px 20px;
  margin: 14px 0;
  border: 1px solid #e4e9f2;
  border-left: 5px solid #bcd3f7;
  border-radius: 14px;
  background: #ffffff;
  line-height: 1.65;
}
article:nth-of-type(3n + 2) {
  border-left-color: #c8f6b8;
}
article:nth-of-type(3n) {
  border-left-color: #ff9270;
}
button {
  margin-top: 8px;
}
h3,
details {
  margin: 16px 0;
}
</style>
