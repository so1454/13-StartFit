import { defineStore } from "pinia";
import { ref } from "vue";
import { blankDraft, samplePosts } from "../data/preview";

export const useWorkspaceStore = defineStore("workspace", () => {
  const draft = ref(blankDraft());
  const ideas = ref([]);
  const posts = ref(samplePosts.map((post) => ({ ...post })));
  const comments = ref({});
  function startDraft(text = "") {
    draft.value = { ...blankDraft(), solution_summary: text.trim() };
  }
  function savePreview(id) {
    // 미확인(null)을 false로 바꾸지 않고 보존합니다. 실제 API 저장은 아직 연결하지 않습니다.
    const key = id || `preview-${Date.now()}`;
    const item = { ...draft.value, id: key, updatedAt: "방금", preview: true };
    const index = ideas.value.findIndex((idea) => idea.id === key);
    if (index < 0) ideas.value.unshift(item);
    else ideas.value[index] = item;
    return key;
  }
  return { draft, ideas, posts, comments, startDraft, savePreview };
});
