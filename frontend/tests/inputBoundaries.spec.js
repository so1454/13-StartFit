import { test, expect } from "@playwright/test";
const click = (page, name) =>
  page.getByRole("button", { name, exact: true }).click();
async function send(page, name, value) {
  const response = ["예상 비용", "가용 예산"].includes(name)
    ? Promise.resolve()
    : page.waitForResponse("**/ideas/interview-turn/");
  await page.getByRole("textbox", { name, exact: true }).fill(value);
  await page.getByRole("textbox", { name, exact: true }).press("Enter");
  await response;
  await expect(
    page.locator(".idea-composer textarea, .amount-entry input"),
  ).toBeEnabled();
}
async function setup(page, respond) {
  let saved,
    revision = 0;
  const turns = [];
  await page.addInitScript(() =>
    sessionStorage.setItem("startfit.refresh", "mock-refresh"),
  );
  await page.route("**/api/v1/**", async (route) => {
    const path = new URL(route.request().url()).pathname,
      method = route.request().method();
    if (path.includes("/accounts/token/refresh/"))
      return route.fulfill({ json: { access: "a", refresh: "mock-refresh" } });
    if (path.includes("/accounts/me/"))
      return route.fulfill({
        json: { username: "tester", nickname: "테스터" },
      });
    if (path.includes("/draft-questions/"))
      return route.fulfill({
        json: { questions: {}, inputs: {}, summary: "" },
      });
    if (path.includes("/interview-turn/")) {
      const body = route.request().postDataJSON();
      turns.push(body);
      const result = respond?.(body, turns) || {
        intent: "ANSWER",
        reply: "",
        candidate: {
          value: body.utterance,
          quote: body.utterance,
          confirmation: false,
        },
      };
      if (result.unavailable)
        return route.fulfill({
          status: 503,
          json: { error: { code: "INTERVIEW_UNAVAILABLE" } },
        });
      return route.fulfill({ json: result });
    }
    if (path.includes("/ideas/drafts/")) {
      if (method === "GET")
        return route.fulfill({
          json: path.endsWith("/drafts/")
            ? {
                results: saved ? [saved] : [],
                count: saved ? 1 : 0,
                next: null,
              }
            : saved,
        });
      saved = {
        ...saved,
        ...route.request().postDataJSON(),
        revision: ++revision,
        updated_at: new Date().toISOString(),
      };
      return route.fulfill({
        status: method === "POST" ? 201 : 200,
        json: saved,
      });
    }
    return route.fulfill({ json: [] });
  });
  await page.emulateMedia({ reducedMotion: "reduce" });
  await page.goto("/ideas/new");
  return {
    get saved() {
      return saved;
    },
    turns,
  };
}
async function beforeCustomer(page) {
  await send(page, "평가할 아이디어", "카페 마감 상품을 예약하는 서비스");
  await send(page, "아이디어 이름", "마감 도우미");
}
async function basic(page) {
  await beforeCustomer(page);
  await send(page, "목표 고객", "카페 근처 주민");
  await send(page, "해결하려는 문제", "마감 시간의 남는 빵을 버려요");
  await send(page, "핵심 기능·기술", "할인 예약");
  await skip(page);
}
async function skip(page) {
  await click(page, "건너뛰기");
  await click(page, "미정으로 남기고 넘어갈게요");
}
async function budget(page, purpose = "서버 임대") {
  await basic(page);
  await click(page, "아이디어 단계");
  await click(page, "나중에 답할게요");
  await click(page, "미정으로 남기고 넘어갈게요");
  await click(page, "지원이 필요해요");
  await skip(page);
  await skip(page);
  await send(page, "다음 준비 목표", "시제품 개발");
  await send(page, "예산 기간", "6개월");
  if (purpose !== null) await send(page, "비용 용도", purpose);
}

