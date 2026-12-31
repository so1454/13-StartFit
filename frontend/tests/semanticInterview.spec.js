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

test("질문과 망설임은 저장하지 않고 맥락에 맞는 후속 대화 뒤에 답을 받는다", async ({
  page,
}) => {
  const state = await setup(page, (body) => {
    if (body.field !== "target_customer") return null;
    if (body.utterance === "이거 반드시 골라야 해요?")
      return {
        intent: "QUESTION",
        reply:
          "비슷한 기업을 비교할 대상을 알기 위해 필요해요.\n카페 마감 상품을 필요로 했던 주변 사람이 있나요?",
        candidate: null,
      };
    if (body.utterance === "그런데 아직 감이 잘 안 와요")
      return {
        intent: "UNCERTAIN",
        reply: "최근에 남은 빵을 아깝다고 이야기한 사람이 있었나요?",
        candidate: null,
      };
    if (body.utterance === "동네 지인들이 이야기했어요")
      return {
        intent: "CLARIFY",
        reply: "그 지인들은 어떤 상황에서 빵을 사고 싶어 했나요?",
        candidate: null,
      };
    return null;
  });
  await beforeCustomer(page);
  await send(page, "목표 고객", "이거 반드시 골라야 해요?");
  await expect(page.locator(".latest")).toContainText("비슷한 기업");
  expect(state.saved.inputs.target_customer).toBeUndefined();
  await send(page, "목표 고객", "그런데 아직 감이 잘 안 와요");
  expect(state.saved.inputs.target_customer).toBeUndefined();
  await send(page, "목표 고객", "동네 지인들이 이야기했어요");
  await send(page, "목표 고객", "퇴근길에 빵을 사고 싶은 근처 주민");
  await expect(
    page.getByRole("textbox", { name: "해결하려는 문제", exact: true }),
  ).toBeVisible();
  expect(state.saved.inputs.target_customer).toBe(
    "퇴근길에 빵을 사고 싶은 근처 주민",
  );
  expect(
    state.turns.at(-1).messages.some((m) => m.content.includes("동네 지인")),
  ).toBeTruthy();
});

test("선택형의 모름도 AI 대화로 이어지고 비정형 응답은 Enter로 해석된다", async ({
  page,
}) => {
  const state = await setup(page, (body) => {
    if (body.field === "mvp_answer" && body.utterance === "잘 모르겠어요")
      return {
        intent: "UNCERTAIN",
        reply: "핵심 기능 중 하나라도 직접 눌러 실행해볼 수 있나요?",
        candidate: null,
      };
    if (body.field === "mvp_answer")
      return {
        intent: "ANSWER",
        reply: "화면만 준비된 상태군요.",
        candidate: {
          value: "NONE",
          quote: body.utterance,
          confirmation: false,
        },
      };
    return null;
  });
  await basic(page);
  await click(page, "아이디어 단계");
  const response = page.waitForResponse("**/interview-turn/");
  await click(page, "잘 모르겠어요");
  await response;
  await expect(page.locator(".latest")).toContainText("눌러 실행");
  expect(
    state.saved.inputs.supplemental_inputs.responses.has_mvp,
  ).toBeUndefined();
  await send(
    page,
    "MVP 보유 여부",
    "아직 화면만 그렸고 실제로 돌아가는 건 없어요",
  );
  await expect(
    page.getByRole("textbox", { name: "자금 지원 필요 여부", exact: true }),
  ).toBeVisible();
  expect(state.saved.inputs.has_mvp).toBe(false);
  expect(state.saved.conversation.input_state.raw_answers.mvp_answer).toContain(
    "화면만",
  );
});

