import { test, expect } from "@playwright/test";
const send = async (page, label, text) => {
  const box = page.getByRole("textbox", { name: label, exact: true });
  await box.fill(text);
  await box.press("Enter");
};
async function customerHelp(page) {
  await page.goto("/ideas/new?preview=1");
  await send(page, "평가할 아이디어", "테스트하기 귀찮은 개발자를 위한 시스템");
  await expect(
    page.getByRole("textbox", { name: "아이디어 이름", exact: true }),
  ).toBeVisible();
  await send(page, "아이디어 이름", "테스트 도우미");
  await send(page, "목표 고객", "모르겠어요");
}
test("노란 토스트는 3.5초 후 사라지고 반복 안내도 타이머가 갱신된다", async ({
  page,
}) => {
  await page.clock.install();
  await customerHelp(page);
  await send(page, "목표 고객", "애매한 답변");
  const toast = page.getByTestId("chat-toast");
  await expect(toast).toBeVisible();
  await expect(toast).toHaveCSS("border-top-color", "rgb(230, 185, 73)");
  await expect(toast).toHaveCSS("position", "fixed");
  await page.clock.runFor(2500);
  await expect(toast).toBeVisible();
  await page
    .getByRole("textbox", { name: "목표 고객", exact: true })
    .press("Enter");
  await page.clock.runFor(1500);
  await expect(toast).toBeVisible();
  await page.clock.runFor(2300);
  await expect(toast).toHaveCount(0);
  await expect(page.locator(".input-notice,.form-error")).toHaveCount(0);
});
for (const answer of ["있음", "ㅇㅇ"]) {
  test("미리보기 짧은 긍정 답변: " + answer, async ({ page }) => {
    await customerHelp(page);
    await send(page, "목표 고객", answer);
    await expect(page.locator(".latest")).toContainText("어떤 일을 하거나");
    await expect(page.locator(".latest")).not.toContainText("연락처");
    await expect(page.getByTestId("chat-toast")).toHaveCount(0);
    await expect(page.locator(".reply").last()).toContainText(answer);
  });
}
test("모바일 토스트를 닫거나 화면을 떠나면 남지 않는다", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await customerHelp(page);
  await send(page, "목표 고객", "애매한 답변");
  await expect(page.getByTestId("chat-toast")).toBeVisible();
  expect(
    await page.evaluate(
      () => document.documentElement.scrollWidth <= innerWidth,
    ),
  ).toBeTruthy();
  await expect(page.getByTestId("chat-toast")).toHaveCSS("opacity", "1");
  const toastBox = await page.getByTestId("chat-toast").boundingBox();
  const composerBox = await page.locator(".idea-composer").boundingBox();
  expect(toastBox.y + toastBox.height).toBeLessThanOrEqual(composerBox.y);
  await page.screenshot({ path: "test-results/chat-toast-mobile.png" });
  await page.getByRole("button", { name: "안내 닫기" }).click();
  await expect(page.getByTestId("chat-toast")).toHaveCount(0);
  await page
    .getByRole("textbox", { name: "목표 고객", exact: true })
    .press("Enter");
  await expect(page.getByTestId("chat-toast")).toBeVisible();
  await page.getByRole("link", { name: "StartFit 홈" }).click();
  await expect(page.getByTestId("chat-toast")).toHaveCount(0);
});
