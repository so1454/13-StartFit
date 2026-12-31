<script setup>
import { computed, nextTick, onBeforeUnmount, reactive, ref } from "vue";
import { onBeforeRouteLeave, useRoute, useRouter } from "vue-router";
import { useWorkspaceStore } from "../stores/workspace";
import { api, apiError } from "../api/client";
import { usePreview } from "../composables/usePreview";
import { blankDraft } from "../data/preview";
import { interview as basic } from "../data/interview";
import {
  needsGuidance,
  broadCustomer,
  guidanceStep,
  restoreGuidance,
  restoreGuidanceHistory,
} from "../data/interviewGuidance";
import { evidenceFields, invalidateEvidence } from "../data/evidence";
import AppIcon from "../components/common/AppIcon.vue";
import ChatToast from "../components/common/ChatToast.vue";
import logoUrl from "../report/f3.svg";
import { useChatToast } from "../composables/useChatToast";
import {
  choiceValue,
  inputHelp,
  outsideInputScope,
  reusedEvidence,
  tidyAnswer,
} from "../data/conversationInput";
import { parseCost } from "../data/costInput";
import { contextualExample } from "../data/interviewExamples";
import {
  interviewFailureMessage,
  isUserVoice,
  requiredInputHelp,
} from "../data/interviewFeedback";
import { buildInterviewRequest } from "../data/interviewRequest";
import {
  ABSENT,
  hasVisibleText,
  isAcknowledgement,
  isExplicitAbsence,
  chatParagraphs,
  additionalQuestionHint,
} from "../data/answerMeaning";

import { useIdeaDraft } from "../composables/useIdeaDraft";
import { restoreInputs, snapshot, command } from "../data/ideaInputs";
import DraftList from "../components/DraftList.vue";
import IdeaSkeleton from "../components/IdeaSkeleton.vue";
import { onMounted } from "vue";

import { useAuthStore } from "../stores/auth";
const auth = useAuthStore();
const { toast, feedbackRef, dismissToast } = useChatToast(() =>
  (amountEntry.value ? amountform.value : dock.value)?.getBoundingClientRect(),
);
const route = useRoute();
const isEdit = route.name === "idea-edit";
const version = ref(null);
const copiedFrom = history.state?.copiedFrom;
const loading = ref(isEdit);
const loadError = ref("");
const showDrafts = ref(!isEdit);
const answered = reactive(new Set());
const touched = new Set();
const summary = ref("");
const { state, failure, conflict, restore, flush, submit, unsaved } =
  useIdeaDraft();
const router = useRouter();
const workspace = useWorkspaceStore();
const { isPreview } = usePreview();
const draft = reactive(blankDraft());
const interview = computed(() => [
  ...basic,
  ...evidenceFields.filter((f) => !f.when || f.when(draft)),
]);
const savedInputs = ref({});
const step = ref(0);
const editing = ref(null);
const current = computed(() => interview.value[editing.value ?? step.value]);
const guidance = reactive({});
const guide = ref(null);
const initial = computed(
  () =>
    !answered.size &&
    editing.value === null &&
    !guide.value &&
    !guidance[current.value?.key]?.length,
);
const rawAnswers = reactive({});
const interviewState = reactive({});
const interpreting = ref(false);
let turnRequest;
onBeforeUnmount(() => turnRequest?.abort());
const manualFields = reactive(new Set());
const pendingCosts = reactive({});
const editingReview = ref(false);
const notice = feedbackRef();
const costProposal = computed(() => {
  const saved = pendingCosts[current.value?.key];
  return saved
    ? { ...parseCost(saved.raw, draft["funding.period"]), ...saved }
    : null;
});
const activeChoices = computed(() => {
  if (
    !interviewState[current.value?.key] &&
    costProposal.value?.status === "ready" &&
    !costProposal.value.editing
  )
    return { ACCEPT: "이 금액으로 정리할게요", REVISE: "비용을 다시 적을게요" };
  // A follow-up can ask for text even when the original field was a choice.
  return guide.value ? guide.value.choices : current.value?.choices;
});
const amountTextMode = ref(false);
const amountEntry = computed(
  () =>
    current.value?.key === "funding.available_budget" &&
    !guide.value &&
    !activeChoices.value &&
    !amountTextMode.value,
);
const proposalText = computed(() => guide.value?.candidate || "");
const reviewFields = computed(() =>
  interview.value.filter(
    (f) =>
      !reusedEvidence[f.key] || draft[f.key] !== draft[reusedEvidence[f.key]],
  ),
);
const example = computed(() =>
  current.value
    ? contextualExample(
        { ...current.value, numeric: amountEntry.value },
        draft,
        personalizedExamples.value[current.value.key],
      )
    : "",
);
const questionHint = computed(() =>
  additionalQuestionHint(current.value, draft),
);
const input = ref("");
const inputLimit = computed(() =>
  amountEntry.value
    ? 22
    : current.value?.amount
      ? 2000
      : current.value?.limit || 1000,
);
function onPaste(event) {
  const pasted = event.clipboardData?.getData("text/plain");
  if (!pasted) return;
  const element = event.target;
  const start = element.selectionStart ?? input.value.length;
  const end = element.selectionEnd ?? start;
  if (input.value.length - (end - start) + pasted.length > inputLimit.value) {
    event.preventDefault();
    notice.value =
      "이 항목은 최대 " +
      inputLimit.value.toLocaleString("ko-KR") +
      "자까지 입력할 수 있어요.\n내용을 줄이거나 나눠서 붙여넣어 주세요.";
  }
}
const error = feedbackRef();
const saving = ref(false);
const thread = ref(null);
const dock = ref(null);
const textbox = ref(null);
const amountbox = ref(null);
const amountform = ref(null);
const personalized = ref({});
const personalizedExamples = ref({});
const generating = ref(false);
const generationPending = computed(
  () => interpreting.value || generating.value,
);
const reduced = window.matchMedia("(prefers-reduced-motion: reduce)");
let request;
onBeforeUnmount(() => request?.abort());

async function prepareQuestions() {
  if (isPreview.value) return;
  request?.abort();
  const pending = new AbortController();
  request = pending;
  generating.value = true;
  personalized.value = {};
  personalizedExamples.value = {};
  const description = rawAnswers.solution_summary || draft.solution_summary;
  try {
    const { data } = await api.post(
      "/ideas/draft-questions/",
      { solution_summary: description, extract: true },
      { signal: pending.signal, timeout: 12000 },
    );
    if (pending.signal.aborted || saving.value) return;
    personalized.value = data.questions || {};
    personalizedExamples.value = data.examples || {};
    if (editing.value !== null || isEdit || initial.value || !auth.user) return;
    summary.value = data.summary || "";
    for (const field of interview.value.slice(1, 6)) {
      const value = data.inputs?.[field.key];
      if (
        !answered.has(field.key) &&
        !guidance[field.key]?.length &&
        !(current.value?.key === field.key && input.value) &&
        value &&
        !needsGuidance(value) &&
        !(field.key === "target_customer" && broadCustomer(value)) &&
        description.includes(value)
      ) {
        prompts[field.key] = field.label + " · 설명에서 확인했어요";
        draft[field.key] = value;
        answered.add(field.key);
      }
    }
    if (current.value && !input.value && personalized.value[current.value.key])
      ask();
    if (current.value && answered.has(current.value.key)) {
      advance();
      await scrollToLatest();
    }
    persist();
    await scrollToLatest();
  } catch {
    // 입력은 AI 응답 여부와 무관하게 기본 질문으로 계속할 수 있다.
  } finally {
    if (!pending.signal.aborted) {
      generating.value = false;
      await scrollToLatest();
    }
  }
}

