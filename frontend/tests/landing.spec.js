import { test, expect } from "@playwright/test";

test("공개 랜딩은 분석 요청 없이 네 기능과 기존 목적지를 안내한다", async ({
  page,
}) => {
  const requests = [],
    errors = [];
  page.on("request", (request) => {
    if (request.url().includes("/api/v1/")) requests.push(request.url());
  });
  page.on("pageerror", (error) => errors.push(error.message));
  await page.goto("/");
  await expect(page.locator(".landing-hero h1")).toHaveText(
    "내 아이디어,사업이 될 수 있을까?",
  );
  await expect(page.locator(".landing-feature")).toHaveCount(4);
  await expect(
    page.locator(".landing-page textarea, .landing-page input"),
  ).toHaveCount(0);
  await expect(page.locator(".journey-guide")).toHaveCount(0);
  await expect(
    page.getByRole("link", { name: "내 아이디어 분석하기", exact: true }),
  ).toHaveAttribute("href", "/ideas/new");
  await expect(
    page.getByRole("link", { name: "유사 기업 비교 확인하기" }),
  ).toHaveAttribute("href", "/ideas");
  await expect(
    page.getByRole("link", { name: "맞춤 추천 확인하기" }),
  ).toHaveAttribute("href", "/ideas");
  await expect(page.locator(".example-badge")).toHaveCount(0);
  await expect(page.locator(".service-preview .ui-screenshot img")).toHaveCount(
    5,
  );
  expect(requests).toEqual([]);
  expect(errors).toEqual([]);
});

test("소개 첫 등장과 이동 후 정지는 차렷 자세로 유지된다", async ({ page }) => {
  await page.goto("/");
  await page.locator(".landing-intro").scrollIntoViewIfNeeded();
  const guide = page.locator(".journey-guide");
  const canvas = page.locator(".sprout-mascot canvas");
  await expect(canvas).toHaveAttribute("data-stance", "attention", {
    timeout: 15000,
  });
  await expect(guide).toHaveAttribute("data-phase", "0.00");
  const initialPosition = await guide.evaluate(
    (el) => new DOMMatrix(getComputedStyle(el).transform).m42,
  );
  await page.waitForTimeout(350);
  expect(
    await guide.evaluate(
      (el) => new DOMMatrix(getComputedStyle(el).transform).m42,
    ),
  ).toBe(initialPosition);
  await page.locator("#feature-comparison").scrollIntoViewIfNeeded();
  await expect(canvas).toHaveAttribute("data-stance", "attention");
  await expect(guide).toHaveAttribute("data-phase", "0.00");
  await expect(canvas).toHaveAttribute("data-eye-contact", "camera");
});

test("보고서 바로가기는 로그인과 가입 후 원래 아이디어 목록으로 연결한다", async ({
  page,
}) => {
  await page.goto("/");
  await page
    .getByRole("link", { name: "내 평가 보고서 보기", exact: true })
    .click();
  await expect(page).toHaveURL(/\/login\?redirect=(%2F|\/)ideas/);
  await page
    .getByRole("link", { name: "회원가입", exact: true })
    .last()
    .click();
  await expect(page).toHaveURL(/\/signup\?redirect=(%2F|\/)ideas/);
});

test("첫 화면은 헤더를 제외한 높이를 채우고 소개 콘텐츠는 여백을 유지한다", async ({
  page,
}) => {
  await page.setViewportSize({ width: 1440, height: 1000 });
  await page.goto("/");
  await expect(page.locator(".landing-hero")).toBeVisible();
  const boxes = await page.evaluate(() => ({
    hero: document
      .querySelector(".landing-hero")
      .getBoundingClientRect()
      .toJSON(),
    header: document
      .querySelector(".site-header")
      .getBoundingClientRect()
      .toJSON(),
    content: document
      .querySelector(".landing-container")
      .getBoundingClientRect()
      .toJSON(),
    width: innerWidth,
    height: innerHeight,
  }));
  expect(boxes.hero.width).toBe(boxes.width);
  expect(
    Math.abs(boxes.hero.height + boxes.header.height - boxes.height),
  ).toBeLessThan(3);
  expect(boxes.content.width).toBeLessThanOrEqual(1120);
  expect(boxes.content.x).toBeGreaterThanOrEqual(56);
});

