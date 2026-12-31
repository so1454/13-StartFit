<script setup>
import { reactive, ref, onMounted } from "vue";
import { useRoute, useRouter } from "vue-router";
import { categories } from "../data/preview";
import { useWorkspaceStore } from "../stores/workspace";
import { usePreview } from "../composables/usePreview";
import AppIcon from "../components/common/AppIcon.vue";
import { api, apiError } from "../api/client";
import { useAuthStore } from "../stores/auth";
import IdeaSkeleton from "../components/IdeaSkeleton.vue";
const auth = useAuthStore();
const route = useRoute();
const router = useRouter();
const workspace = useWorkspaceStore();
const { isPreview } = usePreview();
const editing = route.name === "post-edit";
const id = route.params.id;
const form = reactive({
  category: "QNA",
  title: "",
  content: "",
  public_summary: "",
});
const sharing = ref(false);
const tags = ref("");
const error = ref("");
const unavailable = ref("");
const loading = ref(editing);
const saving = ref(false);
let existing;
onMounted(load);
async function load() {
  if (!editing) return;
  unavailable.value = "";
  loading.value = true;
  try {
    existing = isPreview.value
      ? workspace.posts.find((p) => String(p.id) === id)
      : (await api.get(`/community/posts/${id}/`)).data;
    if (
      !existing ||
      (isPreview.value
        ? existing.author !== "나"
        : existing.author.id !== auth.user?.id)
    ) {
      unavailable.value = "작성자만 글을 수정할 수 있어요.";
      return;
    }
    for (const key of Object.keys(form)) form[key] = existing[key] ?? "";
    sharing.value = !!form.public_summary;
    tags.value = (existing.tags || []).join(", ");
  } catch (e) {
    unavailable.value = apiError(e);
  } finally {
    loading.value = false;
  }
}
async function save() {
  if (saving.value || loading.value || unavailable.value) return;
  const payload = {
    ...form,
    title: form.title.trim(),
    content: form.content.trim(),
    public_summary: sharing.value ? form.public_summary.trim() : "",
    tags: [
      ...new Set(
        tags.value
          .split(",")
          .map((t) => t.trim().replace(/^#/, ""))
          .filter(Boolean),
      ),
    ],
  };
  if (
    !payload.title ||
    !payload.content ||
    (sharing.value && !payload.public_summary)
  ) {
    error.value = "제목과 내용, 공유하기로 선택한 요약을 입력해주세요.";
    return;
  }
  if (payload.tags.length > 10) {
    error.value = "태그는 10개까지 입력할 수 있어요.";
    return;
  }
  error.value = "";
  saving.value = true;
  try {
    let post;
    if (isPreview.value) {
      post = existing || {
        id: `local-${Date.now()}`,
        author: "나",
        comments: 0,
        time: "검수용 게시글",
      };
      Object.assign(post, payload);
      if (!existing) workspace.posts.unshift(post);
    } else {
      post = (
        await (editing
          ? api.patch(`/community/posts/${id}/`, payload)
          : api.post("/community/posts/", payload))
      ).data;
    }
    await router.push(`/community/${post.id}`);
  } catch (e) {
    error.value = apiError(e);
  } finally {
    saving.value = false;
  }
}
</script>
<template>
  <section class="container inner-page form-page">
    <RouterLink to="/community" class="back-link"
      ><AppIcon name="back" :size="16" />커뮤니티</RouterLink
    >
    <div class="page-heading">
      <span class="eyebrow">COMMUNITY</span>
      <h1>
        {{ route.name === "post-edit" ? "이야기 수정하기" : "이야기 남기기" }}
      </h1>
      <p>
        질문이나 경험을 나눠보세요. 비공개 아이디어는 자동으로 공유되지 않아요.
      </p>
    </div>
    <IdeaSkeleton v-if="loading" label="수정할 글을 불러오고 있어요" />
    <p v-else-if="unavailable" role="alert">
      {{ unavailable }}
      <button v-if="!existing && !isPreview" class="quiet-button" @click="load">
        다시 시도
      </button>
    </p>
    <form v-else class="panel question-panel" @submit.prevent="save">
      <label class="field"
        >분류<select v-model="form.category">
          <option
            v-for="(label, value) in categories"
            :key="value"
            :value="value"
          >
            {{ label }}
          </option>
        </select></label
      ><label class="field"
        >제목<input
          v-model="form.title"
          maxlength="200"
          required
          placeholder="이야기의 제목을 적어주세요." /></label
      ><label class="field"
        >내용<textarea
          v-model="form.content"
          rows="9"
          maxlength="20000"
          required
          placeholder="함께 나누고 싶은 내용을 적어주세요."
        ></textarea>
      </label>
      <label class="field"
        >태그<input v-model="tags" placeholder="쉼표로 구분해 최대 10개"
      /></label>
      <label class="share-toggle"
        ><input type="checkbox" v-model="sharing" /> 아이디어·보고서 요약
        공유</label
      >
      <label v-if="sharing" class="field"
        >공개 요약<textarea
          v-model="form.public_summary"
          required
          rows="3"
          placeholder="회원에게 공개할 내용만 직접 적어주세요."
        ></textarea>
      </label>
      <p v-else-if="existing?.public_summary" class="field-hint">
        저장하면 기존 공개 요약이 삭제돼요.
      </p>
      <p v-if="error" class="form-error" role="alert">{{ error }}</p>
      <div class="form-actions">
        <RouterLink
          :to="editing ? `/community/${id}` : '/community'"
          class="button button-secondary"
          >취소</RouterLink
        ><button :disabled="saving" type="submit" class="button button-primary">
          {{
            saving
              ? "저장 중"
              : editing
                ? "수정 저장"
                : isPreview
                  ? "검수용으로 등록"
                  : "등록"
          }}
        </button>
      </div>
    </form>
  </section>
</template>
<style scoped>
.share-toggle {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  margin-top: 20px;
  font-size: var(--text-body);
  color: #3a3f47;
  cursor: pointer;
}
</style>