const presenceReply = {
  intent: "ANSWER",
  reply: "그 사람의 상황이나 특징을 알려주실 수 있나요?",
  candidate: {
    value: "있음",
    quote: "있음",
    confirmation: false,
    answer_status: "ANSWERED",
  },
};
const userVoiceReply = {
  intent: "QUESTION",
  reply: "나중에 답할게요.",
  candidate: null,
};
const missingCostReply = {
  intent: "UNCERTAIN",
  reply: "현재 지원 필요 여부는 확인할 수 없겠네요.",
  candidate: null,
};
test("A02 zero-width-only text is not an idea", async ({ page }) => {
  const state = await setup(page);
  const box = page.getByLabel("평가할 아이디어", { exact: true });
  await box.fill("\u200b\u200c\u200d");
  await box.press("Enter");
  await expect(page.getByLabel("아이디어 이름", { exact: true })).toHaveCount(
    0,
  );
  expect(state.turns).toHaveLength(0);
});

test("C01 actual AI presence answer does not become a customer group", async ({
  page,
}) => {
  const state = await setup(page, (body) =>
    body.field === "target_customer"
      ? body.utterance === "있음"
        ? presenceReply
        : {
            intent: "QUESTION",
            reply: "이 서비스를 이용하고 싶어 했던 주변 사람이 있나요?",
            candidate: null,
          }
      : null,
  );
  await beforeCustomer(page);
  await send(page, "목표 고객", "모르겠어요");
  await send(page, "목표 고객", "있음");
  await expect(page.getByLabel("목표 고객", { exact: true })).toBeVisible();
  expect(state.saved?.inputs?.target_customer).not.toBe("있음");
});

test("H05 actual AI cost-not-estimated choice advances without repeating", async ({
  page,
}) => {
  await setup(page, (body) =>
    body.field === "funding_answer" ? missingCostReply : null,
  );
  await basic(page);
  await click(page, "아이디어 단계");
  await click(page, "아직 없어요");
  await click(page, "아직 필요한 비용을 계산해보지 않았어요");
  await expect(
    page.getByRole("group", { name: "고객 반응 확인" }),
  ).toBeVisible();
});

test("K04 accumulated long conversation stays within API size budget", async ({
  page,
}, testInfo) => {
  const sizes = [];
  let oversized = false;
  const state = await setup(page, (body) =>
    body.field === "problem_statement"
      ? {
          intent: "CLARIFY",
          reply: "어떤 상황에서 불편했는지 조금만 더 알려주세요.",
          candidate: null,
        }
      : null,
  );
  await page.route("**/ideas/interview-turn/", async (route) => {
    const body = route.request().postDataJSON();
    const size =
      body.utterance.length +
      Object.values(body.context || {}).reduce((a, b) => a + b.length, 0) +
      body.messages.reduce((a, b) => a + b.content.length, 0);
    sizes.push(size);
    if (size > 80000) {
      oversized = true;
      return route.fulfill({
        status: 400,
        json: { error: { message: "대화 맥락이나 항목을 확인해주세요." } },
      });
    }
    return route.fallback();
  });
  await send(
    page,
    "평가할 아이디어",
    "문의 분류 앱입니다. ".repeat(800).slice(0, 9000),
  );
  await send(page, "아이디어 이름", "대화 길이 검사");
  await send(page, "목표 고객", "쇼핑몰 판매자");
  const raw = "답변하는 시간이 오래 걸립니다. ".repeat(500).slice(0, 9000);
  for (let i = 0; i < 12 && !oversized; i++)
    await send(page, "해결하려는 문제", raw);
  await testInfo.attach("request-sizes", {
    body: JSON.stringify(sizes),
    contentType: "application/json",
  });
  await expect(
    page.getByLabel("해결하려는 문제", { exact: true }),
  ).toBeVisible();
  if (oversized)
    await expect(
      page.getByLabel("해결하려는 문제", { exact: true }),
    ).toHaveValue(raw.trim());
  expect(Math.max(...sizes)).toBeLessThanOrEqual(80000);
  expect(
    state.saved.conversation.messages.reduce((n, m) => n + m.content.length, 0),
  ).toBeGreaterThan(80000);
  expect(JSON.stringify(state.saved.conversation.messages)).not.toContain(
    "[이전 대화 일부 생략]",
  );
});

