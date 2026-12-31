import { test, expect } from "@playwright/test";

const firm = {
  company_id: 7,
  name: "분석 당시 기업",
  rank_order: 1,
  similarity_score: 0.8234,
  operating_status: "CLOSED",
  source_ref: "company:7",
  recommendation_reason: "목표 고객 일치",
  fact_summary_json: {
    one_liner: "상담 서비스",
    homepage_url: "javascript:alert(1)",
    signals: [
      {
        title: "서비스 종료 공지",
        summary: "이전 사업 종료",
        source_ref: "signal:3",
        signal_type: "NAVER_NEWS",
      },
    ],
  },
  comparison_json: {
    commonalities: ["소상공인"],
    differences: ["챗봇 지원"],
    differentiation_factors: ["응답 속도"],
  },
  hypothesis_json: {
    reference_strategy: "무료 체험 검토",
    validation_hypotheses: ["가입 전환 실험"],
  },
  discontinuation_reason: {
    status: "documented",
    summary: "공식 공지에 따른 사업 재편",
    source_refs: ["signal:3"],
  },
  score_breakdown: { embedding: null, tfidf: 0 },
};
const source = {
  source_name: "공식 발표",
  source_url: "https://example.org/notice",
  collected_at: "2026-12-10T04:00:00Z",
};
function snapshot(
  rows = [
    {
      company_id: 9,
      name: "자료 부족 기업",
      rank_order: 2,
      operating_status: "INACTIVE",
      similarity_score: 0.35,
    },
    firm,
  ],
  state = "ok",
) {
  return {
    id: 2,
    idea_id: 3,
    version_no: 4,
    idea_title: "내 프로젝트",
    status: "COMPLETED",
    track_b_status: "COMPLETED",
    similar_companies: [{ ...firm, name: "변경된 이름" }],
    track_a_handoff: {
      processing_status: { company_search: state },
      similar_companies: rows,
      sources: { "signal:3": source },
    },
  };
}
const base = "/reports/2/companies";
test.beforeEach(async ({ page }) => {
  await page.addInitScript(() =>
    sessionStorage.setItem("startfit.refresh", "token"),
  );
  for (const [path, json] of Object.entries({
    "analysis-jobs/": [],
    "accounts/token/refresh/": { access: "a", refresh: "token" },
    "accounts/me/": { id: 12, nickname: "창업자" },
    "reports/2/": snapshot(),
  })) {
    await page.route("**/api/v1/" + path, (r) => r.fulfill({ json }));
  }
});
test("분석 당시 순위·근거와 현재 기업 정보를 구분하고 과거 버전을 유지한다", async ({
  page,
}) => {
  await page.route("**/datasets/startups/7/", (r) =>
    r.fulfill({
      json: {
        company_name: "현재 기업",
        operating_status: "ACTIVE",
        homepage_url: "https://example.org/home",
      },
    }),
  );
  const errors = [];
  page.on("pageerror", (e) => errors.push(e.message));
  await page.goto(base);
  await expect(page.locator("article h2").first()).toContainText(
    "분석 당시 기업",
  );
  await expect(page.getByText("유사도 82.3%")).toBeVisible();
  await expect(page.getByText("챗봇 지원")).toBeVisible();
  await page
    .getByRole("link", { name: "분석 당시 기업 기업 상세 보기" })
    .click();
  await expect(page.locator("h1")).toHaveText("분석 당시 기업");
  await expect(page.getByText(/현재 기업 · 운영 중/)).toBeVisible();
  await expect(page.getByText("공식 공지에 따른 사업 재편")).toBeVisible();
  await expect(
    page.locator('a[href="https://example.org/notice"]').first(),
  ).toBeVisible();
  await expect(page.getByText("가입 전환 실험")).toBeVisible();
  await expect(page.locator('a[href^="javascript:"]')).toHaveCount(0);
  await expect(
    page.getByRole("link", { name: "아이디어 개선하기" }),
  ).toHaveAttribute("href", "/ideas/3?version=4");
  await page.getByText("유사도 산출 근거").click();
  await expect(page.getByText("0%", { exact: true })).toBeVisible();
  await page.getByRole("link", { name: /유사 기업 목록/ }).click();
  await expect(page).toHaveURL(base);
  await expect(
    page.getByRole("heading", { name: "유사 기업", exact: true }),
  ).toBeVisible();
  expect(errors).toEqual([]);
});
test("원문이 없는 중단 사유는 미확인으로 두고 공개 API 실패 시 비교 내용을 유지한다", async ({
  page,
}) => {
  const row = snapshot();
  row.track_a_handoff.sources = {};
  await page.route("**/reports/2/", (r) => r.fulfill({ json: row }));
  let fail = true;
  await page.route("**/datasets/startups/7/", (r) => {
    const unavailable = fail;
    fail = false;
    return r.fulfill({
      status: unavailable ? 503 : 200,
      json: unavailable ? {} : { company_name: "복구 기업" },
    });
  });
  await page.goto(base + "/7");
  await expect(page.getByText("사업 중단 사유 미확인")).toBeVisible();
  await expect(page.getByText("공식 공지에 따른 사업 재편")).toHaveCount(0);
  await expect(page.getByText("소상공인")).toBeVisible();
  await page.getByRole("button", { name: "다시 시도" }).click();
  await expect(page.getByText(/복구 기업/)).toBeVisible();
});
test("소유권 오류·없는 기업·미완료 보고서에서는 기업 공개 API를 요청하지 않는다", async ({
  page,
}) => {
  const requests = [];
  await page.route("**/datasets/startups/**", (r) => {
    requests.push(r.request().url());
    return r.abort();
  });
  await page.goto(base + "/500");
  await expect(page.getByRole("alert")).toContainText("포함되지 않은 기업");
  await page.route("**/reports/2/", (r) =>
    r.fulfill({
      json: {
        ...snapshot(),
        status: "TRACK_A_COMPLETED",
        track_b_status: "NOT_STARTED",
      },
    }),
  );
  await page.goto(base + "/7");
  await expect(page.getByText(/최종 보고서가 준비되면/)).toBeVisible();
  await page.route("**/reports/2/", (r) =>
    r.fulfill({ status: 403, json: { error: { message: "권한 없음" } } }),
  );
  await page.reload();
  await expect(page.getByRole("alert")).toContainText("권한 없음");
  expect(requests).toEqual([]);
});
test("검색 미실행과 정상 조회 0건을 구별한다", async ({ page }) => {
  let state = "not_requested";
  await page.route("**/reports/2/", (r) =>
    r.fulfill({ json: snapshot([], state) }),
  );
  await page.goto(base);
  await expect(page.getByText("기업 비교를 실행하지 않았어요.")).toBeVisible();
  state = "ok";
  await page.reload();
  await expect(
    page.getByText("선정 기준을 충족한 기업이 없어요."),
  ).toBeVisible();
  await expect(page.locator("article")).toHaveCount(0);
});
test("모바일에서 근거 없는 기업은 자료 부족으로 표시한다", async ({ page }) => {
  await page.setViewportSize({ width: 375, height: 812 });
  await page.route("**/datasets/startups/9/", (r) =>
    r.fulfill({
      json: { company_name: "자료 부족 기업", description: "A".repeat(240) },
    }),
  );
  await page.goto(base + "/9");
  await expect(
    page.getByText(/자료 부족 기업 · 운영 상태 미확인/),
  ).toBeVisible();
  await expect(
    page.getByText("공개 자료 확인 불가", { exact: true }),
  ).toBeVisible();
  await expect(page.getByText("사업 중단 사유 미확인")).toBeVisible();
  expect(
    await page.evaluate(
      () => document.documentElement.scrollWidth <= innerWidth,
    ),
  ).toBe(true);
});