test("하나의 캐릭터가 직선 경로를 왕복하고 콘텐츠 앞에서 멈춘다", async ({
  page,
}) => {
  await page.goto("/");
  await page.locator("#feature-conversation").scrollIntoViewIfNeeded();
  const guide = page.locator(".journey-guide");
  await expect(guide).toHaveCount(1);
  await expect
    .poll(
      async () =>
        await guide.evaluate(
          (el) => new DOMMatrix(getComputedStyle(el).transform).m42,
        ),
    )
    .toBeGreaterThan(30);
  await expect(guide).toHaveAttribute("data-pose", "looking");
  const before = await guide.boundingBox();
  const first = await guide.evaluate(
    (el) => new DOMMatrix(getComputedStyle(el).transform).m42,
  );
  await page.locator("#feature-next-step").scrollIntoViewIfNeeded();
  await expect
    .poll(
      async () =>
        await guide.evaluate(
          (el) => new DOMMatrix(getComputedStyle(el).transform).m42,
        ),
    )
    .toBeGreaterThan(first + 700);
  await expect(guide).toHaveAttribute("data-pose", "looking");
  const after = await guide.boundingBox();
  expect(Math.abs(after.x - before.x)).toBeLessThan(1);
  const limit = await page.locator(".landing-journey").boundingBox();
  expect(after.y + after.height).toBeLessThanOrEqual(
    limit.y + limit.height + 1,
  );
  await page.locator("#feature-conversation").scrollIntoViewIfNeeded();
  await expect
    .poll(
      async () =>
        await guide.evaluate(
          (el) => new DOMMatrix(getComputedStyle(el).transform).m42,
        ),
    )
    .toBeLessThan(first + 2);
  await expect(guide).toHaveAttribute("data-pose", "looking");
  await expect(guide).toHaveCount(1);
});

for (const width of [320, 390, 768, 1024, 1440])
  test(`${width}px에서 본문·버튼·예시가 가로로 넘치지 않는다`, async ({
    page,
  }) => {
    await page.setViewportSize({ width, height: 844 });
    await page.goto("/");
    for (const id of ["conversation", "comparison", "readiness", "next-step"]) {
      await page.locator("#feature-" + id).scrollIntoViewIfNeeded();
      const result = await page.evaluate(() => ({
        overflow: document.documentElement.scrollWidth > innerWidth,
        tooWide: [
          ...document.querySelectorAll(".feature-link,.service-preview"),
        ].some((el) => el.getBoundingClientRect().right > innerWidth + 1),
      }));
      expect(result).toEqual({ overflow: false, tooWide: false });
      const images = page.locator("#feature-" + id + " .service-preview img");
      for (const image of await images.all()) {
        await image.evaluate((el) => el.decode());
        const fullImage = await image.evaluate((el) => ({
          left: el.offsetLeft,
          top: el.offsetTop,
          width: el.clientWidth,
          frameWidth: el.parentElement.clientWidth,
          height: el.clientHeight,
          naturalHeight: (el.clientWidth * el.naturalHeight) / el.naturalWidth,
        }));
        expect(fullImage.left).toBe(0);
        expect(fullImage.top).toBe(0);
        expect(fullImage.width).toBe(fullImage.frameWidth);
        expect(
          Math.abs(fullImage.height - fullImage.naturalHeight),
        ).toBeLessThan(1);
      }
    }
  });

