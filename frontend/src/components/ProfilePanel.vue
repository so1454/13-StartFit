<script setup>
import { computed, onMounted, onBeforeUnmount, ref } from "vue";
import { useRoute } from "vue-router";
import { api, apiError } from "../api/client";
import IdeaSkeleton from "./IdeaSkeleton.vue";
import { industries, stages } from "../data/profile";
import { useAuthStore } from "../stores/auth";

const auth = useAuthStore();
const controller = new AbortController();
const profile = ref(useRoute().meta.profileRestored ? auth.user : null);
const draft = ref(null);
const busy = ref(false);
const error = ref("");
const message = ref("");
const tags = computed(() => [
  ...new Set([...industries, ...profile.value.interest_fields]),
]);

async function request(changes) {
  if (busy.value) return;
  busy.value = true;
  error.value = "";
  message.value = "";
  try {
    const { data } = await api.request({
      url: "/accounts/me/",
      method: changes ? "patch" : "get",
      data: changes,
      signal: controller.signal,
    });
    if (controller.signal.aborted || auth.user?.id !== data.id) return;
    auth.user = data;
    profile.value = data;
    draft.value = null;
    if (changes) message.value = "프로필을 저장했어요.";
  } catch (e) {
    if (!controller.signal.aborted) error.value = apiError(e);
  } finally {
    busy.value = false;
  }
}

onMounted(() => {
  if (!profile.value) request();
});
onBeforeUnmount(() => controller.abort());

function edit() {
  const { nickname, startup_stage, interest_fields, bio } = profile.value;
  draft.value = {
    nickname,
    startup_stage,
    interest_fields: [...interest_fields],
    bio,
  };
  message.value = "";
}

function toggle(tag) {
  const selected = draft.value.interest_fields;
  draft.value.interest_fields = selected.includes(tag)
    ? selected.filter((value) => value !== tag)
    : [...selected, tag];
}

function save() {
  const { nickname, startup_stage, interest_fields, bio } = draft.value;
  if (!nickname.trim()) {
    error.value = "닉네임을 비워둘 수 없어요.";
    return;
  }
  const current = profile.value;
  const changes = {};
  if (nickname.trim() !== current.nickname) changes.nickname = nickname.trim();
  if (startup_stage !== current.startup_stage)
    changes.startup_stage = startup_stage;
  if (bio.trim() !== current.bio) changes.bio = bio.trim();
  if (
    interest_fields.length !== current.interest_fields.length ||
    interest_fields.some((tag) => !current.interest_fields.includes(tag))
  ) {
    changes.interest_fields = interest_fields;
  }
  if (Object.keys(changes).length) return request(changes);
  error.value = "";
  draft.value = null;
  message.value = "변경된 내용이 없어요.";
}
</script>

<template>
  <section class="panel detail-panel profile" aria-labelledby="profile-title">
    <div class="profile-header">
      <h2 id="profile-title">내 프로필</h2>
      <button
        v-if="profile && !draft"
        class="button button-secondary"
        @click="edit"
      >
        프로필 수정
      </button>
    </div>
    <IdeaSkeleton
      v-if="busy && !profile"
      layout="profile"
      :rows="6"
      label="프로필을 불러오고 있어요"
    />
    <template v-if="profile">
      <dl class="detail-list">
        <div>
          <dt>아이디</dt>
          <dd>{{ profile.username }}</dd>
        </div>
        <div>
          <dt>이메일</dt>
          <dd>{{ profile.email || "미등록" }}</dd>
        </div>
        <template v-if="!draft">
          <div>
            <dt>닉네임</dt>
            <dd>{{ profile.nickname || "미등록" }}</dd>
          </div>
          <div>
            <dt>창업 단계</dt>
            <dd>{{ stages[profile.startup_stage] || "미선택" }}</dd>
          </div>
          <div>
            <dt>관심 분야</dt>
            <dd>{{ profile.interest_fields.join(", ") || "미선택" }}</dd>
          </div>
          <div>
            <dt>소개</dt>
            <dd>{{ profile.bio || "미등록" }}</dd>
          </div>
        </template>
      </dl>
      <form v-if="draft" @submit.prevent="save">
        <fieldset :disabled="busy" class="profile-fields">
          <label class="field"
            >닉네임
            <input
              v-model="draft.nickname"
              required
              maxlength="50"
              autocomplete="nickname"
            />
          </label>
          <label class="field"
            >현재 창업 단계
            <select v-model="draft.startup_stage" required>
              <option disabled value="">직접 선택해주세요</option>
              <option v-for="(label, code) in stages" :key="code" :value="code">
                {{ label }}
              </option>
            </select>
          </label>
          <p class="field-hint">
            창업 단계를 바꿔도 기존 아이디어 버전과 보고서는 그대로 유지돼요.
          </p>
          <fieldset class="field auth-interests">
            <legend>
              관심 분야<span class="optional-label">선택 · 복수 선택 가능</span>
            </legend>
            <div>
              <button
                v-for="tag in tags"
                :key="tag"
                type="button"
                :aria-pressed="draft.interest_fields.includes(tag)"
                @click="toggle(tag)"
              >
                {{ tag }}
              </button>
            </div>
          </fieldset>
          <label class="field"
            >소개
            <textarea
              v-model="draft.bio"
              rows="3"
              placeholder="나를 소개하는 글을 적어주세요 (선택)"
            ></textarea>
          </label>
          <p class="field-hint">
            닉네임, 창업 단계, 관심 분야, 소개는 공개 프로필에 표시돼요.
          </p>
          <div class="form-actions">
            <button
              type="button"
              class="button button-secondary"
              @click="
                draft = null;
                error = '';
              "
            >
              취소
            </button>
            <button class="button button-primary" type="submit">
              {{ busy ? "저장 중…" : "저장" }}
            </button>
          </div>
        </fieldset>
      </form>
    </template>
    <p v-if="message" role="status" class="field-hint">{{ message }}</p>
    <p v-if="error" role="alert" class="form-error">{{ error }}</p>
    <button
      v-if="!profile && !busy"
      class="button button-secondary"
      @click="request()"
    >
      다시 시도
    </button>
  </section>
</template>

<style scoped>
.profile {
  margin-top: 24px;
  padding-block: 24px;
  overflow-wrap: anywhere;
}
.profile-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  flex-wrap: wrap;
}
.profile-header h2 {
  font-size: 18px;
}
.profile-fields {
  border: 0;
  margin: 0;
  padding: 0;
  min-width: 0;
}
.auth-interests button {
  max-width: 100%;
  overflow-wrap: anywhere;
}
</style>