function body() {
  return snapshot(
    draft,
    answered,
    prompts,
    savedInputs.value,
    summary.value,
    touched,
    guidance,
    {
      raw_answers: { ...rawAnswers },
      manual_fields: [...manualFields],
      pending_costs: { ...pendingCosts },
      interview: { ...interviewState },
      absent_fields: interview.value
        .filter((f) => !f.choices && draft[f.key] === ABSENT)
        .map((f) => f.key),
    },
  );
}
function persist() {
  if (!isPreview.value && !isEdit) flush(body());
}
function prepareReview() {
  for (const field of interview.value) {
    if (
      field.choices ||
      field.amount ||
      manualFields.has(field.key) ||
      !draft[field.key] ||
      ["UNKNOWN", ABSENT].includes(draft[field.key])
    )
      continue;
    const value = tidyAnswer(
      rawAnswers[field.key] ?? draft[field.key],
      field.key,
    );
    if (draft[field.key] !== value) {
      draft[field.key] = value;
      touched.add(field.key);
    }
  }
}
function advance() {
  dismissToast();
  for (const field of interview.value) {
    const source = reusedEvidence[field.key];
    if (
      !source ||
      answered.has(field.key) ||
      !draft[source] ||
      needsGuidance(draft[source])
    )
      continue;
    draft[field.key] = draft[source];
    rawAnswers[field.key] = rawAnswers[source] ?? draft[source];
    answered.add(field.key);
    touched.add(field.key);
    prompts[field.key] = field.label + " · 앞선 답변을 사용했어요";
  }
  const index = interview.value.findIndex((f) => !answered.has(f.key));
  step.value = index < 0 ? interview.value.length : index;
  if (index < 0) prepareReview();
  notice.value = "";
  ask();
  restorePending();
}
let resumeId;
const retryable = ref(false);
async function resume(id) {
  resumeId = id;
  retryable.value = false;
  loading.value = true;
  loadError.value = "";
  try {
    const { data } = await api.get(
      isEdit ? "/ideas/" + route.params.id + "/" : "/ideas/drafts/" + id + "/",
    );
    const source = isEdit
      ? data.versions.find(
          (v) =>
            v.version_no ===
            Number(route.query.version ?? data.latest_version_no),
        )
      : data.inputs;
    if (isEdit) {
      if (!source) {
        loadError.value = "선택한 버전이 없어요. 목록에서 다시 확인해 주세요.";
        return;
      }
      if (source.analysis_started_at || source.last_analysis_status) {
        loadError.value =
          "분석이 시작된 아이디어는 원본을 보존해요. 새 버전에서 수정해 주세요.";
        return;
      }
      version.value = { ...source, title: data.title };
    } else restore(data);
    savedInputs.value = source.supplemental_inputs || {};
    const conversation = isEdit ? source.conversation : data.conversation;
    Object.assign(
      draft,
      restoreInputs(data.title, source, conversation?.input_state || {}),
    );
    const messages = conversation?.messages || [];
    Object.assign(rawAnswers, conversation?.input_state?.raw_answers || {});
    for (const key of conversation?.input_state?.manual_fields || [])
      manualFields.add(key);
    Object.assign(pendingCosts, conversation?.input_state?.pending_costs || {});
    Object.assign(interviewState, conversation?.input_state?.interview || {});
    let pos = 0;
    for (const field of interview.value) {
      const key =
        { mvp_answer: "has_mvp", funding_answer: "has_funding_need" }[
          field.key
        ] || field.key;
      if (
        (field.evidence
          ? field.key in draft
          : key === "title"
            ? data.title
            : key in source) &&
        (field.optional || draft[field.key])
      ) {
        answered.add(field.key);
        if (field.key !== "solution_summary") {
          prompts[field.key] =
            messages[pos]?.role === "assistant"
              ? messages[pos].content
              : field.question;
          pos++;
        }
        pos++;
      }
    }
    const restored = restoreGuidanceHistory(
      messages,
      [...basic, ...evidenceFields],
      answered,
    );
    Object.assign(prompts, restored.prompts);
    Object.assign(guidance, restored.groups);
    const saved = conversation?.summary || "";
    summary.value = saved.includes("아이디어 설명 · ")
      ? saved.split("아이디어 설명 · ")[0].trim()
      : saved;
    showDrafts.value = false;
    advance();
  } catch (e) {
    retryable.value = true;
    loadError.value = apiError(e);
  } finally {
    loading.value = false;
    scrollToLatest();
  }
}
onMounted(() => {
  if (isEdit) resume();
});
onBeforeRouteLeave(async (to) => {
  if (isPreview.value || to.name === "login" || !auth.user) return;
  request?.abort();
  turnRequest?.abort();
  generating.value = false;
  if (unsaved()) await flush();
  if (unsaved())
    return confirm("저장되지 않은 답변이 있어요. 이 화면에서 나갈까요?");
});
function historyFor(field) {
  const history = guidance[field.key] || [];
  const last = history.at(-1);
  return current.value?.key === field.key &&
    guide.value &&
    last?.role === "assistant" &&
    (last.content === guide.value.question || guide.value.candidate)
    ? history.slice(0, -1)
    : history;
}
function display(field) {
  return (
    (rawAnswers[field.key] ??
      field.choices?.[draft[field.key]] ??
      draft[field.key]) ||
    "건너뜀"
  );
}
function reviewDisplay(field) {
  const value = draft[field.key];
  if (field.amount && value && !["UNKNOWN", ABSENT].includes(value))
    return Number(value).toLocaleString("ko-KR") + "원";
  return (
    field.choices?.[value] ||
    (value === ABSENT
      ? "없음"
      : value === "UNKNOWN"
        ? "잘 모르겠어요"
        : value) ||
    "미정"
  );
}
const prompts = reactive({});
const deferQuestion =
  "이 항목은 미정으로 남겨둘 수 있어요.\n\n지금은 넘어가고 나중에 보완할까요?";
function ask() {
  const field = current.value;
  const followup = field && interviewState[field.key];
  if (followup?.intent === "DEFER" && canDefer(field)) {
    followup.reply = deferQuestion;
    followup.confirming = true;
    followup.defer = true;
  }
  if (followup && !followup.confirming && isUserVoice(followup.reply))
    followup.reply = requiredInputHelp(field, draft);
  guide.value = followup
    ? {
        phase: "semantic",
        question:
          followup.confirming && !followup.defer
            ? "이 내용으로 정리해볼까요?"
            : followup.reply,
        candidate:
          followup.confirming && !followup.defer ? followup.value : null,
        choices: followup.confirming
          ? {
              ACCEPT: followup.defer
                ? "미정으로 남기고 넘어갈게요"
                : "이 내용으로 정리할게요",
              REVISE: "다시 답할게요",
            }
          : null,
      }
    : isPreview.value && field && !answered.has(field.key)
      ? restoreGuidance(field, guidance[field.key])
      : null;
  if (field)
    prompts[field.key] = personalized.value[field.key] || field.question;
}
async function scrollToLatest() {
  await nextTick();
  if (!thread.value) return;
  thread.value.scrollTo({
    top: thread.value.scrollHeight,
    behavior: "instant",
  });
  if (generationPending.value)
    thread.value
      .querySelector(".generation-status")
      ?.focus({ preventScroll: true });
  else if (!interpreting.value) textbox.value?.focus({ preventScroll: true });
}
// Keep unsent text local to its question, even when an edit reopens earlier steps.
const pendingInputs = new Map();
function restorePending() {
  const key = current.value?.key;
  if (!pendingInputs.has(key)) return false;
  input.value = pendingInputs.get(key);
  pendingInputs.delete(key);
  return true;
}
function invalidateAnswers(key) {
  for (const affected of invalidateEvidence(key, draft, answered)) {
    pendingInputs.delete(affected);
    delete guidance[affected];
    delete pendingCosts[affected];
    delete interviewState[affected];
    delete rawAnswers[affected];
    manualFields.delete(affected);
  }
}
function edit(index) {
  if (current.value && !current.value.choices)
    pendingInputs.set(current.value.key, input.value);
  editingReview.value = !current.value;
  editing.value = index;
  guide.value = null;
  input.value = current.value.choices
    ? ""
    : draft[current.value.key] === ABSENT
      ? "없음"
      : draft[current.value.key];
  error.value = "";
  scrollToLatest();
}
function cancelEdit() {
  editing.value = null;
  editingReview.value = false;
  ask();
  error.value = "";
  input.value = "";
  restorePending();
  scrollToLatest();
}