test("복합 발화의 맥락을 유지하고 미확정 비용 대화를 재개한다", async ({
  page,
}) => {
  const state = await setup(page, (body) => {
    if (
      body.field === "funding.expected_cost" &&
      body.utterance.includes("직접 개발")
    ) {
      expect(body.context["funding.period"]).toBe("6개월");
      return {
        intent: "UNCERTAIN",
        reply:
          "직접 개발하고 서버만 빌릴 계획이군요.\n서버를 빌리는 데 드는 금액을 알아본 적이 있나요?",
        candidate: null,
      };
    }
    return null;
  });
  await budget(page);
  await send(
    page,
    "예상 비용",
    "비용은 모르지만 직접 개발하고 서버만 빌릴 거예요",
  );
  expect(
    state.saved.inputs.supplemental_inputs.responses["funding.expected_cost"],
  ).toBeUndefined();
  await expect(
    page.getByRole("button", { name: "이 금액으로 정리할게요" }),
  ).toHaveCount(0);
  await page.reload();
  await page.getByRole("button", { name: /마감 도우미 ·/ }).click();
  await expect(page.locator(".latest")).toContainText("서버만 빌릴 계획");
  await send(page, "예상 비용", "서버 월 2만원씩 6개월");
  await expect(page.getByLabel("비용 계산 확인")).toContainText("120,000원");
  await click(page, "이 금액으로 정리할게요");
  await expect
    .poll(
      () =>
        state.saved.inputs.supplemental_inputs.responses[
          "funding.expected_cost"
        ]?.value,
    )
    .toBe(120000);
});

test("선택 항목의 필요성 질문은 건너뛰기가 아니며 명시적으로 확인해야 미정으로 남는다", async ({
  page,
}) => {
  const state = await setup(page, (body) => {
    if (body.field === "core_technology")
      return {
        intent: "QUESTION",
        reply:
          "유사 기술을 살펴보는 데 참고해요.\n기술 이름 대신 어떤 동작을 해주는지 적어볼까요?",
        candidate: null,
      };
    return null;
  });
  await beforeCustomer(page);
  await send(page, "목표 고객", "주민");
  await send(page, "해결하려는 문제", "빵이 남아요");
  await send(page, "핵심 기능·기술", "이건 적지 않아도 되지 않나요?");
  expect(state.saved.inputs.core_technology).toBeUndefined();
  await expect(
    page.getByRole("textbox", { name: "핵심 기능·기술", exact: true }),
  ).toBeVisible();
  await click(page, "건너뛰기");
  await expect(
    page.getByRole("textbox", { name: "핵심 기능·기술", exact: true }),
  ).toBeVisible();
  await click(page, "미정으로 남기고 넘어갈게요");
  await expect(
    page.getByRole("textbox", { name: "수익모델", exact: true }),
  ).toBeVisible();
});

test("AI 실패 시 원문을 유지하고 답변을 완료하지 않으며 재전송할 수 있다", async ({
  page,
}) => {
  let failed = true;
  const state = await setup(page, (body) =>
    body.field === "target_customer" && failed ? { unavailable: true } : null,
  );
  await beforeCustomer(page);
  await send(page, "목표 고객", "이용자는 혼자 사는 주민이에요");
  await expect(page.getByTestId("chat-toast")).toContainText(
    "입력은 남겨두었으니",
  );
  await expect(page.locator(".latest")).not.toContainText("해석하기 어려워요");
  await expect(
    page.getByRole("textbox", { name: "목표 고객", exact: true }),
  ).toHaveValue("이용자는 혼자 사는 주민이에요");
  expect(state.saved.inputs.target_customer).toBeUndefined();
  failed = false;
  await send(page, "목표 고객", "이용자는 혼자 사는 주민이에요");
  await expect(
    page.getByRole("textbox", { name: "해결하려는 문제", exact: true }),
  ).toBeVisible();
});

