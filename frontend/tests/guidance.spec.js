import { mockInterview } from "./interviewMock.js";
import { test, expect } from "@playwright/test";
test.beforeEach(async ({ page }) => mockInterview(page));
test.skip(process.env.TEST_PRODUCTION === "1", "개발 전용 미리보기");
async function send(page, label, value) {
  await page.getByRole("textbox", { name: label, exact: true }).fill(value);
  await page
    .getByRole("button", { name: /^답변 (보내기|저장)$/, exact: true })
    .click();
}
async function customer(page) {
  await page.goto("/ideas/new?preview=1");
  await page
    .getByLabel("평가할 아이디어")
    .fill("카페 마감 상품을 예약하는 서비스");
  await page.getByRole("button", { name: "아이디어 보내기" }).click();
  await send(page, "아이디어 이름", "마감 도우미");
}
test("필수 이용자 정보는 주변 사례로 돕고 확인 후에만 반영한다", async ({
  page,
}) => {
  await customer(page);
  await expect(page.locator(".latest .example")).toContainText(
    "카페 마감 상품",
  );
  await send(page, "목표 고객", "몰라요");
  await expect(page.locator(".latest")).toContainText("주변 사람이 있나요");
  await page.getByRole("button", { name: "있어요", exact: true }).click();
  await expect(page.locator(".latest")).toContainText("어떤 일을 하거나");
  await send(page, "목표 고객", "퇴근길에 저렴한 빵을 사고 싶은 직장인");
  await expect(page.locator(".latest")).toContainText(
    "첫 이용자로 이렇게 정리해볼까요",
  );
  await expect(page.getByLabel("해결하려는 문제", { exact: true })).toHaveCount(
    0,
  );
  await page.getByRole("button", { name: "직접 고칠게요" }).click();
  await send(page, "목표 고객", "카페 근처에 살며 저렴한 빵을 찾는 주민");
  await page.getByRole("button", { name: "이 내용으로 정리할게요" }).click();
  await expect(
    page.getByLabel("해결하려는 문제", { exact: true }),
  ).toBeVisible();
  await expect(page.locator(".reply").last()).toContainText(
    "카페 근처에 살며 저렴한 빵을 찾는 주민",
  );
});
test("모바일에서 넓은 답변을 구체화하고 줄바꿈·필수와 선택 구분을 유지한다", async ({
  page,
}) => {
  await page.emulateMedia({ reducedMotion: "reduce" });
  await page.setViewportSize({ width: 390, height: 844 });
  await customer(page);
  await send(page, "목표 고객", "누구나");
  await page.getByRole("button", { name: "떠오르는 사람이 없어요" }).click();
  await expect(page.locator(".latest .assistant-message")).toHaveCSS(
    "white-space",
    "pre-wrap",
  );
  await expect(page.locator(".latest")).toContainText("주변 사람이 없어도");
  await send(page, "목표 고객", "모르겠어요");
  await expect(page.locator(".latest")).toContainText("직업·역할이나");
  await page.screenshot({ path: "test-results/guidance-mobile.png" });
  await expect(
    page.getByRole("button", { name: "건너뛰기", exact: true }),
  ).toHaveCount(0);
  await send(page, "목표 고객", "혼자 카페를 운영하는 점주");
  await page.getByRole("button", { name: "이 내용으로 정리할게요" }).click();
  await send(page, "해결하려는 문제", "버려지는 빵이 많아요");
  await expect(
    page.getByRole("button", { name: "건너뛰기", exact: true }),
  ).toBeVisible();
  await page.getByRole("button", { name: "건너뛰기", exact: true }).click();
  await expect(page.getByLabel("수익모델", { exact: true })).toBeVisible();
  expect(
    await page.evaluate(
      () => document.documentElement.scrollWidth <= innerWidth,
    ),
  ).toBeTruthy();
});

test("도움 대화를 초안에 보존하고 재개해도 확인 전 이용자를 확정하지 않는다", async ({
  page,
}) => {
  let saved = null,
    revision = 0;
  await page.addInitScript(() =>
    sessionStorage.setItem("startfit.refresh", "mock-refresh"),
  );
  await page.route("**/api/v1/**", async (route) => {
    const url = new URL(route.request().url());
    const method = route.request().method();
    if (url.pathname.includes("/accounts/token/refresh/"))
      return route.fulfill({
        json: { access: "mock-access", refresh: "mock-refresh" },
      });
    if (url.pathname.includes("/accounts/me/"))
      return route.fulfill({
        json: { username: "tester", nickname: "테스터" },
      });
    if (url.pathname.includes("/ideas/draft-questions/"))
      return route.fulfill({
        json: { questions: {}, inputs: {}, summary: "" },
      });
    if (url.pathname.includes("/ideas/drafts/")) {
      if (method === "GET")
        return route.fulfill({
          json: url.pathname.endsWith("/drafts/")
            ? {
                results: saved ? [saved] : [],
                count: saved ? 1 : 0,
                next: null,
              }
            : saved,
        });
      const body = route.request().postDataJSON();
      saved = {
        ...saved,
        ...body,
        revision: ++revision,
        updated_at: new Date().toISOString(),
      };
      return route.fulfill({
        status: method === "POST" ? 201 : 200,
        json: saved,
      });
    }
    if (url.pathname.includes("/interview-turn/")) return route.fallback();
    return route.fulfill({ json: [] });
  });
  await page.goto("/ideas/new");
  await page.getByLabel("평가할 아이디어").fill("카페 마감 상품 예약");
  await page.getByRole("button", { name: "아이디어 보내기" }).click();
  await send(page, "아이디어 이름", "마감 도우미");
  await send(page, "목표 고객", "몰라요");
  await send(page, "목표 고객", "있어요");
  await send(page, "목표 고객", "카페 근처 주민");
  await expect(page.getByText("저장 완료", { exact: true })).toBeVisible();
  expect(saved.inputs.target_customer).toBeUndefined();
  expect(
    saved.conversation.messages.some(
      (m) => m.role === "user" && m.content === "몰라요",
    ),
  ).toBeTruthy();
  await page.reload();
  await page.getByRole("button", { name: /^마감 도우미 ·/ }).click();
  await expect(page.getByLabel("정리한 내용", { exact: true })).toHaveText(
    "카페 근처 주민",
  );
  await expect(
    page.getByRole("button", { name: "이 내용으로 정리할게요" }),
  ).toBeVisible();
  await page.getByRole("button", { name: "이 내용으로 정리할게요" }).click();
  await expect(page.getByText("저장 완료", { exact: true })).toBeVisible();
  expect(saved.inputs.target_customer).toBe("카페 근처 주민");
  await page.reload();
  await page.getByRole("button", { name: /^마감 도우미 ·/ }).click();
  await expect(
    page.getByLabel("해결하려는 문제", { exact: true }),
  ).toBeVisible();
  await expect(page.locator(".reply").last()).toContainText("카페 근처 주민");
});
