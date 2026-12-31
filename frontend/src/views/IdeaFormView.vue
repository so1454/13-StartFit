<script setup>
import { computed, nextTick, ref } from "vue";
import IdeaChatView from "./IdeaChatView.vue";
import { useRoute, useRouter } from "vue-router";
import { useWorkspaceStore } from "../stores/workspace";
import { usePreview } from "../composables/usePreview";
import AppIcon from "../components/common/AppIcon.vue";
const route = useRoute();
const router = useRouter();
const workspace = useWorkspaceStore();
const { isPreview } = usePreview();
const step = ref(0);
const error = ref("");
const steps = ["아이디어 확인", "문제와 고객", "준비 상황"];
const heading = ref(null);
if (isPreview.value && route.name === "idea-edit") {
  const existing = workspace.ideas.find((idea) => idea.id === route.params.id);
  if (existing) workspace.draft = { ...existing };
}
const draft = computed(() => workspace.draft);
const fundingChoices = [
  { key: "NEEDED", value: true, label: "지원이 필요해요" },
  { key: "COVERED", value: false, label: "현재 예산으로 진행할 수 있어요" },
  {
    key: "COST_NOT_ESTIMATED",
    value: null,
    label: "아직 필요한 비용을 계산해보지 않았어요",
  },
];
function funding(choice) {
  draft.value.has_funding_need = choice.value;
  draft.value.funding_answer = choice.key;
}
function validate() {
  if (
    step.value === 0 &&
    (!draft.value.title.trim() || !draft.value.solution_summary.trim())
  )
    return "아이디어 이름과 설명을 입력해주세요.";
  if (
    step.value === 1 &&
    (!draft.value.problem_statement.trim() ||
      !draft.value.target_customer.trim())
  )
    return "해결하려는 문제와 목표 고객을 입력해주세요.";
  if (step.value === 2 && !draft.value.preparation_stage)
    return "현재 준비 단계를 선택해주세요.";
  return "";
}
async function next() {
  error.value = validate();
  if (error.value) return;
  step.value++;
  await nextTick();
  heading.value?.focus();
}
function save() {
  error.value = validate();
  if (error.value) return;
  if (!isPreview.value) return;
  const id = workspace.savePreview(
    route.name === "idea-edit" ? route.params.id : undefined,
  );
  router.push({ name: "idea-detail", params: { id } });
}
</script>
<template>
  <IdeaChatView
    v-if="!isPreview || route.name === 'idea-new'"
    :key="route.fullPath"
  />
  <section v-else class="container inner-page form-page">
    <RouterLink to="/ideas" class="back-link"
      ><AppIcon name="back" :size="16" />내 아이디어</RouterLink
    >
    <div class="page-heading">
      <span class="eyebrow">IDEA EVALUATION</span>
      <h1>평가에 필요한 정보를 확인할게요</h1>
      <p>
        판단에 필요한 만큼만 물어볼게요. 아직 모르는 내용은 그대로 남겨도
        괜찮아요.
      </p>
    </div>
    <ol class="step-nav" aria-label="입력 단계">
      <li
        v-for="(label, index) in steps"
        :key="label"
        :class="{ current: step === index, done: step > index }"
        :aria-current="step === index ? 'step' : undefined"
      >
        <span class="step-number"
          ><AppIcon v-if="step > index" name="check" :size="13" /><template
            v-else
            >{{ index + 1 }}</template
          ></span
        >{{ label }}
      </li>
    </ol>
    <form
      class="panel question-panel"
      @submit.prevent="step < 2 ? next() : save()"
    >
      <Transition name="question" mode="out-in">
        <div :key="step">
          <template v-if="step === 0">
            <div class="question-intro">
              <span class="eyebrow">01 / 아이디어 확인</span>
              <h2 ref="heading" tabindex="-1">어떤 아이디어를 평가해볼까요?</h2>
              <p>입력한 설명을 바탕으로 비교할 기업과 시장 근거를 찾아요.</p>
            </div>
            <label class="field"
              >아이디어 이름<span class="required-label">필수</span
              ><input
                v-model="draft.title"
                maxlength="150"
                placeholder="예: 셀러메이트"
                required
            /></label>
            <label class="field"
              >아이디어 설명<span class="required-label">필수</span
              ><textarea
                v-model="draft.solution_summary"
                rows="5"
                maxlength="10000"
                placeholder="누구에게 어떤 서비스를 제공하는지 적어주세요."
                required
              ></textarea
              ><span class="field-hint"
                >입력 내용은 이 기기에서 화면을 이동하는 동안 유지돼요.</span
              ></label
            >
          </template>
          <template v-else-if="step === 1">
            <div class="question-intro">
              <span class="eyebrow">02 / 문제와 고객</span>
              <h2 ref="heading" tabindex="-1">
                누구의 어떤 문제를 해결하나요?
              </h2>
              <p>
                같은 기능이라도 고객과 문제가 다르면 경쟁 관계가 달라질 수
                있어요.
              </p>
            </div>
            <label class="field"
              >해결하려는 문제<span class="required-label">필수</span
              ><textarea
                v-model="draft.problem_statement"
                rows="3"
                required
                placeholder="예: 소규모 판매자가 반복 문의에 많은 시간을 쓰고 있어요."
              ></textarea>
            </label>
            <label class="field"
              >목표 고객<span class="required-label">필수</span
              ><input
                v-model="draft.target_customer"
                maxlength="200"
                required
                placeholder="예: 온라인 쇼핑몰을 혼자 운영하는 판매자"
            /></label>
            <div class="form-columns">
              <label class="field"
                >핵심 기능·기술<span class="optional-label">선택</span
                ><input
                  v-model="draft.core_technology"
                  maxlength="200"
                  placeholder="예: 문의 자동 분류, 답변 추천" /></label
              ><label class="field"
                >수익모델<span class="optional-label">선택</span
                ><input
                  v-model="draft.revenue_model"
                  maxlength="100"
                  placeholder="예: 월 구독 / 아직 미정"
              /></label>
            </div>
          </template>
          <template v-else>
            <div class="question-intro">
              <span class="eyebrow">03 / 준비 상황</span>
              <h2 ref="heading" tabindex="-1">현재 준비 상황을 알려주세요</h2>
              <p>아이디어의 가능성과 실제로 준비된 범위를 나누어 살펴봐요.</p>
            </div>
            <label class="field"
              >현재 준비 단계<select v-model="draft.preparation_stage" required>
                <option disabled value="">직접 선택해주세요</option>
                <option value="IDEA">아이디어 단계</option>
                <option value="PROTOTYPE">프로토타입 준비 단계</option>
                <option value="MVP">MVP 단계</option>
                <option value="REVENUE">매출 발생 단계</option>
              </select></label
            >
            <fieldset class="question-group">
              <legend>
                직접 사용해볼 수 있는 MVP가 있나요?<span class="optional-label"
                  >선택</span
                >
              </legend>
              <p class="field-hint">
                시험할 수 있는 제품이 있는지 확인해 검증이 필요한 부분을
                구별해요.
              </p>
              <div class="choice-inline">
                <label
                  v-for="choice in [
                    { value: true, key: 'ANSWERED', label: '있어요' },
                    { value: false, key: 'NONE', label: '아직 없어요' },
                    { value: null, key: 'UNKNOWN', label: '잘 모르겠어요' },
                    {
                      value: null,
                      key: 'UNANSWERED',
                      label: '나중에 답할게요',
                    },
                  ]"
                  :key="choice.key"
                  class="choice"
                  :class="{ checked: draft.mvp_answer === choice.key }"
                  ><input
                    type="radio"
                    name="mvp"
                    :value="choice.key"
                    :checked="draft.mvp_answer === choice.key"
                    @change="
                      draft.has_mvp = choice.value;
                      draft.mvp_answer = choice.key;
                    "
                  /><span>{{ choice.label }}</span></label
                >
              </div>
            </fieldset>
            <fieldset class="question-group">
              <legend>현재 자금 지원이 필요한가요?</legend>
              <div class="reason-box">
                <span>왜 물어보나요?</span>
                <p>
                  현재 예산과 준비 상황을 바탕으로 자금 리스크와 도움이 될
                  지원을 살펴봐요.
                </p>
              </div>
              <div class="choice-stack">
                <label
                  v-for="choice in fundingChoices"
                  :key="choice.key"
                  class="choice"
                  :class="{ checked: draft.funding_answer === choice.key }"
                  ><input
                    type="radio"
                    name="funding"
                    :value="choice.key"
                    :checked="draft.funding_answer === choice.key"
                    @change="funding(choice)"
                  /><span>{{ choice.label }}</span></label
                >
              </div>
              <p class="field-hint">
                아직 모르는 답변은 ‘없음’으로 바꾸지 않고 미확인으로 남겨요.
              </p>
            </fieldset>
          </template>
        </div>
      </Transition>
      <p v-if="error" class="form-error" role="alert">{{ error }}</p>
      <div class="form-actions">
        <button
          v-if="step > 0"
          type="button"
          class="button button-secondary"
          @click="
            step--;
            error = '';
          "
        >
          이전</button
        ><span v-else class="muted small"
          >모든 아이디어는 비공개가 기본이에요.</span
        ><button type="submit" class="button button-primary">
          {{ step < 2 ? "다음" : isPreview ? "검수용으로 저장" : "저장"
          }}<AppIcon :size="17" />
        </button>
      </div>
    </form>
  </section>
</template>