async function help(value = "모르겠어요", original = null) {
  const field = current.value;
  if (!field || saving.value) return;
  if (!guide.value) guidance[field.key] = [];
  const old = guide.value;
  const next = guidanceStep(field, value, old);
  const label = original ?? old?.choices?.[value] ?? value;
  guidance[field.key].push(
    { role: "user", content: label },
    { role: "assistant", content: next.question },
  );
  guide.value = next;
  input.value = "";
  error.value = "";
  persist();
  await scrollToLatest();
}

function canDefer(field) {
  return field.optional || ["mvp_answer", "funding_answer"].includes(field.key);
}
function deferredValue(field) {
  if (field.key === "mvp_answer") return "UNANSWERED";
  if (field.key === "funding_answer") return "COST_NOT_ESTIMATED";
  return field.choices ? "SKIP" : "";
}
function setFollowup(field, state) {
  interviewState[field.key] = state;
  ask();
  persist();
}
async function answer(value, direct = false) {
  const field = current.value;
  if (saving.value || interpreting.value) return;
  value = value.trim();
  const originalInput = value;
  if (value && !hasVisibleText(value)) {
    notice.value = "보이는 글자로 답변을 적어주세요.";
    return;
  }
  if (!direct && value.length > inputLimit.value) {
    notice.value =
      "이 항목은 최대 " +
      inputLimit.value.toLocaleString("ko-KR") +
      "자까지 입력할 수 있어요. 내용을 조금 줄여주세요.";
    return;
  }
  let shortcut = false;
  if (
    !direct &&
    field?.optional &&
    !field.choices &&
    isExplicitAbsence(value)
  ) {
    delete interviewState[field.key];
    delete pendingCosts[field.key];
    guide.value = null;
    return acceptAnswer(ABSENT, originalInput);
  }
  if (!direct && activeChoices.value) {
    const mapped =
      choiceValue(field, value, activeChoices.value) ||
      (isExplicitAbsence(value) && field.choices
        ? choiceValue(field, value, field.choices)
        : null);
    if (mapped && !["UNKNOWN", "SKIP", "UNANSWERED"].includes(mapped)) {
      shortcut = true;
      direct = true;
      value = mapped;
    }
  }
  if (isPreview.value)
    return acceptAnswer(value, shortcut ? originalInput : null);
  const action = command(value, interview.value);
  if (
    !field ||
    (action?.index >= 0 && answered.has(interview.value[action.index]?.key))
  )
    return acceptAnswer(value);
  const pending = interviewState[field.key];
  if (direct && pending?.confirming) {
    if (value === "REVISE") {
      setFollowup(field, {
        intent: "CLARIFY",
        reply: "어느 부분을 바꾸고 싶은지 편하게 말씀해주세요.",
        confirming: false,
        defer: false,
      });
      input.value = "";
      await scrollToLatest();
      return;
    }
    if (value === "ACCEPT") {
      const accepted = pending.defer ? deferredValue(field) : pending.value;
      const original = pending.original || accepted;
      delete interviewState[field.key];
      guide.value = null;
      return acceptAnswer(accepted, original);
    }
  }
  if (
    direct &&
    !interviewState[field.key] &&
    costProposal.value?.status === "ready" &&
    !costProposal.value.editing
  )
    return acceptAnswer(value);
  if (
    (direct && ["SKIP", "UNANSWERED"].includes(value)) ||
    (!value && field.optional)
  ) {
    if (!canDefer(field)) return;
    setFollowup(field, {
      intent: "DEFER",
      reply:
        "아직 정하지 못한 내용은 미정으로 남겨둘 수 있어요.\n지금은 이 항목을 남겨두고 다음 질문으로 넘어갈까요?",
      confirming: true,
      defer: true,
      original: "지금은 나중에 답할게요",
    });
    input.value = "";
    await scrollToLatest();
    return;
  }
  if (
    direct &&
    field.choices &&
    Object.hasOwn(field.choices, value) &&
    value !== "UNKNOWN"
  ) {
    delete interviewState[field.key];
    guide.value = null;
    return acceptAnswer(value, shortcut ? originalInput : null);
  }
  // Explicit amounts already have a deterministic parser; AI must not block them.
  if (
    !direct &&
    field.amount &&
    ["ready", "clarify"].includes(
      parseCost(value, draft["funding.period"]).status,
    )
  ) {
    delete interviewState[field.key];
    delete pendingCosts[field.key];
    guide.value = null;
    return acceptAnswer(value, originalInput);
  }
  if (!direct && field.key === "funding.purpose") {
    const cost = parseCost(value);
    if (
      cost.status === "ready" &&
      (cost.direct ||
        (cost.rows.length === 1 && /^비용 \d+$/.test(cost.rows[0].label)))
    ) {
      const reply =
        "말씀하신 " +
        cost.total.toLocaleString("ko-KR") +
        "원은 금액으로 기억해둘게요.\n\n그 비용을 어디에 쓸 예정인지, 항목이나 용도만 알려주세요.";
      pendingCosts["funding.expected_cost"] = { raw: value, editing: false };
      guidance[field.key] ||= [];
      guidance[field.key].push(
        { role: "user", content: value },
        { role: "assistant", content: reply },
      );
      setFollowup(field, {
        intent: "QUESTION",
        reply,
        original: value,
        confirming: false,
        defer: false,
      });
      input.value = "";
      await scrollToLatest();
      return;
    }
  }
  const utterance = direct ? field.choices?.[value] || value : value;
  if (!utterance) return;
  const key = field.key;
  const context = Object.fromEntries(
    interview.value
      .filter((f) => answered.has(f.key))
      .map((f) => [
        f.key,
        draft[f.key] === ABSENT ? "없음" : String(draft[f.key] ?? ""),
      ]),
  );
  const payload = buildInterviewRequest(
    key,
    utterance,
    context,
    body().conversation.messages,
  );
  guidance[key] ||= [];
  guidance[key].push({ role: "user", content: utterance });
  input.value = "";
  error.value = "";
  notice.value = "";
  persist();
  interpreting.value = true;
  await scrollToLatest();
  turnRequest = new AbortController();
  let phase = "request";
  try {
    const { data } = await api.post("/ideas/interview-turn/", payload, {
      signal: turnRequest.signal,
      timeout: 22000,
    });
    if (turnRequest.signal.aborted || current.value?.key !== key) return;
    phase = "apply_response";
    if (
      !data ||
      ![
        "ANSWER",
        "QUESTION",
        "UNCERTAIN",
        "CLARIFY",
        "OUT_OF_SCOPE",
        "DEFER",
      ].includes(data.intent) ||
      (data.intent === "ANSWER" && typeof data.candidate?.value !== "string")
    )
      throw Object.assign(new Error("Invalid interview response"), {
        code: "INTERVIEW_INVALID_RESPONSE",
      });
    if (
      data.intent === "ANSWER" &&
      key === "target_customer" &&
      isAcknowledgement(data.candidate.value)
    ) {
      data.intent = "QUESTION";
      data.reply = requiredInputHelp(field, draft);
      data.candidate = null;
    }
    if (
      data.intent !== "ANSWER" &&
      data.intent !== "DEFER" &&
      isUserVoice(data.reply)
    )
      data.reply = requiredInputHelp(field, draft);
    if (data.intent === "ANSWER" && data.candidate) {
      const candidate =
        key === "title"
          ? {
              ...data.candidate,
              value: utterance.includes(data.candidate.value)
                ? data.candidate.value
                : utterance,
              confirmation: false,
            }
          : data.candidate;
      if (
        candidate.answer_status === "NONE" &&
        field.optional &&
        !field.choices
      ) {
        delete interviewState[key];
        guide.value = null;
        const accepted = await acceptAnswer(ABSENT, utterance);
        if (accepted && guidance[key]?.at(-1)?.role === "user")
          guidance[key].pop();
        persist();
      } else if (
        candidate.confirmation &&
        !(
          field.optional &&
          !field.choices &&
          isExplicitAbsence(candidate.value)
        )
      ) {
        const reply = ["이 내용으로 정리해볼까요?", candidate.value].join(
          "\n\n",
        );
        guidance[key].push({ role: "assistant", content: reply });
        setFollowup(field, {
          intent: "ANSWER",
          reply,
          value: candidate.value,
          original: utterance,
          confirming: true,
          defer: false,
        });
      } else {
        delete interviewState[key];
        guide.value = null;
        const accepted = await acceptAnswer(candidate.value, utterance);
        if (accepted) {
          if (guidance[key]?.at(-1)?.role === "user") guidance[key].pop();
          persist();
        } else if (error.value) {
          // Validation belongs to the transient toast, not a permanent chat warning.
          setFollowup(field, {
            intent: "CLARIFY",
            reply: personalized.value[key] || field.question,
            confirming: false,
            defer: false,
          });
          input.value = utterance;
        }
      }
    } else if (data.intent === "DEFER" && canDefer(field)) {
      const reply = deferQuestion;
      guidance[key].push({ role: "assistant", content: reply });
      setFollowup(field, {
        intent: "DEFER",
        reply,
        original: utterance,
        confirming: true,
        defer: true,
      });
    } else {
      const reply = data.reply;
      if (typeof reply !== "string" || !reply)
        throw new Error("invalid response");
      guidance[key].push({ role: "assistant", content: reply });
      setFollowup(field, {
        intent: data.intent,
        reply,
        confirming: false,
        defer: false,
        original: utterance,
      });
    }
  } catch (e) {
    if (turnRequest.signal.aborted) return;
    console.warn("StartFit interview failure", {
      phase,
      status: e.response?.status,
      code: e.code,
      name: e.name,
      message: e.message,
    });
    notice.value = interviewFailureMessage(e);
    input.value = utterance;
  } finally {
    interpreting.value = false;
    await scrollToLatest();
  }
}

