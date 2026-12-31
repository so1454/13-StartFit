import { test, expect } from "@playwright/test";

test("추가 소개는 실제 UI와 데이터 활용 범위, 기존 목적지를 안내한다", async ({
  page,
}) => {
  const apiRequests = [],
    errors = [];
  page.on("request", (request) => {
    if (request.url().includes("/api/v1/")) apiRequests.push(request.url());
  });
  page.on("pageerror", (error) => errors.push(error.message));
  await page.goto("/");
  await expect(page.locator(".landing-feature")).toHaveCount(4);
  const ordered = await page
    .locator(
      ".landing-journey, .outcome-section, .community-introduction, .landing-final-cta, .landing-links",
    )
    .evaluateAll((elements) => elements.map((el) => el.id || "links"));
  expect(ordered).toEqual([
    "startfit-journey",
    "report-preview",
    "analysis-sources",
    "startfit-community",
    "idea-improvement",
    "startfit-final-cta",
    "links",
  ]);
  for (const id of [
    "report-preview",
    "analysis-sources",
    "startfit-community",
    "idea-improvement",
  ]) {
    await page.locator("#" + id).scrollIntoViewIfNeeded();
    await expect(page.locator("#" + id)).toHaveClass(/is-revealed/);
  }
  await expect(
    page.locator("#report-preview figcaption, .mock-disclaimer"),
  ).toHaveCount(0);
  await expect(page.locator("#report-preview")).not.toContainText(
    /예시|목업|가상의/,
  );
  await expect(page.locator(".report-sheet")).toHaveCount(3);
  await expect(page.locator(".source-flow-row")).toHaveCount(6);
  await expect(
    page.locator(".source-flow-row").filter({ hasText: "OpenDART" }),
  ).toContainText("저장된 공시 근거가 있는 경우");
  await expect(page.locator(".version-score-change")).toHaveAccessibleName(
    "첫 평가 68점에서 다음 평가 84점으로 변화",
  );
  await expect(page.locator(".version-ui-captures img")).toHaveCount(2);
  await expect(
    page.locator(".version-snapshot, .version-metric-row"),
  ).toHaveCount(0);
  await expect(
    page.getByRole("link", { name: "내 보고서 확인하기" }),
  ).toHaveAttribute("href", "/ideas");
  await expect(
    page.getByRole("link", { name: "내 아이디어 이어보기" }),
  ).toHaveAttribute("href", "/ideas");
  expect(apiRequests).toEqual([]);
  expect(errors).toEqual([]);
});

for (const width of [320, 390, 768, 1024, 1440]) {
  test(`추가 섹션이 ${width}px에서 잘림 없이 나타난다`, async ({ page }) => {
    await page.setViewportSize({ width, height: 844 });
    await page.goto("/");
    for (const id of [
      "report-preview",
      "analysis-sources",
      "startfit-community",
      "idea-improvement",
    ]) {
      const section = page.locator("#" + id);
      await section.scrollIntoViewIfNeeded();
      await expect(section).toHaveClass(/is-revealed/);
      await expect(section.locator(".reveal-content")).toHaveCSS(
        "opacity",
        "1",
      );
      const overflow = await section
        .locator(
          ".outcome-container, .community-surface, .community-topic, .report-showcase, .report-contents, .source-flow-row, .version-ui-captures, .outcome-link",
        )
        .evaluateAll((elements) =>
          elements
            .filter((el) => {
              const rect = el.getBoundingClientRect();
              return (
                el.scrollWidth > el.clientWidth + 1 ||
                rect.left < -1 ||
                rect.right > innerWidth + 1
              );
            })
            .map((el) => el.className),
        );
      expect(overflow).toEqual([]);
    }
    expect(
      await page.evaluate(
        () => document.documentElement.scrollWidth <= innerWidth,
      ),
    ).toBe(true);
  });
}