test("모션 감소 설정에서는 캐릭터가 고정되고 모든 설명을 읽을 수 있다", async ({
  page,
}) => {
  await page.emulateMedia({ reducedMotion: "reduce" });
  await page.goto("/");
  await page.locator("#feature-conversation").scrollIntoViewIfNeeded();
  const guide = page.locator(".journey-guide");
  await expect(guide).toHaveAttribute("data-pose", "looking");
  await expect
    .poll(
      async () =>
        await guide.evaluate(
          (el) => new DOMMatrix(getComputedStyle(el).transform).m42,
        ),
    )
    .toBe(30);
  await page.locator("#feature-next-step").scrollIntoViewIfNeeded();
  await expect
    .poll(
      async () =>
        await guide.evaluate(
          (el) => new DOMMatrix(getComputedStyle(el).transform).m42,
        ),
    )
    .toBe(30);
  await expect(page.locator(".feature-copy")).toHaveCount(4);
  for (const copy of await page.locator(".feature-copy").all())
    await expect(copy).toHaveCSS("opacity", "1");
});

test("WebGL을 사용할 수 없어도 정적 캐릭터와 CTA를 제공한다", async ({
  page,
}) => {
  await page.addInitScript(() => {
    const original = HTMLCanvasElement.prototype.getContext;
    HTMLCanvasElement.prototype.getContext = function (type, ...args) {
      return type.startsWith("webgl")
        ? null
        : original.call(this, type, ...args);
    };
  });
  await page.goto("/");
  await page.locator("#feature-conversation").scrollIntoViewIfNeeded();
  await expect(page.locator(".mascot-fallback")).toBeVisible();
  await expect(
    page.getByRole("link", { name: "아이디어 평가 시작하기" }),
  ).toBeVisible();
  await expect(page.locator(".feature-copy")).toHaveCount(4);
});

test("캐릭터 도착 전에 소개가 나타나고 정지 시 카메라와 눈을 맞춘다", async ({
  page,
}) => {
  await page.goto("/");
  const feature = page.locator("#feature-comparison");
  await expect(feature.locator(".feature-scene")).toHaveCSS("opacity", "0");
  await page.evaluate(() => {
    window.arrivalDistances = [];
    const journey = document.querySelector(".landing-journey");
    const observer = new MutationObserver((records) => {
      for (const { target } of records) {
        if (!target.classList.contains("is-revealed")) continue;
        const guide = document.querySelector(".journey-guide");
        if (!guide) continue;
        const anchor =
          target.getBoundingClientRect().top -
          journey.getBoundingClientRect().top +
          target.offsetHeight * 0.46 -
          guide.offsetHeight * 0.5;
        const position = new DOMMatrix(getComputedStyle(guide).transform).m42;
        window.arrivalDistances.push(position - anchor);
      }
    });
    document
      .querySelectorAll(".landing-feature")
      .forEach((el) =>
        observer.observe(el, { attributes: true, attributeFilter: ["class"] }),
      );
  });
  await feature.scrollIntoViewIfNeeded();
  await expect(feature).toHaveClass(/is-revealed/);
  await expect(feature.locator(".feature-scene")).toHaveCSS("opacity", "1");
  await expect(page.locator(".sprout-mascot")).toHaveAttribute(
    "data-renderer",
    "webgl",
    { timeout: 15000 },
  );
  await expect(page.locator(".sprout-mascot canvas")).toHaveAttribute(
    "data-eye-contact",
    "camera",
  );
  await expect(page.locator(".sprout-mascot canvas")).toHaveAttribute(
    "data-arm-pose",
    "lowered",
  );
  const arrivals = await page.evaluate(() => window.arrivalDistances);
  expect(arrivals.length).toBeGreaterThan(0);
  expect(arrivals.some((distance) => distance < -150)).toBe(true);
  expect(arrivals.every((distance) => distance >= -481)).toBe(true);
  await expect(page.locator("#feature-next-step .feature-scene")).toHaveCSS(
    "opacity",
    "0",
  );
  await page.locator("#feature-next-step .feature-link").focus();
  await expect(page.locator("#feature-next-step")).toHaveClass(/is-revealed/);
});
