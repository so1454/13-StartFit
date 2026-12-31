import { after, before, test } from "node:test";
import assert from "node:assert/strict";
import { createPinia } from "pinia";
import { createServer } from "vite";

let server, api, accountApi, logoutApi, auth;
const unauthorized = (config) =>
  Promise.reject({ config, response: { status: 401 } });

before(async () => {
  server = await createServer({
    server: { middlewareMode: true, hmr: false },
    appType: "custom",
  });
  ({ api, accountApi, logoutApi } =
    await server.ssrLoadModule("/src/api/client.js"));
  const { useAuthStore } = await server.ssrLoadModule("/src/stores/auth.js");
  auth = useAuthStore(createPinia());
});

after(async () => server?.close());

async function login(onRefresh) {
  accountApi.defaults.adapter = async (config) => {
    if (config.url === "/accounts/login/") {
      return {
        data: { user: { username: "tester" }, access: "old", refresh: "r1" },
      };
    }
    assert.equal(config.url, "/accounts/token/refresh/");
    assert.equal(JSON.parse(config.data).refresh, "r1");
    onRefresh();
    return { data: { access: "rotated", refresh: "r2" } };
  };
  await auth.authenticate("login", {});
}

test("동시 401은 한 번 갱신하고 회전된 토큰으로 로그아웃한다", async () => {
  let rotations = 0;
  let logoutBody;
  await login(() => rotations++);
  api.defaults.adapter = logoutApi.defaults.adapter = async (config) => {
    if (config.headers.Authorization === "Bearer old")
      return unauthorized(config);
    assert.equal(config.headers.Authorization, "Bearer rotated");
    if (config.url === "/accounts/logout/")
      logoutBody = JSON.parse(config.data);
    return { data: {} };
  };
  await Promise.all([
    api.get("/ideas/"),
    api.get("/community/posts/"),
    api.get("/accounts/me/"),
  ]);
  assert.equal(rotations, 1);
  await auth.logout();
  assert.deepEqual(logoutBody, { refresh: "r2" });
  assert.equal(auth.user, null);
});

test("새 액세스 토큰도 거절되면 반복 요청 없이 로그인 상태를 종료한다", async () => {
  let rotations = 0;
  await login(() => rotations++);
  api.defaults.adapter = unauthorized;
  await assert.rejects(api.get("/ideas/"));
  assert.equal(rotations, 1);
  assert.equal(auth.user, null);
  assert.equal(auth.expired, true);
});

test("잘못된 로그인 정보로 받은 401은 갱신 요청을 보내지 않는다", async () => {
  const calls = [];
  accountApi.defaults.adapter = (config) => {
    calls.push(config.url);
    return unauthorized(config);
  };
  await assert.rejects(auth.authenticate("login", {}));
  assert.deepEqual(calls, ["/accounts/login/"]);
  assert.equal(auth.user, null);
});

test("서버 응답 전 탭 저장소 삭제와 늦은 실패 후 새 로그인 보존", async (t) => {
  const storage = new Map();
  Object.defineProperty(globalThis, "sessionStorage", {
    configurable: true,
    value: {
      setItem: (k, v) => storage.set(k, v),
      removeItem: (k) => storage.delete(k),
    },
  });
  t.after(() => {
    delete globalThis.sessionStorage;
  });
  await login();
  assert.equal(storage.get("startfit.refresh"), "r1");
  let fail;
  const request = new Promise((_, reject) => {
    fail = reject;
  });
  logoutApi.defaults.adapter = () => request;
  const closing = auth.logout();
  assert.equal(auth.user, null);
  assert.equal(storage.has("startfit.refresh"), false);
  await auth.restore();
  assert.equal(auth.user, null);
  await login();
  fail(new Error("offline"));
  await closing;
  assert.equal(auth.user.username, "tester");
  assert.equal(auth.notice, "");
  assert.equal(storage.get("startfit.refresh"), "r1");
});

test("로그아웃 중 만료 응답은 메모리에 복원하지 않고 한 번만 회전해 폐기한다", async () => {
  await login();
  const calls = [];
  logoutApi.defaults.adapter = async (config) => {
    calls.push([
      config.url,
      config.headers.Authorization,
      JSON.parse(config.data).refresh,
    ]);
    if (calls.length === 1) return unauthorized(config);
    return { data: { access: "a2", refresh: "r2" } };
  };
  await auth.logout();
  assert.deepEqual(calls, [
    ["/accounts/logout/", "Bearer old", "r1"],
    ["/accounts/token/refresh/", undefined, "r1"],
    ["/accounts/logout/", "Bearer a2", "r2"],
  ]);
  assert.equal(auth.user, null);
  assert.equal(auth.notice, "");
});

test("이미 진행 중인 갱신 결과는 폐기에만 사용한다", async () => {
  await login();
  let resolve, started;
  const waiting = new Promise((done) => {
    started = done;
  });
  accountApi.defaults.adapter = () =>
    new Promise((done) => {
      resolve = done;
      started();
    });
  api.defaults.adapter = unauthorized;
  const protectedCall = assert.rejects(api.get("/ideas/"));
  await waiting;
  let revoked;
  logoutApi.defaults.adapter = async (c) => {
    revoked = [c.headers.Authorization, JSON.parse(c.data).refresh];
    return { data: {} };
  };
  const closing = auth.logout();
  assert.equal(auth.user, null);
  resolve({ data: { access: "new", refresh: "newrefresh" } });
  await Promise.all([protectedCall, closing]);
  assert.deepEqual(revoked, ["Bearer new", "newrefresh"]);
  await auth.restore();
  assert.equal(auth.user, null);
});

test("폐기 요청 실패 시에도 로컬 로그아웃과 안내를 유지한다", async () => {
  await login();
  logoutApi.defaults.adapter = async () => {
    throw new Error("offline");
  };
  await auth.logout();
  assert.equal(auth.user, null);
  assert.match(auth.notice, /서버의 세션 종료/);
});