async function acceptAnswer(value, original = null) {
  const field = current.value;
  if (saving.value) return;
  value = value.trim();
  let rawValue = original ?? value;
  if (field?.optional && !field.choices && isExplicitAbsence(value))
    value = ABSENT;
  let acceptedCost = false;
  const explanation = isPreview.value && inputHelp(field, value);
  if (explanation) {
    notice.value = explanation;
    return;
  }
  if (isPreview.value && outsideInputScope(value)) {
    notice.value =
      "이 대화는 분석에 필요한 정보를 정리하는 단계예요.\n새 아이디어 제안이나 다른 주제 상담은 진행하지 않아요. 현재 질문에 아는 만큼 답해주세요.";
    return;
  }
  if (activeChoices.value && value) {
    const mapped = choiceValue(field, value, activeChoices.value);
    if (!mapped) {
      notice.value =
        "어떤 답인지 확인이 필요해요. 선택 버튼을 누르거나 조금 더 설명해주세요.";
      return;
    }
    if (original === null && Object.hasOwn(activeChoices.value, value))
      rawValue = activeChoices.value[value];
    value = mapped;
  }
  if (costProposal.value && activeChoices.value) {
    if (value === "REVISE") {
      pendingCosts[field.key].editing = true;
      input.value = pendingCosts[field.key].raw;
      persist();
      await scrollToLatest();
      return;
    }
    if (value === "ACCEPT") {
      rawValue = pendingCosts[field.key].raw;
      value = String(costProposal.value.total);
      acceptedCost = true;
    }
  }
  if (isPreview.value && guide.value && field?.key === "target_customer") {
    if (guide.value.phase === "confirm" && value === "ACCEPT") {
      value = guide.value.candidate;
      rawValue = value;
    } else {
      if (guide.value.choices && !Object.hasOwn(guide.value.choices, value))
        return;
      if (!value) return;
      await help(value, original);
      return;
    }
  } else if (
    isPreview.value &&
    field &&
    !field.choices &&
    !field.optional &&
    (needsGuidance(value) ||
      (field.key === "target_customer" && broadCustomer(value)))
  ) {
    await help(value);
    return;
  }
  const action =
    !initial.value && editing.value === null && command(value, interview.value);
  if (action) {
    const target = interview.value[action.index];
    if (
      !target ||
      !answered.has(target.key) ||
      (isEdit && target.key === "title")
    ) {
      error.value =
        "어떤 답변을 바꿀까요? 해당 답변 옆의 수정 버튼을 선택해 주세요.";
      return;
    }
    input.value = "";
    if (action.remove) {
      if (!confirm(target.label + " 답변을 삭제하고 다시 답할까요?")) return;
      answered.delete(target.key);
      delete guidance[target.key];
      delete pendingCosts[target.key];
      delete interviewState[target.key];
      delete rawAnswers[target.key];
      manualFields.delete(target.key);
      touched.add(target.key);
      if (target.evidence) delete draft[target.key];
      else draft[target.key] = blankDraft()[target.key];
      invalidateAnswers(target.key);
      request?.abort();
      generating.value = false;
      summary.value = "";
      if (target.key === "mvp_answer") draft.has_mvp = null;
      if (target.key === "funding_answer") draft.has_funding_need = null;
      advance();
      persist();
      await scrollToLatest();
      return;
    }
    edit(action.index);
    return;
  }
  if (!field || (field.choices && !Object.hasOwn(field.choices, value))) {
    error.value = "수정하거나 삭제할 답변을 알려주세요.";
    return;
  }
  if (!value && !field.optional) {
    error.value = "답변을 입력해 주세요.";
    return;
  }
  if (
    isPreview.value &&
    field.evidence &&
    !field.choices &&
    /^(?:아직)?(?:잘)?(?:몰라요|모르겠어요|미정)$/.test(
      value.replace(/\s|[.!?]/g, ""),
    )
  )
    value = "UNKNOWN";
  if (
    field.amount &&
    value &&
    !["UNKNOWN", ABSENT].includes(value) &&
    !acceptedCost
  ) {
    const parsed = parseCost(value, draft["funding.period"]);
    if (!parsed.direct) {
      pendingCosts[field.key] = { raw: value, editing: false };
      input.value = parsed.status === "ready" ? "" : value;
      error.value = "";
      persist();
      await scrollToLatest();
      return;
    }
    value = String(parsed.total);
  }
  if (value.length > (field.amount ? 22 : field.limit || 10000)) {
    error.value = "답변이 너무 길어요. 핵심 내용만 조금 줄여주세요.";
    return;
  }
  const firstTop = initial.value
    ? dock.value.getBoundingClientRect().top
    : null;
  const stage =
    field.key === "preparation_stage" ? value : draft.preparation_stage;
  let mvp = field.key === "mvp_answer" ? value : draft.mvp_answer;
  if (
    field.key === "preparation_stage" &&
    ((stage === "MVP" && mvp === "NONE") ||
      (stage === "IDEA" && mvp === "ANSWERED"))
  ) {
    answered.delete("mvp_answer");
    draft.has_mvp = null;
    draft.mvp_answer = mvp = "UNANSWERED";
  }
  if (
    (stage === "MVP" && mvp === "NONE") ||
    (stage === "IDEA" && mvp === "ANSWERED")
  ) {
    error.value =
      "준비 단계와 시제품 보유 여부가 맞지 않아요. 두 답변을 다시 확인해 주세요.";
    await scrollToLatest();
    return;
  }
  const changed = draft[field.key] !== value;
  rawAnswers[field.key] = rawValue;
  delete pendingCosts[field.key];
  if (
    value === ABSENT &&
    ["funding.step", "funding.purpose"].includes(field.key)
  ) {
    delete pendingCosts["funding.expected_cost"];
    delete pendingCosts["funding.available_budget"];
  }
  if (editingReview.value && !field.choices && !field.amount)
    manualFields.add(field.key);
  draft[field.key] = value;
  amountTextMode.value = false;
  touched.add(field.key);
  answered.add(field.key);
  if (changed && editing.value !== null) {
    invalidateAnswers(field.key);
    request?.abort();
    generating.value = false;
    summary.value = "";
  }
  if (field.key === "mvp_answer")
    draft.has_mvp = { ANSWERED: true, NONE: false }[value] ?? null;
  if (field.key === "funding_answer")
    draft.has_funding_need = { NEEDED: true, COVERED: false }[value] ?? null;
  if (
    changed &&
    field.key === "solution_summary" &&
    !isEdit &&
    editing.value === null &&
    step.value === 0
  )
    prepareQuestions();
  error.value = "";
  guide.value = null;
  editing.value = null;
  editingReview.value = false;
  input.value = "";
  advance();
  persist();
  await nextTick();
  if (firstTop !== null && !reduced.matches) {
    const distance = firstTop - dock.value.getBoundingClientRect().top;
    dock.value.animate(
      [
        { transform: "translateY(" + distance + "px)" },
        { transform: "translateY(0)" },
      ],
      { duration: 620, easing: "cubic-bezier(.22,.75,.18,1)" },
    );
  }
  await scrollToLatest();
  return true;
}