test("C05 required customer uncertainty produces an assistant question", async ({
  page,
}) => {
  await setup(page, (body) =>
    body.field === "target_customer" ? userVoiceReply : null,
  );
  await beforeCustomer(page);
  await send(page, "목표 고객", "그런 주변 사람도 생각 안 나요");
  await expect(page.getByLabel("목표 고객", { exact: true })).toBeVisible();
  await expect(page.locator(".latest .assistant-message")).not.toHaveText(
    "나중에 답할게요.",
  );
});

test("C06 required name deferral explains how to proceed", async ({ page }) => {
  await setup(page, (body) => (body.field === "title" ? userVoiceReply : null));
  await send(page, "평가할 아이디어", "판매자 문의 분류 앱");
  await send(page, "아이디어 이름", "이건 그냥 넘어갈게요");
  await expect(page.getByLabel("아이디어 이름", { exact: true })).toBeVisible();
  await expect(page.locator(".latest .assistant-message")).not.toHaveText(
    "나중에 답할게요.",
  );
});

for (const raw of ["1e6원", "1/2만원"])
  test(`G01 ambiguous amount ${raw} is not proposed as a wrong total`, async ({
    page,
  }) => {
    await setup(page);
    await budget(page);
    const box = page.getByLabel("예상 비용", { exact: true });
    await box.fill(raw);
    await box.press("Enter");
    await expect(
      page.getByRole("button", { name: "이 금액으로 정리할게요", exact: true }),
    ).toHaveCount(0);
  });

test("긴 붙여넣기는 기존 내용을 유지하고 허용 길이를 안내한다", async ({
  page,
}) => {
  await page.setViewportSize({ width: 375, height: 812 });
  const state = await setup(page);
  const box = page.getByLabel("평가할 아이디어", { exact: true });
  await box.fill("기존 아이디어");
  await expect(page.locator(".input-count")).toBeVisible();
  const blocked = await box.evaluate((element) => {
    const clipboard = new DataTransfer();
    clipboard.setData("text/plain", "새로운 설명 ".repeat(20000));
    const event = new ClipboardEvent("paste", {
      clipboardData: clipboard,
      bubbles: true,
      cancelable: true,
    });
    element.dispatchEvent(event);
    return event.defaultPrevented;
  });
  expect(blocked).toBe(true);
  await expect(box).toHaveValue("기존 아이디어");
  await expect(page.getByTestId("chat-toast")).toContainText("10,000자");
  expect(state.turns).toHaveLength(0);
});

test("긴 첫 설명이 짧게 정리돼도 원문 속 고객 정보를 재사용한다", async ({
  page,
}) => {
  const state = await setup(page, (body) =>
    body.field === "solution_summary"
      ? {
          intent: "ANSWER",
          reply: "",
          candidate: {
            value: "문의 분류 앱",
            quote: "문의 분류 앱",
            confirmation: false,
          },
        }
      : null,
  );
  const source =
    "문의 분류 앱입니다. 주요 이용자는 혼자 쇼핑몰을 운영하는 판매자예요.";
  let extractedSource;
  await page.route("**/ideas/draft-questions/", (route) => {
    extractedSource = route.request().postDataJSON().solution_summary;
    return route.fulfill({
      json: {
        inputs: { target_customer: "혼자 쇼핑몰을 운영하는 판매자" },
        questions: {},
        examples: {},
        summary: "",
      },
    });
  });
  await send(page, "평가할 아이디어", source);
  await expect
    .poll(() => state.saved?.inputs?.target_customer)
    .toBe("혼자 쇼핑몰을 운영하는 판매자");
  expect(extractedSource).toBe(source);
  await send(page, "아이디어 이름", "문의 도우미");
  await expect(
    page.getByLabel("해결하려는 문제", { exact: true }),
  ).toBeVisible();
});
