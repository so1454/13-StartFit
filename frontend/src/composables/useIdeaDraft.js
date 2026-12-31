import { ref } from "vue";
import { api, apiError } from "../api/client";

export function useIdeaDraft() {
  const state = ref(""),
    failure = ref(""),
    conflict = ref(false);
  let key, revision, pending, running, creating, submitted;
  function restore(data) {
    key = data.id;
    revision = data.revision;
    state.value = "저장 완료";
  }
  async function drain() {
    while (pending) {
      const body = pending;
      pending = null;
      try {
        if (!key) key = crypto.randomUUID();
        if (!revision) {
          // A retry must use the same UUID and initial snapshot.
          creating ??= body;
          const { data, status } = await api.post("/ideas/drafts/", {
            id: key,
            ...creating,
          });
          if (status === 200 && data.revision !== 1) {
            conflict.value = true;
            throw new Error();
          }
          revision = data.revision;
          if (body !== creating && !pending) pending = body;
          creating = null;
        } else {
          const { data } = await api.patch("/ideas/drafts/" + key + "/", {
            revision,
            ...body,
          });
          revision = data.revision;
        }
      } catch (e) {
        pending ??= body;
        conflict.value ||= [404, 409].includes(e.response?.status);
        failure.value = conflict.value
          ? "다른 화면에서 바뀌거나 삭제된 초안이에요. 현재 입력을 유지하고 있어요."
          : apiError(e);
        state.value = "저장 실패";
        return;
      }
    }
    state.value = "저장 완료";
  }
  function flush(body) {
    if (body) pending = body;
    if (!pending || conflict.value || running) return running;
    failure.value = "";
    state.value = "저장 중…";
    running = drain().finally(() => {
      running = null;
    });
    return running;
  }
  async function submit() {
    await flush();
    if (pending || failure.value || !revision) return null;
    try {
      const { data } = await api.post("/ideas/drafts/" + key + "/submit/", {
        revision,
      });
      submitted = data;
      return data;
    } catch (e) {
      if (e.response?.status === 409) {
        conflict.value = true;
        failure.value = e.response.data.error.message;
      }
      throw e;
    }
  }
  return {
    state,
    failure,
    conflict,
    restore,
    flush,
    submit,
    unsaved: () => !submitted && Boolean(pending || running),
  };
}
