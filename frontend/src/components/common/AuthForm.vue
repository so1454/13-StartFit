<script setup>
import { nextTick, reactive, ref } from "vue";
import { useRoute, useRouter } from "vue-router";
import { authDestination } from "../../router";
import { useAuthStore } from "../../stores/auth";
import { apiError } from "../../api/client";
import { industries, stages } from "../../data/profile";
import AppIcon from "./AppIcon.vue";
import { usePreview } from "../../composables/usePreview";

const props = defineProps({ signup: Boolean });
const route = useRoute();
const router = useRouter();
const auth = useAuthStore();
const { isPreview } = usePreview();
const fields = reactive({
  username: "",
  password: "",
  email: "",
  nickname: "",
  password2: "",
  startup_stage: "",
  interest_fields: [],
});
const busy = ref(false);
const error = ref("");
const errors = ref({});
const form = ref(null);

function toggleInterest(tag) {
  errors.value.interest_fields = "";
  const selected = fields.interest_fields;
  fields.interest_fields = selected.includes(tag)
    ? selected.filter((item) => item !== tag)
    : [...selected, tag];
}

async function showErrors(details) {
  for (const [key, messages] of Object.entries(details || {})) {
    const name = key === "password1" ? "password" : key;
    if (Object.hasOwn(fields, name))
      errors.value[name] = Array.isArray(messages)
        ? messages.join(" ")
        : messages;
  }
  await nextTick();
  form.value?.querySelector('[aria-invalid="true"]')?.focus();
}

async function submit() {
  if (busy.value) return;
  error.value = "";
  errors.value = {};
  if (isPreview.value) {
    error.value =
      "화면 검수 모드에서는 실제 가입·로그인을 실행하지 않아요. 상단의 검수 종료 후 이용해주세요.";
    return;
  }
  if (props.signup && fields.password !== fields.password2) {
    await showErrors({ password2: "비밀번호가 일치하지 않아요." });
    return;
  }
  busy.value = true;
  try {
    const payload = props.signup
      ? {
          username: fields.username.trim(),
          email: fields.email.trim(),
          nickname: fields.nickname.trim(),
          password1: fields.password,
          password2: fields.password2,
          startup_stage: fields.startup_stage,
          interest_fields: fields.interest_fields,
        }
      : { username: fields.username.trim(), password: fields.password };
    await auth.authenticate(props.signup ? "signup" : "login", payload);
    await router.replace(authDestination(router, route.query.redirect));
  } catch (e) {
    await showErrors(e.response?.data?.error?.details);
    if (!Object.keys(errors.value).length) error.value = apiError(e);
  } finally {
    fields.password = "";
    fields.password2 = "";
    busy.value = false;
  }
}
</script>

