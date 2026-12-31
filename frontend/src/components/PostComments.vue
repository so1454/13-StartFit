<script setup>
import { ref, computed, onMounted } from "vue";
import { api, apiError } from "../api/client";
import { useAuthStore } from "../stores/auth";
import { useWorkspaceStore } from "../stores/workspace";
import IdeaSkeleton from "./IdeaSkeleton.vue";
const props = defineProps({
  postId: { type: [Number, String], required: true },
  preview: Boolean,
});
const auth = useAuthStore();
const workspace = useWorkspaceStore();
const url = `/community/posts/${props.postId}/comments/`;
const entries = ref([]);
const loading = ref(true);
const failed = ref("");
const busy = ref(false);
const error = ref("");
const comment = ref("");
const target = ref(null);
const mode = ref("");
const draft = ref("");
const ordered = computed(() => {
  const children = new Map();
  for (const entry of entries.value) {
    const parent = entry.parent_id ?? null;
    if (!children.has(parent)) children.set(parent, []);
    children.get(parent).push(entry);
  }
  const result = [];
  const stack = [...(children.get(null) || [])].reverse();
  while (stack.length) {
    const entry = stack.pop();
    result.push(entry);
    const replies = children.get(entry.id) || [];
    for (let i = replies.length - 1; i >= 0; i--) stack.push(replies[i]);
  }
  return result;
});
async function load() {
  loading.value = true;
  failed.value = "";
  try {
    if (props.preview) {
      workspace.comments[props.postId] ??= [];
      entries.value = workspace.comments[props.postId];
    } else entries.value = (await api.get(url)).data;
  } catch (e) {
    failed.value = apiError(e);
  } finally {
    loading.value = false;
  }
}
onMounted(load);
function start(entry = null, action = "") {
  target.value = entry;
  mode.value = action;
  draft.value = action === "edit" ? entry.content : "";
  error.value = "";
}
async function submit(action, entry) {
  if (busy.value) return;
  const content = (action === "add" ? comment.value : draft.value).trim();
  if (action !== "delete" && !content) return;
  if (
    action === "delete" &&
    !window.confirm("이 댓글과 달린 답글을 함께 삭제할까요?")
  )
    return;
  busy.value = true;
  error.value = "";
  try {
    if (props.preview) {
      if (action !== "add") return;
      entries.value.push({ id: Date.now(), content });
      const post = workspace.posts.find((p) => p.id === props.postId);
      if (post) post.comments = (post.comments || 0) + 1;
    } else if (action === "delete") {
      await api.delete(`/community/comments/${entry.id}/`);
      const removed = new Set([entry.id]);
      entries.value = ordered.value.filter((item) => {
        if (removed.has(item.parent_id)) removed.add(item.id);
        return !removed.has(item.id);
      });
    } else if (action === "edit") {
      const { data } = await api.patch(`/community/comments/${entry.id}/`, {
        content,
      });
      Object.assign(entry, data);
    } else {
      const { data } = await api.post(url, {
        content,
        parent_id: entry?.id ?? null,
      });
      entries.value.push(data);
    }
    if (action === "add") comment.value = "";
    else start();
  } catch (e) {
    error.value = apiError(e);
  } finally {
    busy.value = false;
  }
}
</script>
<template>
  <IdeaSkeleton v-if="loading" label="댓글을 불러오고 있어요" />
  <section v-else class="panel comments-panel">
    <div v-if="failed" role="alert">
      {{ failed }}<button class="quiet-button" @click="load">다시 시도</button>
    </div>
    <template v-else>
      <h2>
        댓글 <span class="muted">{{ entries.length }}</span>
      </h2>
      <p v-if="!entries.length" class="muted small">
        {{
          preview
            ? "검수용 댓글을 남겨보세요. 서버에는 저장되지 않아요."
            : "첫 댓글을 남겨보세요."
        }}
      </p>
      <div
        v-for="entry in ordered"
        :key="entry.id"
        class="comment"
        :class="{ reply: entry.parent_id }"
      >
        <span class="small muted">{{
          preview ? "나 · 검수용" : entry.author.nickname
        }}</span>
        <p>{{ entry.content }}</p>
        <div v-if="!preview" class="actions">
          <button
            v-if="!entry.parent_id"
            class="quiet-button"
            :disabled="busy"
            @click="start(entry, 'reply')"
          >
            답글
          </button>
          <template v-if="entry.author.id === auth.user?.id">
            <button
              class="quiet-button"
              :disabled="busy"
              @click="start(entry, 'edit')"
            >
              수정
            </button>
            <button
              class="quiet-button"
              :disabled="busy"
              @click="submit('delete', entry)"
            >
              삭제
            </button>
          </template>
        </div>
        <form v-if="target === entry" @submit.prevent="submit(mode, entry)">
          <textarea
            v-model="draft"
            :aria-label="mode === 'edit' ? '댓글 수정 내용' : '답글 내용'"
            rows="2"
            required
            maxlength="3000"
            :disabled="busy"
          ></textarea>
          <button
            type="button"
            class="quiet-button"
            :disabled="busy"
            @click="start()"
          >
            취소
          </button>
          <button
            class="button button-primary button-small"
            :disabled="busy || !draft.trim()"
          >
            {{ mode === "edit" ? "수정 저장" : "답글 등록" }}
          </button>
        </form>
      </div>
      <p v-if="error" role="alert" class="form-error">{{ error }}</p>
      <form @submit.prevent="submit('add')">
        <label for="comment" class="sr-only">댓글 내용</label>
        <textarea
          id="comment"
          v-model="comment"
          rows="3"
          maxlength="3000"
          placeholder="경험이나 의견을 나눠주세요."
          required
          :disabled="busy"
        ></textarea>
        <button
          class="button button-primary button-small"
          :disabled="busy || !comment.trim()"
        >
          {{ preview ? "검수용 댓글 등록" : "댓글 등록" }}
        </button>
      </form>
    </template>
  </section>
</template>
<style scoped>
.reply {
  margin-left: 24px;
  border-left: 2px solid #bcd3f7;
  padding-left: 16px;
}
.comment p {
  white-space: pre-wrap;
  overflow-wrap: anywhere;
}
.actions {
  display: flex;
  gap: 12px;
  margin-top: 8px;
}
</style>