test("AI 후보가 준비 단계와 충돌하면 원문을 복원하고 다시 확인한다", async ({
  page,
}) => {
  const state = await setup(page, (body) =>
    body.field === "mvp_answer"
      ? {
          intent: "ANSWER",
          reply: "",
          candidate: {
            value: "ANSWERED",
            quote: body.utterance,
            confirmation: false,
          },
        }
      : null,
  );
  await basic(page);
  await click(page, "아이디어 단계");
  await send(page, "MVP 보유 여부", "실제로 실행되는 기능이 있어요");
  await expect(page.getByTestId("chat-toast")).toContainText(
    "준비 단계와 시제품",
  );
  await expect(page.locator(".latest")).not.toContainText("준비 단계와 시제품");
  await expect(
    page.getByRole("textbox", { name: "MVP 보유 여부", exact: true }),
  ).toHaveValue("실제로 실행되는 기능이 있어요");
  expect(state.saved.inputs.has_mvp).toBeUndefined();
});

test("일반 입력에서도 한 문장 아이디어와 있음·ㅇㅇ를 그대로 받는다", async ({
  page,
}) => {
  const state = await setup(page);
  await send(page, "평가할 아이디어", "테스트하기 귀찮은 개발자를 위한 시스템");
  await expect(
    page.getByRole("textbox", { name: "아이디어 이름", exact: true }),
  ).toBeVisible();
  expect(state.saved.inputs.solution_summary).toBe(
    "테스트하기 귀찮은 개발자를 위한 시스템",
  );
  await send(page, "아이디어 이름", "테스트 도우미");
  await send(page, "목표 고객", "개발자");
  await send(page, "해결하려는 문제", "테스트 작성이 번거로워요");
  await send(page, "핵심 기능·기술", "테스트 작성 자동화");
  await skip(page);
  await click(page, "MVP 단계");
  const before = state.turns.length;
  const mvp = page.getByRole("textbox", { name: "MVP 보유 여부", exact: true });
  await mvp.fill("있음");
  await mvp.press("Enter");
  await expect(
    page.getByRole("textbox", { name: "자금 지원 필요 여부", exact: true }),
  ).toBeVisible();
  await expect.poll(() => state.saved.inputs.has_mvp).toBe(true);
  expect(state.turns.length).toBe(before);
  expect(state.saved.conversation.input_state.raw_answers.mvp_answer).toBe(
    "있음",
  );
  await click(page, "지원이 필요해요");
  const customer = page.getByRole("textbox", {
    name: "고객 반응 확인",
    exact: true,
  });
  await customer.fill("ㅇㅇ");
  await customer.press("Enter");
  await expect(
    page.getByRole("group", { name: "남은 고객 검증" }),
  ).toBeVisible();
  await expect
    .poll(
      () =>
        state.saved.inputs.supplemental_inputs.responses[
          "market_validation.validated"
        ]?.value,
    )
    .toBe(true);
  expect(
    state.saved.conversation.input_state.raw_answers[
      "market_validation.validated"
    ],
  ).toBe("ㅇㅇ");
  await expect(page.getByTestId("chat-toast")).toHaveCount(0);
});

test("정리 후보는 보통 굵기의 박스에 표시하고 재개한다", async ({ page }) => {
  const candidate = "테스트 작성보다 개발에 집중하고 싶은 개발자";
  const state = await setup(page, (body) =>
    body.field === "target_customer"
      ? {
          intent: "ANSWER",
          reply: candidate + " 다음으로 어떤 기능을 제공할까요?",
          candidate: {
            value: candidate,
            quote: body.utterance,
            confirmation: true,
          },
        }
      : null,
  );
  await beforeCustomer(page);
  await send(
    page,
    "목표 고객",
    "테스트 작성이 귀찮고 개발에 집중하고 싶은 개발자",
  );
  const box = page.getByLabel("정리한 내용", { exact: true });
  await expect(box).toHaveText(candidate);
  await expect(box).toHaveCSS("font-weight", "400");
  await expect(box).toHaveCSS("border-top-style", "solid");
  await expect(page.locator(".latest h2")).toHaveText(
    "이 내용으로 정리해볼까요?",
  );
  await expect(page.locator(".latest")).not.toContainText("어떤 기능");
  expect(state.saved.inputs.target_customer).toBeUndefined();
  await page.screenshot({ path: "test-results/proposal-box-desktop.png" });
  await page.reload();
  await page.getByRole("button", { name: /^마감 도우미 ·/ }).click();
  await expect(box).toHaveText(candidate);
  await click(page, "이 내용으로 정리할게요");
  await expect(
    page.getByLabel("해결하려는 문제", { exact: true }),
  ).toBeVisible();
});