function onKey(event) {
  if (event.key === "Enter" && !event.shiftKey && !event.isComposing) {
    event.preventDefault();
    if (amountEntry.value) submitAmount();
    else answer(input.value);
  }
}
function submitAmount() {
  if (command(input.value, interview.value)) return answer(input.value);
  const value = input.value.trim();
  if (!/^(?:\d+|\d{1,3}(?:,\d{3})+)$/.test(value)) {
    notice.value =
      "원 단위 숫자로 적어주세요. 예: 500000\n‘50만원’처럼 적으려면 문장으로 답하기를 눌러주세요.";
    return;
  }
  answer(value);
}
async function useAmountText() {
  amountTextMode.value = true;
  await scrollToLatest();
}
async function save() {
  if (saving.value || current.value) return;
  saving.value = true;
  error.value = "";
  try {
    let id;
    if (isPreview.value) {
      workspace.draft = { ...draft };
      id = workspace.savePreview();
    } else {
      if (isEdit) {
        const { inputs, conversation } = body();
        const v = version.value;
        await api.patch(
          "/ideas/" + route.params.id + "/versions/" + v.version_no + "/",
          { ...inputs, conversation, revision: v.revision },
        );
        id = route.params.id;
      } else {
        await flush(body());
        const result = await submit();
        if (!result) {
          saving.value = false;
          return;
        }
        id = result.idea_id;
      }
    }
    await router.replace({
      name: "idea-detail",
      params: { id },
      query: isEdit ? { version: version.value.version_no } : {},
      state: { startAnalysis: !isPreview.value && !isEdit },
    });
  } catch (err) {
    error.value =
      err.response?.status === 409
        ? err.response.data.error.message
        : apiError(err);
    saving.value = false;
  }
}
</script>

