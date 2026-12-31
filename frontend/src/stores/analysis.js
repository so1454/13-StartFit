import { defineStore } from "pinia";
import { computed, ref } from "vue";
import { api } from "../api/client";

export const stages = {
  STRUCTURE: "아이디어 구조화",
  COMPANIES: "유사 기업 탐색",
  MARKET: "시장·특허 분석",
  RISKS: "리스크 진단 및 맞춤 추천",
  REPORT: "종합 평가 보고서 생성",
};
export const running = (job) => ["QUEUED", "RUNNING"].includes(job?.status);
export const stageLabel = (job) =>
  job.status === "QUEUED" ? "분석 대기 중" : stages[job.stage] + " 중";

export const useAnalysisStore = defineStore("analysis", () => {
  const jobs = ref([]);
  const notices = ref([]);
  const stale = ref(false);
  const count = computed(() => jobs.value.filter(running).length);
  const current = (idea, version) =>
    jobs.value.find((j) => j.idea_id === idea && j.version_no === version);
  let timer,
    generation = 0,
    owner = null;
  const expiry = new Map();
  function dismiss(id) {
    clearTimeout(expiry.get(id));
    expiry.delete(id);
    notices.value = notices.value.filter((j) => j.job_id !== id);
  }
  function reset(userId) {
    generation++;
    owner = userId;
    clearTimeout(timer);
    for (const id of expiry.keys()) dismiss(id);
    jobs.value = [];
    stale.value = false;
    if (owner) refresh();
  }
  async function refresh() {
    if (!owner) return;
    clearTimeout(timer);
    const token = ++generation;
    try {
      const { data } = await api.get("/analysis-jobs/");
      if (token !== generation) return;
      for (const job of data) {
        const prev = jobs.value.find((j) => j.job_id === job.job_id);
        if (running(prev) && !running(job)) {
          notices.value.push(job);
          expiry.set(
            job.job_id,
            setTimeout(() => dismiss(job.job_id), 9000),
          );
        }
      }
      jobs.value = data;
      stale.value = false;
    } catch {
      if (token === generation) stale.value = true;
    } finally {
      if (token === generation)
        timer = setTimeout(
          refresh,
          stale.value ? 10000 : count.value ? 2500 : 30000,
        );
    }
  }
  async function start(url, params) {
    const session = owner;
    const { data } = await api.post(url, params, {
      headers: { Prefer: "respond-async" },
    });
    if (session !== owner || !owner) return;
    if (running(data)) {
      jobs.value = [
        data,
        ...jobs.value.filter(
          (j) => j.idea_id !== data.idea_id || j.version_no !== data.version_no,
        ),
      ];
    }
    refresh();
    return data;
  }
  return {
    jobs,
    notices,
    stale,
    count,
    current,
    reset,
    refresh,
    start,
    dismiss,
  };
});