test("Enter 직후 생성 중 표시와 최신 응답으로 이동한다", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 700 });
  let release;
  const gate = new Promise((resolve) => {
    release = resolve;
  });
  await setup(page);
  await beforeCustomer(page);
  await page.route("**/ideas/interview-turn/", async (route) => {
    await gate;
    await route.fulfill({
      json: {
        intent: "CLARIFY",
        reply: "그 개발자가 테스트할 때 가장 번거로운 작업은 무엇인가요?",
        candidate: null,
      },
    });
  });
  await page.locator(".thread").evaluate((el) => {
    el.scrollTop = 0;
  });
  const input = page.getByLabel("목표 고객", { exact: true });
  await input.fill("개발에 집중하고 싶어 하는 개발자");
  await input.press("Enter");
  const loading = page.getByRole("progressbar", { name: "대화 답변 생성 중" });
  await expect(loading).toBeVisible();
  await expect(input).toBeDisabled();
  await expect
    .poll(() =>
      page
        .locator(".thread")
        .evaluate((el) => el.scrollHeight - el.clientHeight - el.scrollTop),
    )
    .toBeLessThan(3);
  await expect(page.locator(".generation-status")).toBeFocused();
  await page.screenshot({ path: "test-results/generation-mobile.png" });
  release();
  await expect(loading).toHaveCount(0);
  await expect(page.locator(".latest")).toContainText("가장 번거로운 작업");
  await expect
    .poll(() =>
      page
        .locator(".thread")
        .evaluate((el) => el.scrollHeight - el.clientHeight - el.scrollTop),
    )
    .toBeLessThan(3);
});

test("선택 단계는 회색 입력창을 쓰고 자유 후속 질문에는 선택지를 남기지 않는다", async ({
  page,
}) => {
  await setup(page, (body) =>
    body.field === "mvp_answer"
      ? {
          intent: "UNCERTAIN",
          reply: "준비한 화면에서 어떤 동작을 직접 실행할 수 있나요?",
          candidate: null,
        }
      : null,
  );
  await basic(page);
  await click(page, "아이디어 단계");
  await expect(page.locator(".idea-composer")).toHaveClass(/choice-mode/);
  await expect(page.locator(".idea-composer")).toHaveCSS(
    "background-color",
    "rgb(244, 247, 252)",
  );
  await click(page, "잘 모르겠어요");
  await expect(page.locator(".latest")).toContainText("어떤 동작");
  await expect(page.locator(".choices")).toHaveCount(0);
  await expect(page.locator(".idea-composer")).not.toHaveClass(/choice-mode/);
  await expect(page.getByLabel("MVP 보유 여부", { exact: true })).toBeEnabled();
});

test("사용자가 제시한 금액은 AI 장애 중에도 계산·확인·저장한다", async ({
  page,
}) => {
  const state = await setup(page);
  await budget(page);
  const before = state.turns.length;
  await page.route("**/ideas/interview-turn/", (route) =>
    route.fulfill({ status: 503, json: {} }),
  );
  const amount = page.getByLabel("예상 비용", { exact: true });
  for (const raw of ["50만원", "인건비 50만원", "인건비 월 50만원"]) {
    await amount.fill(raw);
    await amount.press("Enter");
    await expect(page.getByLabel("비용 계산 확인")).toContainText(
      raw.includes("월") ? "3,000,000원" : "500,000원",
    );
    await expect(page.getByTestId("chat-toast")).toHaveCount(0);
    await click(page, "비용을 다시 적을게요");
  }
  await amount.fill("500000");
  await amount.press("Enter");
  await expect(page.getByLabel("가용 예산", { exact: true })).toBeVisible();
  await expect
    .poll(
      () =>
        state.saved.inputs.supplemental_inputs.responses[
          "funding.expected_cost"
        ]?.value,
    )
    .toBe(500000);
  expect(state.turns.length).toBe(before);
  expect(
    state.saved.conversation.input_state.raw_answers["funding.expected_cost"],
  ).toBe("500000");
});