test("모션 감소에서도 추가 소개와 실제 UI를 읽을 수 있다", async ({ page }) => {
  await page.emulateMedia({ reducedMotion: "reduce" });
  await page.goto("/");
  for (const id of [
    "report-preview",
    "analysis-sources",
    "startfit-community",
    "idea-improvement",
  ]) {
    const content = page.locator("#" + id + " .reveal-content");
    await content.scrollIntoViewIfNeeded();
    await expect(content).toHaveCSS("opacity", "1");
    await expect(content).toHaveCSS("transform", "none");
  }
  await expect(page.locator(".version-ui-captures img")).toHaveCount(2);
});

test("보고서 세 장이 펼쳐지고 목차 설명과 실제 UI를 제공한다", async ({
  page,
}) => {
  await page.goto("/");
  await page.locator("#report-preview").scrollIntoViewIfNeeded();
  const images = page.locator(".report-sheet img");
  await expect(images).toHaveCount(3);
  expect(
    await images.evaluateAll((els) => els.map((el) => el.getAttribute("src"))),
  ).toEqual([
    "/landing/ui/market.png",
    "/landing/ui/summary.png",
    "/landing/reports/page-4.png",
  ]);
  for (const image of await images.all())
    await expect
      .poll(() => image.evaluate((el) => el.complete && el.naturalWidth > 0))
      .toBe(true);
  const summary = page.locator(".sheet-1 img");
  const completeSummary = await summary.evaluate((el) => {
    const image = el.getBoundingClientRect();
    const sheet = el.closest(".report-sheet").getBoundingClientRect();
    return (
      image.left >= sheet.left &&
      image.right <= sheet.right &&
      image.top >= sheet.top &&
      image.bottom <= sheet.bottom &&
      Math.abs(
        image.width / image.height - el.naturalWidth / el.naturalHeight,
      ) < 0.01
    );
  });
  expect(completeSummary).toBe(true);
  await expect(page.locator(".report-contents li")).toHaveCount(6);
  await expect(page.locator(".report-contents")).toContainText("추천 지원사업");
  await expect(
    page.locator("#report-preview [role=tab], .report-page-navigation"),
  ).toHaveCount(0);
});

test("데이터 출처 로고를 로컬에서 표시하고 커뮤니티의 기존 진입 경로를 유지한다", async ({
  page,
}) => {
  await page.goto("/");
  await page.locator("#analysis-sources").scrollIntoViewIfNeeded();
  const logos = page.locator(".source-logo img");
  await expect(logos).toHaveCount(6);
  for (const logo of await logos.all()) {
    await expect(logo).toHaveAttribute("src", /^\/landing\/logos\//);
    await expect
      .poll(() => logo.evaluate((el) => el.complete && el.naturalWidth > 0))
      .toBe(true);
  }
  await page.locator("#startfit-community").scrollIntoViewIfNeeded();
  await expect(page.locator(".community-topic")).toHaveCount(4);
  await expect(page.locator("#community-introduction-title")).toContainText(
    "함께 만들어가는 창업의 시작.",
  );
  const link = page.getByRole("link", { name: "커뮤니티 둘러보기" });
  await expect(link).toHaveAttribute("href", "/community");
  await link.click();
  await expect(page).toHaveURL(/\/login\?redirect=(%2F|\/)community/);
});

test("마지막 CTA가 아이디어 입력으로 연결되고 모바일에서도 잘리지 않는다", async ({
  page,
}) => {
  await page.goto("/");
  const section = page.locator("#startfit-final-cta");
  await section.scrollIntoViewIfNeeded();
  const start = section.getByRole("link", {
    name: "내 아이디어 검증 시작하기",
  });
  await expect(start).toHaveAttribute("href", "/ideas/new");
  await expect(section.locator(".final-cta-art img")).toHaveCount(2);
  await page.setViewportSize({ width: 320, height: 844 });
  await start.scrollIntoViewIfNeeded();
  const box = await start.boundingBox();
  expect(box.x).toBeGreaterThanOrEqual(0);
  expect(box.x + box.width).toBeLessThanOrEqual(320);
  await start.click();
  await expect(page).toHaveURL(/\/login\?redirect=(%2F|\/)ideas(%2F|\/)new/);
});