<template>
  <IdeaSkeleton v-if="loading" />
  <div
    v-else-if="loadError"
    class="panel empty-state chat-load-error"
    role="alert"
  >
    {{ loadError }}
    <button class="quiet-button" v-if="retryable" @click="resume(resumeId)">
      다시 시도
    </button>
    <RouterLink class="button button-secondary" to="/ideas"
      >목록으로</RouterLink
    >
  </div>
  <section v-else class="idea-chat" :class="{ initial }">
    <div v-if="initial" class="opening">
      <p class="question-meta">
        <span class="speaker"
          ><img :src="logoUrl" alt="StartFit" class="speaker-logo" /></span
        ><span class="requirement">필수</span>
      </p>
      <h1>{{ current.question }}</h1>
      <p class="wide-copy">{{ current.hint }}</p>
      <p class="compact-copy">누구의 어떤 문제를 해결하고 싶나요?</p>
      <p class="example">{{ current.example }}</p>
      <p v-if="isPreview" class="hint">
        화면 미리보기예요. 맥락을 읽는 AI 대화는 로그인한 실제 입력 화면에서
        사용할 수 있어요.
      </p>
    </div>
    <template v-else>
      <div class="progress">
        <span
          >{{ isEdit ? "v" + version.version_no + " · " : ""
          }}{{ current ? "아이디어 정리" : "답변 확인" }}</span
        >
        <progress
          :max="interview.length"
          :value="answered.size"
          aria-label="답변 진행 상황"
        />
        <span>{{ answered.size }} / {{ interview.length }}</span>
      </div>
      <div
        class="thread"
        ref="thread"
        role="log"
        aria-label="아이디어 대화"
        aria-live="polite"
      >
        <template v-for="(field, index) in interview" :key="field.key">
          <template
            v-if="
              (answered.has(field.key) || guidance[field.key]?.length) &&
              !prompts[field.key]?.includes('앞선 답변을 사용했어요')
            "
          >
            <div v-if="index || guidance[field.key]?.length" class="guide past">
              <p>{{ prompts[field.key] || field.question }}</p>
            </div>
            <div
              v-for="(message, n) in historyFor(field)"
              :key="n"
              :class="message.role === 'user' ? 'reply' : 'guide past'"
            >
              <div
                v-if="message.role === 'assistant'"
                class="assistant-message"
              >
                <p
                  v-for="(paragraph, i) in chatParagraphs(message.content)"
                  :key="i"
                >
                  {{ paragraph }}
                </p>
              </div>
              <p v-else>{{ message.content }}</p>
            </div>
            <div v-if="answered.has(field.key)" class="reply">
              <p>{{ display(field) }}</p>
              <button
                type="button"
                :disabled="
                  saving ||
                  interpreting ||
                  editing !== null ||
                  (isEdit && field.key === 'title')
                "
                :aria-label="field.label + ' 수정'"
                :title="field.label + ' 답변 수정'"
                class="edit-answer"
                @click="edit(index)"
              >
                <AppIcon name="edit" :size="16" />
              </button>
            </div> </template
        ></template>
        <p v-if="isEdit && copiedFrom && version" role="status" class="hint">
          v{{ copiedFrom }}의 답변을 v{{ version.version_no }}에 복사해
          저장했어요. 비용과 자격 정보가 지금도 같은지 확인해 주세요.
        </p>
        <div
          v-if="current"
          v-show="!(interpreting && current.key === 'title')"
          class="guide latest"
          :key="current.key"
        >
          <div>
            <div class="question-meta">
              <span v-if="editing !== null" class="speaker">답변 수정</span
              ><span v-else class="speaker"
                ><img :src="logoUrl" alt="StartFit" class="speaker-logo" /><span
                  v-if="
                    personalized[current.key] &&
                    prompts[current.key] === personalized[current.key]
                  "
                  class="speaker-ai"
                  >AI</span
                ></span
              ><span class="requirement">{{
                current.optional || current.key === "mvp_answer"
                  ? "선택"
                  : "필수"
              }}</span>
            </div>
            <div v-if="guide && !proposalText" class="assistant-message">
              <p
                v-for="(paragraph, i) in chatParagraphs(guide.question)"
                :key="i"
              >
                {{ paragraph }}
              </p>
            </div>
            <h2 v-else>
              {{
                guide
                  ? guide.question
                  : editing !== null
                    ? current.question
                    : prompts[current.key] || current.question
              }}
            </h2>
            <div
              v-if="proposalText"
              class="answer-proposal"
              aria-label="정리한 내용"
            >
              <p>{{ proposalText }}</p>
            </div>
            <p class="hint question-hint" v-if="!guide">{{ questionHint }}</p>
            <div
              v-if="costProposal && !interviewState[current.key]"
              class="cost-proposal"
              aria-label="비용 계산 확인"
            >
              <p v-for="(row, index) in costProposal.rows" :key="index">
                {{ row.label }} · {{ row.formula }}
              </p>
              <p class="hint">{{ costProposal.question }}</p>
              <p
                v-if="
                  costProposal.status !== 'ready' &&
                  costProposal.rows.length &&
                  Number.isSafeInteger(costProposal.total)
                "
              >
                확인된 소계: {{ costProposal.total.toLocaleString("ko-KR") }}원
                · 전체 금액은 미확정
              </p>
            </div>
            <p v-if="example && !activeChoices" class="example">
              {{ example }}
            </p>
            <form
              v-if="amountEntry"
              ref="amountform"
              class="amount-entry"
              @submit.prevent="submitAmount"
            >
              <label for="available-budget">가용 예산</label>
              <div class="amount-row">
                <div class="won-input">
                  <input
                    id="available-budget"
                    ref="amountbox"
                    v-model="input"
                    type="text"
                    inputmode="numeric"
                    autocomplete="off"
                    aria-label="가용 예산"
                    aria-describedby="budget-unit"
                    placeholder="0"
                    maxlength="22"
                    @keydown="onKey"
                    @paste="onPaste"
                  />
                  <span id="budget-unit">원</span>
                </div>
                <button
                  class="button button-primary"
                  type="submit"
                  :disabled="!input.trim()"
                  aria-label="답변 보내기"
                >
                  입력
                </button>
              </div>
              <div class="amount-actions">
                <button type="button" @click="useAmountText">
                  문장으로 답하기
                </button>
                <button type="button" @click="answer('', true)">
                  건너뛰기
                </button>
              </div>
            </form>
          </div>
        </div>
        <div v-else class="review">
          <h2>답변을 이렇게 정리했어요.</h2>
          <p
            v-if="
              interview.some(
                (f) =>
                  f.evidence &&
                  f.key !== 'program_opt_in' &&
                  (!draft[f.key] || ['SKIP', 'UNKNOWN'].includes(draft[f.key])),
              )
            "
            class="hint"
          >
            확인하지 못한 근거가 있으면 해당 영역과 종합점수는 보류될 수 있어요.
          </p>
          <p class="hint">수정할 항목을 누르면 다시 답할 수 있어요.</p>
          <button
            v-for="field in reviewFields"
            :key="field.key"
            :disabled="
              saving || interpreting || (isEdit && field.key === 'title')
            "
            :aria-label="field.label + ' 정리 수정'"
            @click="edit(interview.findIndex((f) => f.key === field.key))"
          >
            <span>{{ field.label }}</span><span class="review-value">{{
              reviewDisplay(field)
            }}</span
            ><AppIcon name="edit" :size="16" />
          </button>
        </div>
        <div
          v-if="generationPending"
          class="generation-status"
          role="status"
          tabindex="-1"
          aria-live="polite"
        >
          <span>{{
            interpreting
              ? "답변을 읽고 있어요…"
              : "아이디어에 맞는 질문을 준비하고 있어요…"
          }}</span>
          <div
            class="generation-bar"
            role="progressbar"
            aria-label="대화 답변 생성 중"
          >
            <span></span>
          </div>
        </div>
      </div>
    </template>
    <div ref="dock" class="dock">
      <div v-if="state" class="actions" role="status">
        {{ failure || state }}
        <RouterLink v-if="conflict" to="/ideas/new" target="_blank"
          >최신본 확인</RouterLink
        >
        <button v-else-if="failure" @click="flush()">다시 시도</button>
      </div>

      <div v-if="editing !== null" class="actions">
        <span>{{ current.label }} · 답변 편집 중</span>
        <button type="button" @click="cancelEdit">취소</button>
      </div>
      <div v-if="!current" class="finish">
        <span><AppIcon name="lock" :size="14" /> 나만 볼 수 있어요</span>
        <button
          type="button"
          class="button button-primary"
          :disabled="saving"
          @click="save"
        >
          {{
            saving
              ? "저장하고 있어요…"
              : isPreview
                ? "검수용으로 저장"
                : isEdit
                  ? "수정 저장"
                  : "저장하고 분석 시작"
          }}<AppIcon :size="17" />
        </button>
      </div>

      <div
        v-if="current && activeChoices"
        class="choices"
        role="group"
        :aria-label="current.label"
      >
        <button
          v-for="(label, key) in activeChoices"
          :key="key"
          type="button"
          :class="{ selected: editing !== null && draft[current.key] === key }"
          :disabled="interpreting"
          @click="answer(key, true)"
        >
          {{ label }}
        </button>
      </div>
      <form
        v-if="current && !amountEntry"
        class="idea-composer"
        :class="{ 'choice-mode': activeChoices }"
        :aria-busy="interpreting"
        @submit.prevent="answer(input)"
      >
        <textarea
          :disabled="interpreting"
          ref="textbox"
          v-model="input"
          :aria-label="initial ? '평가할 아이디어' : current.label"
          :maxlength="inputLimit"
          :placeholder="
            activeChoices
              ? '위 버튼에서 답을 골라주세요. 직접 입력해도 돼요.'
              : example
          "
          :rows="initial ? 3 : 2"
          @keydown="onKey"
          @paste="onPaste"
          @input="error = ''"
        ></textarea>
        <div class="composer-bottom">
          <span
            ><span :class="{ 'wide-copy': initial }"
              >{{
                initial ? "한 문장으로 시작해도 괜찮아요" : current.label
              }}
              · </span
            ><span class="input-count"
              >{{ input.length.toLocaleString("ko-KR") }}/{{
                inputLimit.toLocaleString("ko-KR")
              }}자</span
            ><span class="keyboard-hint"> · Shift + Enter 줄바꿈</span></span
          >
          <button
            v-if="!current.optional && !current.choices && !guide"
            :disabled="interpreting"
            class="skip"
            type="button"
            @click="
              isPreview ? help() : answer('어떻게 적어야 할지 잘 모르겠어요')
            "
          >
            <span :class="{ 'wide-copy': initial }"
              >어떻게 적을지 모르겠어요</span
            >
            <span v-if="initial" class="compact-copy">작성 도움</span>
          </button>
          <button
            v-if="current.optional && !current.choices"
            :disabled="interpreting"
            class="skip"
            type="button"
            @click="answer('', true)"
          >
            건너뛰기
          </button>
          <button
            class="send-button"
            type="submit"
            :disabled="interpreting || !hasVisibleText(input)"
            :aria-label="
              initial
                ? '아이디어 보내기'
                : editing !== null
                  ? '답변 저장'
                  : '답변 보내기'
            "
          >
            <span v-if="editing !== null">저장</span>
            <AppIcon v-else name="send" :size="22" />
          </button>
        </div>
      </form>
      <form
        v-if="!current && !guide && !isPreview && editing === null"
        class="actions"
        @submit.prevent="answer(input)"
      >
        <input
          aria-label="답변 변경 요청"
          v-model="input"
          placeholder="예: 목표 고객 수정할래"
        />
        <button type="submit" :disabled="saving || !input.trim()">
          보내기
        </button>
      </form>
      <div v-if="initial && !isPreview" class="footnote">
        <p class="wide-copy">
          입력 내용은 비공개로 자동저장돼요. 질문 생성 시 첫 설명을, 분석 시
          아이디어와 평가 근거를 외부 AI에 전달해요. 대화 중에는 현재 답변과
          필요한 이전 대화를 AI가 해석해요.
        </p>
        <details class="compact-copy">
          <summary>비공개 자동저장 · 외부 AI 사용 안내</summary>
          <p>
            질문 생성 시 첫 설명을, 분석 시 아이디어와 평가 근거를 외부 AI에
            전달해요. 대화 중에는 현재 답변과 필요한 이전 대화를 AI가 해석해요.
          </p>
        </details>
      </div>
    </div>
    <ChatToast
      :message="toast.message"
      :sequence="toast.sequence"
      :bottom="toast.bottom"
    />
    <DraftList v-if="initial && !isPreview && showDrafts" @resume="resume" />
  </section>