test("가용 예산은 채팅 안의 숫자 입력칸과 원 표시로 입력하고 0원도 저장한다", async ({
  page,
}) => {
  await page.setViewportSize({ width: 390, height: 844 });
  const state = await setup(page);
  await budget(page);
  const expected = page.getByLabel("예상 비용", { exact: true });
  await expected.fill("500000");
  await expected.press("Enter");
  const amount = page.getByLabel("가용 예산", { exact: true });
  await expect(page.locator(".amount-entry")).toBeVisible();
  await expect(amount).toHaveAttribute("inputmode", "numeric");
  await expect(page.locator(".won-input")).toContainText("원");
  await expect(page.locator(".idea-composer")).toHaveCount(0);
  await amount.fill("50만원");
  await amount.press("Enter");
  await expect(page.getByTestId("chat-toast")).toContainText("원 단위 숫자");
  await expect(amount).toHaveValue("50만원");
  // Measure the final position after the toast's slide-in transition.
  await expect(page.getByTestId("chat-toast")).toHaveCSS("transform", "none");
  const toastBounds = await page.getByTestId("chat-toast").boundingBox();
  const formBounds = await page.locator(".amount-entry").boundingBox();
  expect(toastBounds.y + toastBounds.height).toBeLessThanOrEqual(formBounds.y);
  expect(
    state.saved.inputs.supplemental_inputs.responses[
      "funding.available_budget"
    ],
  ).toBeUndefined();
  await amount.fill("0");
  await page.screenshot({ path: "test-results/budget-entry-mobile.png" });
  await amount.press("Enter");
  await expect(
    page.getByRole("group", { name: "자금 부족 영향" }),
  ).toBeVisible();
  await expect
    .poll(
      () =>
        state.saved.inputs.supplemental_inputs.responses[
          "funding.available_budget"
        ]?.value,
    )
    .toBe(0);
  expect(
    await page.evaluate(
      () => document.documentElement.scrollWidth <= innerWidth,
    ),
  ).toBeTruthy();
});

test("정상 HTTP라도 잘못된 응답이면 원문을 유지하고 연결 문제로 오인하지 않는다", async ({
  page,
}) => {
  const state = await setup(page, () => ({
    intent: "ANSWER",
    reply: "",
    candidate: { value: null },
  }));
  await send(page, "평가할 아이디어", "화장품에 대한 유해약품을 알려주는 앱");
  await expect(page.getByTestId("chat-toast")).toContainText("답변 형식");
  await expect(page.getByTestId("chat-toast")).not.toContainText("연결 문제");
  await expect(page.getByLabel("평가할 아이디어", { exact: true })).toHaveCount(
    0,
  );
  await expect(page.getByLabel("아이디어 설명", { exact: true })).toHaveValue(
    "화장품에 대한 유해약품을 알려주는 앱",
  );
  expect(state.saved.inputs.solution_summary).toBeUndefined();
});

