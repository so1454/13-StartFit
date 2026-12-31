import { test, expect } from "@playwright/test";

test.beforeEach(async ({ page }) => {
  await page.addInitScript(() =>
    sessionStorage.setItem("startfit.refresh", "token"),
  );
  for (const [path, json] of Object.entries({
    "analysis-jobs/": [],
    "accounts/token/refresh/": { access: "a", refresh: "token" },
    "accounts/me/": {
      id: 12,
      nickname: "창업자",
      username: "tester",
      interest_fields: [],
    },
    "ideas/": [],
  }))
    await page.route("**/api/v1/" + path, (r) => r.fulfill({ json }));
});

test("모바일 내 활동에서 오류 재시도 및 공유 글만 페이지 이동", async ({
  page,
}) => {
  await page.setViewportSize({ width: 360, height: 780 });
  let attempts = 0;
  await page.route("**/api/v1/community/posts/?*", async (route) => {
    const params = new URL(route.request().url()).searchParams;
    expect(params.get("mine")).toBe("true");
    if (!attempts++)
      return route.fulfill({ status: 503, json: { detail: "일시 오류" } });
    const shared = params.get("shared") === "true";
    const id = Number(params.get("page"));
    return route.fulfill({
      json: {
        next: shared && id === 1 ? "next" : null,
        results: [
          {
            id,
            title: shared ? "공유 글 " + id : "작성 글 " + id,
            public_summary: "가".repeat(150),
            comment_count: 1,
          },
        ],
      },
    });
  });
  await page.goto("/mypage");
  const panel = page.getByRole("region", { name: "내 활동" });
  const click = (name) =>
    panel.getByRole("button", { name, exact: true }).click();
  await expect(panel).toContainText("아직 등록한 아이디어가 없어요.");
  await click("공유한 요약");
  await expect(panel.getByRole("alert")).toContainText("일시 오류");
  await click("다시 시도");
  await expect(panel).toContainText("공유 글 1");
  await click("다음");
  await expect(panel.getByRole("link")).toHaveAttribute("href", "/community/2");
  await expect(panel.getByRole("button", { name: "다음" })).toBeDisabled();
  expect(
    await page.evaluate(
      () => document.documentElement.scrollWidth <= innerWidth,
    ),
  ).toBe(true);
  await click("작성한 글");
  await expect(panel).toContainText("작성 글 1");
  await expect(panel).not.toContainText("가".repeat(10));
});

test("아이디어 상세 연결과 미완료 분석의 버전별 복귀", async ({ page }) => {
  await page.route("**/api/v1/ideas/", (r) =>
    r.fulfill({ json: [{ id: 4, title: "예약 관리", latest_version_no: 3 }] }),
  );
  await page.route("**/api/v1/ideas/4/reports/", (r) =>
    r.fulfill({
      json: [{ report_id: 9, status: "TRACK_A_COMPLETED", version_no: 2 }],
    }),
  );
  await page.goto("/mypage");
  const panel = page.getByRole("region", { name: "내 활동" });
  await expect(panel.getByRole("link", { name: /예약 관리/ })).toHaveAttribute(
    "href",
    "/ideas/4",
  );
  await panel.getByRole("button", { name: /평가 보고서 이력/ }).click();
  await expect(panel.getByRole("link", { name: /상태 확인/ })).toHaveAttribute(
    "href",
    "/ideas/4?version=2",
  );
});
