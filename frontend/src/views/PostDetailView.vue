<script setup>
import { onMounted, ref } from "vue";
import { useRouter, useRoute } from "vue-router";
import { useWorkspaceStore } from "../stores/workspace";
import { usePreview } from "../composables/usePreview";
import { categories } from "../data/preview";
import { api, apiError } from "../api/client";
import AppIcon from "../components/common/AppIcon.vue";
import PostComments from "../components/PostComments.vue";
import IdeaSkeleton from "../components/IdeaSkeleton.vue";
import { useAuthStore } from "../stores/auth";
const auth = useAuthStore();
const router = useRouter();
const route = useRoute();
const workspace = useWorkspaceStore();
const { isPreview } = usePreview();
const post = ref(null);
const error = ref("");
const busy = ref(false);
const actionError = ref("");
async function change(action) {
  if (busy.value || isPreview.value) return;
  if (
    action === "delete" &&
    !window.confirm("글과 모든 댓글을 삭제할까요? 삭제 후 복구할 수 없어요.")
  )
    return;
  busy.value = true;
  actionError.value = "";
  const url = `/community/posts/${post.value.id}/`;
  try {
    if (action === "delete") {
      await api.delete(url);
      await router.replace("/community");
      return;
    }
    const { data } = await api.post(url + action + "/");
    if (action === "like")
      Object.assign(post.value, {
        is_liked: data.liked,
        like_count: data.like_count,
      });
    else
      Object.assign(post.value, {
        is_bookmarked: data.bookmarked,
        bookmark_count: data.bookmark_count,
      });
  } catch (e) {
    actionError.value = apiError(e);
  } finally {
    busy.value = false;
  }
}
const loading = ref(true);
onMounted(load);
async function load() {
  error.value = "";
  loading.value = true;
  try {
    if (isPreview.value)
      post.value = workspace.posts.find(
        (item) => String(item.id) === route.params.id,
      );
    else {
      const { data } = await api.get(`/community/posts/${route.params.id}/`);
      post.value = data;
    }
  } catch (e) {
    error.value = apiError(e);
  } finally {
    loading.value = false;
  }
}
</script>
<template>
  <section class="container inner-page article-page">
    <RouterLink to="/community" class="back-link"
      ><AppIcon name="back" :size="16" />커뮤니티</RouterLink
    >
    <IdeaSkeleton v-if="loading" label="게시글을 불러오고 있어요" />
    <div v-else-if="error || !post" class="panel empty-state" role="alert">
      <p>{{ error || "게시글을 찾을 수 없어요." }}</p>
      <button v-if="error" class="quiet-button" @click="load">다시 시도</button>
    </div>
    <template v-else
      ><article class="panel article-panel">
        <span class="category-text">{{ categories[post.category] }}</span>
        <h1>{{ post.title }}</h1>
        <p class="post-meta">
          {{
            typeof post.author === "object"
              ? post.author.nickname
              : post.author
          }}<span>{{
            post.time || new Date(post.created_at).toLocaleDateString("ko-KR")
          }}</span>
        </p>
        <div class="article-body">{{ post.content }}</div>

        <aside v-if="post.public_summary" class="notice-panel">
          <strong>공개 요약</strong>
          <p>{{ post.public_summary }}</p>
        </aside>
        <p class="small muted" v-if="post.tags?.length">
          {{ post.tags.map((t) => "#" + t).join(" ") }}
        </p>
        <div class="actions">
          <template v-if="!isPreview">
            <button
              class="button button-secondary button-small"
              :disabled="busy"
              :aria-pressed="post.is_liked"
              @click="change('like')"
            >
              좋아요 {{ post.like_count }}
            </button>
            <button
              class="button button-secondary button-small"
              :disabled="busy"
              :aria-pressed="post.is_bookmarked"
              @click="change('bookmark')"
            >
              {{ post.is_bookmarked ? "북마크 해제" : "북마크" }}
            </button>
          </template>
          <template
            v-if="
              isPreview
                ? post.author === '나'
                : post.author.id === auth.user?.id
            "
          >
            <RouterLink :to="`/community/${post.id}/edit`" class="text-link"
              >글 수정<AppIcon :size="16"
            /></RouterLink>
            <button
              v-if="!isPreview"
              class="quiet-button"
              :disabled="busy"
              @click="change('delete')"
            >
              글 삭제
            </button>
          </template>
        </div>
        <p v-if="actionError" role="alert" class="form-error">
          {{ actionError }}
        </p>
      </article>
      <PostComments :post-id="post.id" :preview="isPreview" />
    </template>
  </section>
</template>
<style scoped>
article {
  overflow-wrap: anywhere;
}
aside p {
  white-space: pre-wrap;
}
.actions {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 14px;
  margin-top: 20px;
}
[aria-pressed="true"] {
  border-color: currentColor;
}
</style>