async function localSend(page, name, value) {
  const box = page.getByRole("textbox", { name, exact: true });
  await box.fill(value);
  await box.press("Enter");
}
test("없어 그런거는 바로 없음으로 저장하고 없는 계획의 후속 질문을 재개 후에도 묻지 않는다", async ({
  page,
}) => {
  const state = await setup(page, (body) =>
    body.field === "funding.step"
      ? {
          intent: "ANSWER",
          reply: "",
          candidate: {
            value: body.utterance,
            quote: body.utterance,
            confirmation: true,
            answer_status: "NONE",
          },
        }
      : null,
  );
  await beforeCustomer(page);
  await send(page, "목표 고객", "카페 근처 주민");
  await send(page, "해결하려는 문제", "남는 빵이 버려져요");
  await localSend(page, "핵심 기능·기술", "없어 그런거");
  await expect(page.getByLabel("수익모델", { exact: true })).toBeVisible();
  await localSend(page, "수익모델", "없음");
  await expect(page.getByLabel("정리한 내용", { exact: true })).toHaveCount(0);
  await click(page, "아이디어 단계");
  await localSend(page, "MVP 보유 여부", "없어 그런거");
  await click(page, "현재 예산으로 진행할 수 있어요");
  await skip(page);
  await expect(page.locator(".latest .question-hint")).toContainText(
    "시제품은 아직 없다고",
  );
  await skip(page);
  await expect(page.locator(".latest .question-hint")).toContainText(
    "자금 지원은 필요 없다는",
  );
  await localSend(
    page,
    "다음 준비 목표",
    "지금 별도로 진행할 준비 계획은 전혀 세우지 않았어요.",
  );
  await expect(
    page.getByRole("group", { name: "지원사업 추천" }),
  ).toBeVisible();
  expect(state.saved.inputs.core_technology).toBeNull();
  expect(state.saved.inputs.revenue_model).toBeNull();
  await expect
    .poll(
      () => state.saved.inputs.supplemental_inputs.responses["funding.step"],
    )
    .toEqual({ answer_status: "NONE", value: null });
  expect(state.saved.conversation.input_state.absent_fields).toContain(
    "revenue_model",
  );
  await page.reload();
  await page.getByRole("button", { name: /^마감 도우미 ·/ }).click();
  await expect(
    page.getByRole("group", { name: "지원사업 추천" }),
  ).toBeVisible();
  await expect(page.getByLabel("예산 기간", { exact: true })).toHaveCount(0);
  await expect(page.getByLabel("비용 용도", { exact: true })).toHaveCount(0);
  await expect(page.locator(".choices")).not.toContainText("가격");
});

test("비용 용도에 적은 금액은 기억하고 용도만 확인한 뒤 계산에 재사용한다", async ({
  page,
}) => {
  const state = await setup(page);
  await budget(page, null);
  await localSend(page, "비용 용도", "10만원");
  await expect(page.locator(".latest")).toContainText(
    "100,000원은 금액으로 기억",
  );
  await expect(page.locator(".latest .assistant-message p")).toHaveCount(2);
  await expect(page.getByLabel("정리한 내용", { exact: true })).toHaveCount(0);
  await send(page, "비용 용도", "서버 임대");
  await expect(page.getByLabel("비용 계산 확인")).toContainText("100,000원");
  await click(page, "이 금액으로 정리할게요");
  await expect(page.getByLabel("가용 예산", { exact: true })).toBeVisible();
  await expect
    .poll(
      () =>
        state.saved.inputs.supplemental_inputs.responses[
          "funding.expected_cost"
        ]?.value,
    )
    .toBe(100000);
});

