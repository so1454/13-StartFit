import { defineStore } from "pinia";
import { ref } from "vue";
import { accountApi, api, logoutApi } from "../api/client";
import { useWorkspaceStore } from "./workspace";

const storageKey = "startfit.refresh";

export const useAuthStore = defineStore("auth", () => {
  const user = ref(null);
  const notice = ref("");
  const expired = ref(false);
  const workspace = useWorkspaceStore();
  let access = "";
  let refresh = "";
  let generation = 0;
  let refreshing = null;
  let restoring = null;

  try {
    refresh = sessionStorage.getItem(storageKey) || "";
  } catch {
    // 저장소 접근이 제한된 환경에서는 현재 페이지에서만 인증을 유지한다.
  }

  function saveTokens(tokens) {
    access = tokens.access;
    refresh = tokens.refresh;
    try {
      if (refresh) sessionStorage.setItem(storageKey, refresh);
      else sessionStorage.removeItem(storageKey);
    } catch {
      // 메모리의 토큰은 로그아웃 시 동일하게 정리한다.
    }
  }

  function clearSession(message) {
    generation++;
    refreshing = null;
    restoring = null;
    saveTokens({ access: "", refresh: "" });
    workspace.startDraft();
    notice.value = message;
    user.value = null;
  }

  function expire() {
    expired.value = true;
    clearSession("로그인이 만료됐어요. 다시 로그인해 주세요.");
  }

  // Refresh 토큰은 한 번 사용하면 폐기되므로 동시에 발생한 401은 한 번만 갱신한다.
  function renew() {
    if (!refreshing) {
      const current = generation;
      refreshing = accountApi
        .post("/accounts/token/refresh/", { refresh })
        .then(({ data }) => {
          if (current === generation) saveTokens(data);
          return data;
        })
        .catch((error) => {
          if (
            current === generation &&
            [400, 401, 403].includes(error.response?.status)
          )
            expire();
          throw error;
        })
        .finally(() => {
          if (current === generation) refreshing = null;
        });
    }
    return refreshing;
  }

  api.interceptors.request.use((config) => {
    config.session = generation;
    if (access) config.headers.Authorization = `Bearer ${access}`;
    return config;
  });

  api.interceptors.response.use(undefined, async (error) => {
    const { config, response } = error;
    if (response?.status !== 401 || !refresh || config.session !== generation)
      throw error;
    if (config.retried) {
      expire();
      throw error;
    }
    if (config.headers.Authorization === `Bearer ${access}`) await renew();
    if (config.session !== generation) throw error;
    config.retried = true;
    return api.request(config);
  });

  async function restore() {
    if (user.value || !refresh) return;
    if (!restoring) {
      const current = generation;
      restoring = (async () => {
        if (!access) await renew();
        if (current !== generation) return;
        const { data } = await api.get("/accounts/me/");
        if (current === generation) {
          user.value = data;
          notice.value = "";
        }
      })()
        .catch(() => {
          if (current === generation)
            notice.value =
              "로그인 상태를 확인하지 못했어요. 다시 시도해 주세요.";
        })
        .finally(() => {
          if (current === generation) restoring = null;
        });
    }
    await restoring;
  }

  async function authenticate(kind, fields) {
    const current = generation;
    const { data } = await accountApi.post(`/accounts/${kind}/`, fields);
    if (current !== generation) return;
    generation++;
    refreshing = null;
    restoring = null;
    saveTokens(data);
    expired.value = false;
    user.value = data.user;
    notice.value = "";
  }

  async function revoke(tokens) {
    await logoutApi.post(
      "/accounts/logout/",
      { refresh: tokens.refresh },
      {
        headers: { Authorization: "Bearer " + tokens.access },
      },
    );
  }

  async function logout() {
    // await 전에 현재 세션을 단절한다. 이전 갱신 응답은 폐기에만 사용한다.
    const previous = { access, refresh };
    const pending = refreshing;
    expired.value = false;
    clearSession("");
    const signedOut = generation;
    if (!previous.refresh) return;
    try {
      const tokens = pending ? await pending : previous;
      try {
        await revoke(tokens);
      } catch (error) {
        if (pending || error.response?.status !== 401) throw error;
        // 만료된 액세스 토큰이면 폐기할 세션만 한 번 회전한다.
        const { data } = await logoutApi.post("/accounts/token/refresh/", {
          refresh: tokens.refresh,
        });
        await revoke(data);
      }
    } catch {
      if (generation === signedOut)
        notice.value =
          "이 탭에서 로그아웃했어요. 서버의 세션 종료는 확인하지 못했어요.";
    }
  }

  return { user, notice, expired, authenticate, restore, logout };
});