<template>
  <section class="container inner-page auth-page">
    <div class="page-heading">
      <span class="eyebrow">WELCOME TO STARTFIT</span>
      <h1>{{ signup ? "근거 있는 시작을 함께해요" : "다시 만나 반가워요" }}</h1>
      <p>
        {{
          signup
            ? "아이디어를 평가하고 다음 단계를 준비해보세요."
            : "내 아이디어와 평가 이력을 이어서 확인하세요."
        }}
      </p>
    </div>
    <form
      ref="form"
      class="panel auth-panel"
      :aria-busy="busy"
      @submit.prevent="submit"
    >
      <label class="field"
        >아이디
        <input
          v-model="fields.username"
          autocomplete="username"
          maxlength="150"
          required
          :aria-invalid="!!errors.username"
          aria-describedby="username-error"
          @input="errors.username = ''"
        />
      </label>
      <p
        id="username-error"
        v-if="errors.username"
        class="form-error"
        role="alert"
      >
        {{ errors.username }}
      </p>
      <template v-if="signup">
        <label class="field"
          >이메일
          <input
            v-model="fields.email"
            type="email"
            autocomplete="email"
            maxlength="254"
            required
            :aria-invalid="!!errors.email"
            aria-describedby="email-error"
            @input="errors.email = ''"
          />
        </label>
        <p id="email-error" v-if="errors.email" class="form-error" role="alert">
          {{ errors.email }}
        </p>
        <label class="field"
          >닉네임
          <input
            v-model="fields.nickname"
            autocomplete="nickname"
            maxlength="50"
            required
            placeholder="커뮤니티에서 사용할 이름"
            :aria-invalid="!!errors.nickname"
            aria-describedby="nickname-error"
            @input="errors.nickname = ''"
          />
        </label>
        <p
          id="nickname-error"
          v-if="errors.nickname"
          class="form-error"
          role="alert"
        >
          {{ errors.nickname }}
        </p>
      </template>
      <label class="field"
        >비밀번호
        <input
          v-model="fields.password"
          type="password"
          :autocomplete="signup ? 'new-password' : 'current-password'"
          :minlength="signup ? 8 : undefined"
          required
          :aria-invalid="!!errors.password"
          aria-describedby="password-hint password-error"
          @input="errors.password = errors.password2 = ''"
        />
      </label>
      <p
        id="password-error"
        v-if="errors.password"
        class="form-error"
        role="alert"
      >
        {{ errors.password }}
      </p>
      <template v-if="signup">
        <p id="password-hint" class="field-hint">
          8자 이상 입력해 주세요. 숫자만 쓰거나 개인정보와 비슷한 비밀번호는
          사용할 수 없어요.
        </p>
        <label class="field"
          >비밀번호 확인
          <input
            v-model="fields.password2"
            type="password"
            autocomplete="new-password"
            minlength="8"
            required
            :aria-invalid="!!errors.password2"
            aria-describedby="confirm-error"
            @input="errors.password2 = ''"
          />
        </label>
        <p
          id="confirm-error"
          v-if="errors.password2"
          class="form-error"
          role="alert"
        >
          {{ errors.password2 }}
        </p>
        <label class="field"
          >현재 창업 단계
          <select
            v-model="fields.startup_stage"
            required
            :aria-invalid="!!errors.startup_stage"
            aria-describedby="stage-hint stage-error"
            @change="errors.startup_stage = ''"
          >
            <option disabled value="">직접 선택해주세요</option>
            <option v-for="(label, code) in stages" :key="code" :value="code">
              {{ label }}
            </option>
          </select>
        </label>
        <p
          id="stage-error"
          v-if="errors.startup_stage"
          class="form-error"
          role="alert"
        >
          {{ errors.startup_stage }}
        </p>
        <p id="stage-hint" class="field-hint">
          현재 단계에 맞는 지원사업을 검토할 때 참고해요.
        </p>
        <fieldset class="field auth-interests">
          <legend>
            관심 분야<span class="optional-label">선택 · 복수 선택 가능</span>
          </legend>
          <div>
            <button
              v-for="tag in industries"
              :key="tag"
              type="button"
              :aria-pressed="fields.interest_fields.includes(tag)"
              @click="toggleInterest(tag)"
            >
              {{ tag }}
            </button>
          </div>
          <p v-if="errors.interest_fields" class="form-error" role="alert">
            {{ errors.interest_fields }}
          </p>
        </fieldset>
      </template>
      <p v-if="error" class="form-error" role="alert">{{ error }}</p>
      <button
        class="button button-primary full-width"
        type="submit"
        :disabled="busy"
      >
        {{ busy ? "확인하고 있어요…" : signup ? "가입하고 시작하기" : "로그인"
        }}<AppIcon :size="17" />
      </button>
      <p class="auth-switch">
        {{ signup ? "이미 계정이 있나요?" : "아직 계정이 없나요?" }}
        <RouterLink
          :to="{ path: signup ? '/login' : '/signup', query: route.query }"
          >{{ signup ? "로그인" : "회원가입" }}</RouterLink
        >
      </p>
    </form>
  </section>
</template>
