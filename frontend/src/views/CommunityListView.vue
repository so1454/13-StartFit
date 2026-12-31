<script setup>
import { computed, onUnmounted, ref, watch } from "vue";
import { useWorkspaceStore } from "../stores/workspace";
import { usePreview } from "../composables/usePreview";
import { categories } from "../data/preview";
import { api, apiError } from "../api/client";
import AppIcon from "../components/common/AppIcon.vue";
import IdeaSkeleton from "../components/IdeaSkeleton.vue";
const workspace = useWorkspaceStore();
const { isPreview } = usePreview();
const category = ref("");
const search = ref("");
const items = ref([]);
const loading = ref(false);
const showSkeleton = ref(false);
const loaded = ref(false);
let skeletonTimer;
function clearSkeleton() {
  clearTimeout(skeletonTimer);
  showSkeleton.value = false;
}
onUnmounted(() => {
  generation++;
  clearSkeleton();
});
const error = ref("");
const sort = ref("latest");
const mine = ref(false);
const bookmarked = ref(false);
const page = ref(1);
const next = ref(false);
const filtered = computed(() => {
  if (!isPreview.value) return items.value;
  const q = search.value.trim().toLowerCase();
  return workspace.posts.filter(
    (post) =>
      (!category.value || post.category === category.value) &&
      (post.title + post.content).toLowerCase().includes(q),
  );
});
let generation = 0;
async function load() {
  if (isPreview.value) return;
  const id = ++generation;
  error.value = "";
  loading.value = true;
  clearSkeleton();
  skeletonTimer = setTimeout(() => {
    if (id === generation) showSkeleton.value = true;
  }, 350);
  const term = search.value.trim();
  try {
    const { data } = await api.get("/community/posts/", {
      params: {
        category: category.value || undefined,
        sort: sort.value,
        page: page.value,
        mine: mine.value || undefined,
        bookmarked: bookmarked.value || undefined,
        ...(term.startsWith("#")
          ? { tag: term.slice(1) }
          : { q: term || undefined }),
      },
    });
    if (id !== generation) return;
    loaded.value = true;
    items.value = data.results;
    next.value = Boolean(data.next);
  } catch (e) {
    if (id === generation) error.value = apiError(e);
  } finally {
    if (id === generation) {
      clearSkeleton();
      loading.value = false;
    }
  }
}
watch(
  [category, sort, mine, bookmarked, search],
  (values, previous, onCleanup) => {
    page.value = 1;
    generation++;
    clearSkeleton();
    error.value = "";
    if (isPreview.value) {
      loading.value = false;
      return;
    }
    if (previous.length && values[4] !== previous[4]) {
      loading.value = true;
      const timer = setTimeout(load, 300);
      onCleanup(() => clearTimeout(timer));
    } else load();
  },
  { immediate: true },
);
function turn(delta) {
  page.value += delta;
  load();
}
</script>
<template>
  <section class="container inner-page community-page">
    <div class="page-heading heading-row">
      <div>
        <span class="eyebrow">COMMUNITY</span>
        <h1>창업의 고민과 경험을 나눠요</h1>
        <p>혼자 고민하던 질문도, 직접 얻은 경험도 함께 이야기해요.</p>
      </div>
      <RouterLink to="/community/new" class="button button-primary"
        ><AppIcon name="plus" :size="17" />글쓰기</RouterLink
      >
    </div>
    <div class="community-toolbar">
      <div class="filter-tabs" role="group" aria-label="게시글 분류">
        <button
          :class="{ active: !category }"
          :aria-pressed="!category"
          @click="category = ''"
        >
          전체</button
        ><button
          v-for="(label, value) in categories"
          :key="value"
          :class="{ active: category === value }"
          :aria-pressed="category === value"
          @click="category = value"
        >
          {{ label }}
        </button>
      </div>
      <label class="search-field"
        ><AppIcon name="search" :size="17" /><span class="sr-only"
          >게시글 검색</span
        ><input
          v-model="search"
          type="search"
          placeholder="관심 있는 이야기 검색"
      /></label>
    </div>
    <div v-if="!isPreview" class="post-meta controls">
      <label><input type="checkbox" v-model="mine" /> 내 글</label>
      <label><input type="checkbox" v-model="bookmarked" /> 북마크</label>
      <select aria-label="게시글 정렬" v-model="sort">
        <option value="latest">최신순</option>
        <option value="likes">좋아요순</option>
      </select>
      <span>#태그로도 검색할 수 있어요.</span>
    </div>
    <IdeaSkeleton
      layout="posts"
      v-if="showSkeleton"
      label="게시글 목록을 불러오고 있어요"
    />
    <div v-else-if="error" class="panel empty-state" role="alert">
      <p>{{ error }}</p>
      <button class="button button-secondary" @click="load">다시 시도</button>
    </div>
    <div
      v-else-if="isPreview || loaded"
      class="panel post-list"
      :aria-busy="loading"
    >
      <div v-if="!filtered.length" class="empty-state">
        <AppIcon name="search" :size="28" />
        <h2>아직 표시할 이야기가 없어요</h2>
        <p>다른 검색어나 분류를 선택하거나 첫 글을 남겨주세요.</p>
      </div>
      <RouterLink
        v-for="post in filtered"
        :key="post.id"
        :to="`/community/${post.id}`"
        class="post-row"
        ><div class="post-content">
          <span class="category-text">{{ categories[post.category] }}</span>
          <h2>{{ post.title }}</h2>
          <p>{{ post.content }}</p>
          <div class="post-meta">
            <span v-if="!isPreview">좋아요 {{ post.like_count }}</span>
            <span>{{
              typeof post.author === "object"
                ? post.author.nickname
                : post.author
            }}</span><span>{{
              post.time || new Date(post.created_at).toLocaleDateString("ko-KR")
            }}</span>
          </div>
        </div>
        <span class="comment-count"
          ><AppIcon name="chat" :size="20" /><span class="sr-only">댓글</span
          >{{ post.comments ?? post.comment_count }}</span
        ></RouterLink
      >
    </div>
    <nav
      v-if="!showSkeleton && (page > 1 || (!error && next))"
      aria-label="게시글 페이지"
      class="form-actions"
    >
      <button
        class="quiet-button"
        :disabled="loading || page === 1"
        @click="turn(-1)"
      >
        이전
      </button>
      <span>{{ page }} 페이지</span>
      <button
        class="quiet-button"
        :disabled="loading || !next || !!error"
        @click="turn(1)"
      >
        다음
      </button>
    </nav>
    <p v-if="isPreview" class="small muted list-footnote">
      위 게시글과 댓글 수는 화면 구성을 확인하기 위한 가상 예시예요.
    </p>
  </section>
</template>
<style scoped>
.controls {
  display: flex;
  flex-wrap: wrap;
  margin: 0 0 16px;
  align-items: center;
  gap: 16px;
  font-size: var(--text-body);
  color: #6e7582;
}
.controls label {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  color: #3a3f47;
  cursor: pointer;
}
.controls select {
  width: auto;
  min-width: 108px;
  color: #22252a;
  background: var(--surface, #ffffff);
  border-radius: 8px;
  padding: 6px 12px;
  font-size: var(--text-reading);
}
.post-content {
  overflow-wrap: anywhere;
}
</style>