</template>

<style scoped>
.chat-load-error {
  width: min(760px, calc(100% - 40px));
  margin: 48px auto;
}
.idea-chat {
  width: min(760px, calc(100% - 40px));
  overflow-wrap: anywhere;
  margin: 0 auto;
  display: flex;
  flex-direction: column;
  flex: 1;
  min-height: 0;
  padding-bottom: max(28px, env(safe-area-inset-bottom));
}
.initial {
  justify-content: safe center;
  padding-bottom: 10vh;
  overflow-y: auto;
}
.opening {
  text-align: center;
}
.opening h1 {
  font-size: clamp(24px, 3vw, 34px);
  margin: 15px auto 12px;
  font-weight: 500;
}
.opening p,
.hint {
  color: #6e7582;
  font-size: var(--text-body);
  line-height: 1.75;
}
.footnote {
  font-size: var(--text-body);
  text-align: center;
  color: var(--muted);
  margin-top: 14px;
}
.progress,
.actions,
.finish {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 16px;
  font-size: var(--text-body);
  color: #6e7582;
}
.progress {
  padding: 24px 0 18px;
}
.progress progress {
  appearance: none;
  flex: 1;
  min-width: 0;
  height: 4px;
  accent-color: #3d6cb9;
  border: none;
  border-radius: 999px;
  background: #dce4f0;
  overflow: hidden;
}
progress::-webkit-progress-bar {
  background: #dce4f0;
}
progress::-webkit-progress-value {
  background: #3d6cb9;
  transition: width 0.35s ease;
}
.thread {
  flex: 1;
  min-height: 6rem;
  overflow-y: auto;
  overscroll-behavior: contain;
  padding: 6px 10px 16px 2px;
  scrollbar-width: thin;
  scrollbar-color: #cbd5e1 transparent;
}
.guide {
  display: flex;
  align-items: flex-start;
  gap: 14px;
  margin: 20px 0;
}
.guide.latest {
  width: fit-content;
  max-width: 85%;
  margin: 16px 0 12px;
  padding: 16px 20px;
  border-radius: 18px 18px 18px 4px;
  background: rgba(255, 255, 255, 0.92);
  border: 1px solid #d8e2f0;
  box-shadow: 0 2px 10px rgba(34, 37, 42, 0.045);
  backdrop-filter: blur(4px);
}
.guide.latest > div {
  width: auto;
  max-width: 100%;
}
.guide.latest:has(.amount-entry) {
  width: min(560px, 92%);
}
.guide.latest h2 {
  font-size: 18px;
  margin: 4px 0 6px;
}
.guide.latest .question-meta {
  margin-bottom: 6px;
}
.guide h2 {
  white-space: pre-wrap;
  font-size: 19px;
  margin: 6px 0 8px;
}
.guide p,
.opening p,
.review > p {
  white-space: pre-wrap;
}
.amount-entry {
  margin-top: 18px;
  padding: 18px;
  background: #f4f7fc;
  border: 1px solid #d4dfef;
  border-radius: 12px;
  max-width: 540px;
}
.amount-entry label {
  display: block;
  margin-bottom: 10px;
  font-size: var(--text-body);
  color: var(--muted);
}
.amount-row {
  display: flex;
  align-items: center;
  gap: 10px;
}
.won-input {
  display: flex;
  align-items: center;
  gap: 12px;
  min-width: 0;
  flex: 1;
  border: 1px solid #cbd5e1;
  border-radius: 8px;
  background: #ffffff;
  padding: 0 14px;
}
.won-input:focus-within {
  border-color: #3d6cb9;
  box-shadow: 0 0 0 3px rgba(61, 108, 185, 0.12);
}
.won-input input {
  width: 100%;
  min-width: 0;
  border: 0;
  background: transparent;
  box-shadow: none;
  padding: 14px 0;
  font-size: 16px;
  text-align: right;
  color: #22252a;
  outline: none;
}
.won-input input:focus {
  box-shadow: none;
}
.won-input span {
  flex: none;
  font-size: 15px;
}
.amount-actions {
  display: flex;
  justify-content: space-between;
  gap: 12px;
  margin-top: 12px;
}
.amount-actions button {
  background: none;
  color: var(--muted);
  padding: 4px 0;
  font-size: var(--text-body);
}
.assistant-message,
.answer-proposal {
  font-size: 15px;
  font-weight: 400;
  line-height: 1.8;
  white-space: pre-wrap;
  overflow-wrap: anywhere;
}
.assistant-message {
  line-height: 1.95;
}
.assistant-message p {
  margin: 0;
}
.assistant-message p + p {
  margin-top: 14px;
}
.guide > div {
  min-width: 0;
  width: 100%;
}
.answer-proposal {
  margin-top: 14px;
  padding: 16px 18px;
  background: #f4f7fc;
  border: 1px solid #d4dfef;
  border-radius: 12px;
  color: #22252a;
}
.answer-proposal p {
  margin: 0;
}
.generation-status {
  margin: 20px 0 8px;
  max-width: 400px;
  font-size: var(--text-body);
  color: #3d6cb9;
  font-weight: 500;
  outline: none;
}
.generation-bar {
  height: 4px;
  margin-top: 10px;
  overflow: hidden;
  background: #dce4f0;
  border-radius: 999px;
}
.generation-bar span {
  display: block;
  width: 38%;
  height: 100%;
  background: #3d6cb9;
  animation: generating 1.2s ease-in-out infinite alternate;
}
@keyframes generating {
  from {
    transform: translateX(-50%);
  }
  to {
    transform: translateX(210%);
  }
}
.idea-composer.choice-mode {
  background: #f4f7fc;
  border-color: #dce4f0;
  box-shadow: none;
}
.idea-composer.choice-mode textarea {
  color: #3a3f47;
}
.idea-composer.choice-mode textarea::placeholder {
  color: #6e7582;
}
@media (prefers-reduced-motion: reduce) {
  .generation-bar span {
    animation: none;
    width: 100%;
    opacity: 0.65;
  }
}
.question-hint {
  display: block;
  line-height: 1.95;
  margin-top: 12px;
}
.example {
  color: var(--muted);
  font-size: var(--text-body);
  line-height: 1.8;
  margin-top: 12px;
}
.question-meta {
  display: flex;
  align-items: center;
  gap: 8px;
  margin-bottom: 10px;
}
.opening .question-meta {
  justify-content: center;
}
.requirement {
  color: #555c68;
  font-size: var(--text-body);
  background: #ffffff;
  border: 1px solid #d4dfef;
  border-radius: 5px;
  padding: 2px 6px;
}
.cost-proposal {
  white-space: pre-wrap;
  line-height: 1.8;
}
.cost-proposal {
  border-left: 2px solid var(--purple);
  padding: 8px 14px;
  margin-top: 14px;
}
.reply .edit-answer {
  display: grid;
  place-items: center;
  min-width: 36px;
  min-height: 36px;
  border-radius: 8px;
}
.reply .edit-answer:hover:not(:disabled) {
  background: rgba(255, 255, 255, 0.78);
}
.reply .edit-answer:focus-visible {
  outline: 2px solid var(--purple);
  outline-offset: 2px;
}
.speaker {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  font-size: var(--text-meta);
  font-weight: 600;
  color: var(--lavender);
}
.speaker-logo {
  height: 15px;
  width: auto;
  display: block;
}
.speaker-ai {
  font-size: var(--text-meta);
  font-weight: 700;
  color: #3d6cb9;
  letter-spacing: 0.02em;
  line-height: 1;
}
.guide.past {
  width: fit-content;
  max-width: 85%;
  margin: 14px 0 10px;
  padding: 11px 16px;
  border-radius: 18px 18px 18px 4px;
  background: rgba(255, 255, 255, 0.76);
  border: 1px solid #dfe7f4;
  box-shadow: 0 1px 4px rgba(34, 37, 42, 0.03);
  font-size: var(--text-body);
  line-height: 1.7;
  color: #3a3f47;
  align-items: flex-start;
}
.guide.past > div {
  width: auto;
}
.reply {
  display: flex;
  align-items: flex-end;
  flex-direction: column;
  gap: 4px;
  margin: 8px 0 24px;
}
.reply p {
  white-space: pre-wrap;
  max-width: 85%;
  padding: 11px 16px;
  border-radius: 18px 18px 4px 18px;
  background: #dce8fb;
  border: 1px solid #b8d0f5;
  box-shadow: 0 2px 8px rgba(61, 108, 185, 0.08);
  color: #1f3a66;
  font-size: 15px;
  line-height: 1.75;
}
.reply button,
.actions button,
.skip {
  background: transparent;
  font-size: var(--text-body);
  color: #6e7582;
  padding: 4px 8px;
}
.reply button:hover,
.actions button:hover,
.skip:hover {
  color: var(--lavender);
}
.skip {
  margin-left: auto;
}
.actions,
.form-error {
  margin: 6px 0 12px;
}
.idea-composer textarea:focus-visible {
  outline: none;
}
.dock {
  flex: none;
}
.idea-chat:not(.initial) .idea-composer {
  margin-top: 8px;
  padding: 16px 19px 12px;
}
.idea-chat:not(.initial) textarea {
  min-height: 48px;
}
.choices {
  display: flex;
  flex-wrap: wrap;
  gap: 9px;
  padding: 15px 0 0;
  border-top: 1px solid var(--border);
}
.choices button {
  background: #ffffff;
  border: 1px solid #dce4f0;
  color: #22252a;
  border-radius: 18px;
  padding: 12px 18px;
  font-size: var(--text-body);
  text-align: left;
  word-break: keep-all;
}
.choices button:hover,
.choices .selected {
  border-color: #3d6cb9;
  background: #ebf1fc;
  color: #1f3a66;
}
.review {
  border: 1px solid #e4e9f2;
  border-radius: 18px;
  padding: 24px;
  background: #ffffff;
}
.review h2 {
  font-size: 20px;
}
.review p {
  margin: 6px 0 18px;
}
.review button {
  border-top: 1px solid var(--border);
  width: 100%;
  display: grid;
  grid-template-columns: 132px 1fr 18px;
  gap: 8px;
  align-items: center;
  padding: 13px 0;
  text-align: left;
  background: none;
}
.review button span,
.review svg {
  font-size: var(--text-badge);
  color: var(--muted);
}
.review button .review-value {
  font-weight: 400;
  font-size: 15px;
  line-height: 1.8;
  padding: 12px 16px;
  background: #f4f7fc;
  border: 1px solid #dce4f0;
  color: #22252a;
  border-radius: 10px;
  overflow-wrap: anywhere;
  white-space: pre-wrap;
}
.review button:hover .review-value {
  color: var(--lavender);
}
.finish {
  padding-top: 14px;
}
@media (prefers-reduced-motion: no-preference) {
  .reply,
  .latest,
  .review {
    animation: appear 0.32s ease-out both;
  }
  .latest {
    animation-delay: 0.16s;
  }
  .initial .opening {
    animation: appear 0.4s ease-out both;
  }
  @keyframes appear {
    from {
      opacity: 0;
      transform: translateY(10px);
    }
    to {
      opacity: 1;
      transform: none;
    }
  }
}
.compact-copy {
  display: none;
}
@media (max-width: 640px) {
  .initial .wide-copy,
  .opening .example {
    display: none;
  }
  .initial .compact-copy {
    display: block;
  }
  .opening h1,
  .opening p,
  .footnote {
    text-wrap: balance;
    word-break: keep-all;
  }
  .initial .composer-bottom {
    gap: 6px;
    flex-wrap: wrap;
  }
  .initial .skip {
    white-space: nowrap;
    padding-inline: 4px;
  }
  .initial textarea {
    word-break: keep-all;
    overflow-wrap: anywhere;
  }
  .footnote summary {
    cursor: pointer;
    color: var(--blue-ink);
    padding-block: 5px;
  }
  .footnote details p {
    text-align: left;
    margin-top: 6px;
  }
  .idea-chat {
    padding-bottom: max(16px, env(safe-area-inset-bottom));
  }
  .initial {
    padding-bottom: 6vh;
  }
  .opening p,
  .hint {
    font-size: var(--text-body);
  }
  .progress {
    padding: 14px 0;
  }
  .guide {
    gap: 9px;
    margin: 12px 0;
  }
  .guide.latest {
    max-width: 92%;
    padding: 14px 16px;
    border-radius: 16px 16px 16px 4px;
  }
  .guide.past {
    max-width: 92%;
    padding: 10px 14px;
    border-radius: 16px 16px 16px 4px;
    font-size: var(--text-body);
  }
  .guide.latest h2 {
    font-size: 16px;
  }
  .guide h2 {
    font-size: 17px;
  }
  .reply p {
    font-size: var(--text-body);
    padding: 10px 14px;
    max-width: 92%;
  }
  .idea-chat .idea-composer textarea {
    font-size: 16px;
    line-height: 1.5;
  }
  .choices {
    gap: 6px;
    padding-top: 10px;
  }
  .choices button {
    padding: 10px 12px;
    font-size: var(--text-body);
  }
  .review {
    padding: 16px;
  }
  .review button {
    grid-template-columns: 1fr 16px;
  }
  .review button .review-value {
    grid-column: 1;
  }
  .review svg {
    grid-column: 2;
    grid-row: 1/3;
  }
}
@media (max-height: 550px) {
  .opening p,
  .keyboard-hint {
    display: none;
  }
  .opening h1 {
    font-size: 20px;
  }
  .initial .idea-composer {
    margin-top: 10px;
  }
  .progress {
    padding: 6px 0;
  }
  .idea-chat:not(.initial) textarea {
    height: 32px;
    min-height: 32px;
  }
}
</style>