test("나중 답변 의사는 새 자금 조달 질문 대신 한 번의 보류 확인으로 처리한다", async ({
  page,
}) => {
  await page.setViewportSize({ width: 390, height: 844 });
  const state = await setup(page, (body) =>
    body.field === "funding.expected_cost"
      ? {
          intent: "DEFER",
          reply:
            "나중에 답할게요. 자금 조달에 대해 생각해 본 적 있나요? 투자자와 논의 중인가요?",
          candidate: null,
        }
      : null,
  );
  await budget(page);
  await send(page, "예상 비용", "나중에 답할게요");
  await expect(page.locator(".latest")).toContainText("지금은 넘어가고");
  await expect(page.locator(".latest")).not.toContainText("투자자");
  const paragraphs = page.locator(".latest .assistant-message p");
  await expect(paragraphs).toHaveCount(2);
  await expect(paragraphs.nth(1)).toHaveCSS("margin-top", "14px");
  await page.screenshot({ path: "test-results/deferred-question-mobile.png" });
  const old =
    state.saved.conversation.input_state.interview["funding.expected_cost"];
  old.confirming = false;
  old.defer = false;
  old.reply = "투자자와 논의 중인가요?";
  await page.reload();
  await page.getByRole("button", { name: /^마감 도우미(?:\s|$)/ }).click();
  await expect(page.locator(".latest")).not.toContainText("투자자");
  await click(page, "미정으로 남기고 넘어갈게요");
  await expect(page.getByLabel("가용 예산", { exact: true })).toBeVisible();
  await expect
    .poll(
      () =>
        state.saved.inputs.supplemental_inputs.responses[
          "funding.expected_cost"
        ]?.answer_status,
    )
    .toBe("UNANSWERED");
});

test("이름 처리 중 같은 질문을 두 번 표시하거나 이름을 재확인하지 않는다", async ({
  page,
}) => {
  await setup(page);
  await send(page, "평가할 아이디어", "구매할 물건을 정리하는 앱");
  let release;
  const gate = new Promise((resolve) => {
    release = resolve;
  });
  await page.route("**/ideas/interview-turn/", async (route) => {
    const body = route.request().postDataJSON();
    if (body.field !== "title") return route.fallback();
    await gate;
    await route.fulfill({
      json: {
        intent: "ANSWER",
        reply: "이 이름으로 정리할까요?",
        candidate: {
          value: "장바구니 도우미",
          quote: body.utterance,
          confirmation: true,
        },
      },
    });
  });
  const title = page.getByLabel("아이디어 이름", { exact: true });
  await title.fill("장바구니 도우미로 할게요");
  await title.press("Enter");
  try {
    await expect(
      page
        .getByText("이 아이디어를 뭐라고 부르면 좋을까요?", { exact: true })
        .filter({ visible: true }),
    ).toHaveCount(1);
    await expect(
      page.getByRole("progressbar", { name: "대화 답변 생성 중" }),
    ).toBeVisible();
  } finally {
    release();
  }
  await expect(page.getByLabel("목표 고객", { exact: true })).toBeVisible();
  await expect(page.getByLabel("정리한 내용", { exact: true })).toHaveCount(0);
  await expect(page.getByLabel("아이디어 이름", { exact: true })).toHaveCount(
    0,
  );
});

test("늦게 도착한 설명 추출은 입력한 이름을 덮어쓰거나 재개 시 다시 묻지 않는다", async ({
  page,
}) => {
  const state = await setup(page);
  let release;
  const gate = new Promise((resolve) => {
    release = resolve;
  });
  await page.route("**/ideas/draft-questions/", async (route) => {
    await gate;
    await route.fulfill({
      json: {
        questions: {},
        inputs: { title: "원래 이름" },
        examples: {},
        summary: "",
      },
    });
  });
  await send(
    page,
    "평가할 아이디어",
    "서비스 이름은 원래 이름이에요. 구매할 물건을 정리하는 앱이에요.",
  );
  await send(page, "아이디어 이름", "내가 정한 이름");
  release();
  await expect(
    page.getByRole("progressbar", { name: "대화 답변 생성 중" }),
  ).toHaveCount(0);
  await expect.poll(() => state.saved.title).toBe("내가 정한 이름");
  await page.reload();
  await page.getByRole("button", { name: /^내가 정한 이름 ·/ }).click();
  await expect(page.getByLabel("목표 고객", { exact: true })).toBeVisible();
  await expect(page.getByLabel("아이디어 이름", { exact: true })).toHaveCount(
    0,
  );
  expect(state.saved.title).toBe("내가 정한 이름");
});
