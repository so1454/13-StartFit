import { createRouter, createWebHistory } from "vue-router";
import { watch } from "vue";
import { useAuthStore } from "../stores/auth";

// 시작하기와 일반 인증은 P05로, 보호 화면에서 넘어온 경우만 원래 위치로 복귀한다.
export function authDestination(router, redirect) {
  if (typeof redirect === "string" && /^\/(?![\/\\])/.test(redirect)) {
    const target = router.resolve(redirect);
    if (target.matched.length && !target.meta.public && target.query.preview !== "1")
      return target.fullPath;
  }
  return { name: "idea-new" };
}

export const routes = [
  {
    path: "/",
    name: "home",
    component: () => import("../views/HomeView.vue"),
    meta: { title: "아이디어 평가", public: true },
  },
  {
    path: "/signup",
    name: "signup",
    component: () => import("../views/SignupView.vue"),
    meta: { title: "회원가입", public: true },
  },
  {
    path: "/login",
    name: "login",
    component: () => import("../views/LoginView.vue"),
    meta: { title: "로그인", public: true },
  },
  {
    path: "/ideas",
    name: "ideas",
    component: () => import("../views/IdeaListView.vue"),
    meta: { title: "내 아이디어" },
  },
  {
    path: "/ideas/new",
    name: "idea-new",
    component: () => import("../views/IdeaFormView.vue"),
    meta: { title: "평가할 아이디어" },
  },
  {
    path: "/ideas/:id/edit",
    name: "idea-edit",
    component: () => import("../views/IdeaFormView.vue"),
    meta: { title: "아이디어 수정" },
  },
  {
    path: "/ideas/:id",
    name: "idea-detail",
    component: () => import("../views/IdeaDetailView.vue"),
    meta: { title: "아이디어 상세" },
  },
  {
    path: "/reports/:id",
    name: "report",
    component: () => import("../views/ReportView.vue"),
    meta: { title: "평가 보고서" },
  },
  {
    path: "/reports/:id/companies",
    name: "companies",
    component: () => import("../views/CompanyListView.vue"),
    meta: { title: "유사 기업" },
  },
  {
    path: "/reports/:id/companies/:companyId",
    name: "company-detail",
    component: () => import("../views/CompanyDetailView.vue"),
    meta: { title: "기업 상세" },
  },
  {
    path: "/reports/:id/actions",
    name: "actions",
    component: () => import("../views/ActionListView.vue"),
    meta: { title: "맞춤 추천" },
  },
  {
    path: "/ideas/:id/compare",
    name: "idea-compare",
    component: () => import("../views/IdeaCompareView.vue"),
    meta: { title: "버전 비교" },
  },
  {
    path: "/community",
    name: "community",
    component: () => import("../views/CommunityListView.vue"),
    meta: { title: "커뮤니티" },
  },
  {
    path: "/community/new",
    name: "post-new",
    component: () => import("../views/PostFormView.vue"),
    meta: { title: "글쓰기" },
  },
  {
    path: "/community/:id/edit",
    name: "post-edit",
    component: () => import("../views/PostFormView.vue"),
    meta: { title: "게시글 수정" },
  },
  {
    path: "/community/:id",
    name: "post-detail",
    component: () => import("../views/PostDetailView.vue"),
    meta: { title: "게시글" },
  },
  {
    path: "/mypage",
    name: "mypage",
    component: () => import("../views/MyPageView.vue"),
    meta: { title: "마이페이지" },
  },
];
export function createAppRouter(pinia) {
  const router = createRouter({
    history: createWebHistory(import.meta.env.BASE_URL),
    routes,
    scrollBehavior: () => ({ top: 0 }),
  });
  const auth = useAuthStore(pinia);
  watch(
    () => auth.user,
    (user, previous) => {
      if (!previous || user) return;
      const current = router.currentRoute.value;
      if (auth.expired && !current.meta.public)
        router.replace({
          name: "login",
          query: { redirect: current.fullPath },
        });
    },
  );
  router.beforeEach(async (to, from) => {
    if (!to.matched.length) return { name: "home", query: to.query };
    const requestedPreview =
      to.query.preview === "1" ||
      (to.query.preview === undefined && from.query.preview === "1");
    if (import.meta.env.DEV && requestedPreview && to.query.preview !== "1")
      return { ...to, query: { ...to.query, preview: "1" } };
    if (import.meta.env.DEV && requestedPreview) return;
    const hadSession = Boolean(auth.user);
    await auth.restore();
    // 복원 시 이미 /accounts/me/를 조회했으므로 이번 진입에서만 재사용한다.
    if (!hadSession && auth.user) to.meta.profileRestored = true;
    if (auth.user && ["signup", "login"].includes(to.name))
      return authDestination(router, to.query.redirect);
    if (!to.meta.public && !auth.user) {
      return { name: "login", query: { redirect: to.fullPath } };
    }
  });
  router.afterEach((to) => {
    document.title = `${to.meta.title || "아이디어 평가"} · StartFit`;
  });
  return router;
}
