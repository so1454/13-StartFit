import { test, expect } from "@playwright/test";

const password = "River!74928sun";
const refresh = (page) =>
  page.evaluate(() => sessionStorage.getItem("startfit.refresh"));

test("예산 기간 삭제 후 초안을 다시 열어도 이전 금액과 미전송 답변은 저장되지 않는다", async ({
  page,
}) => {
  test.setTimeout(60000);
  const username = "budget_" + Date.now();
  const signup = await page.request.post("/api/v1/accounts/signup/", {
    data: {
      username,
      email: username + "@example.org",
      password1: password,
      password2: password,
      nickname: "예산테스터",
      startup_stage: "EARLY",
    },
  });
  expect(signup.status()).toBe(201);
  await page.goto("/");
  await page.evaluate(
    (token) => sessionStorage.setItem("startfit.refresh", token),
    (await signup.json()).refresh,
  );
  await page.goto("/ideas/new");
  const click = async (name) => {
    await page.getByRole("button", { name, exact: true }).click();
    if (["건너뛰기", "나중에 답할게요"].includes(name))
      await page
        .getByRole("button", {
          name: "미정으로 남기고 넘어갈게요",
          exact: true,
        })
        .click();
  };
  const box = (name) => page.getByRole("textbox", { name, exact: true });
  const send = async (name, value) => {
    await box(name).fill(value);
    await box(name).press("Enter");
  };
  await send("평가할 아이디어", "판매자 문의 분류 서비스");
  await send("아이디어 이름", "예산 검증 도우미");
  await send("목표 고객", "판매자");
  await send("해결하려는 문제", "반복 문의");
  await click("건너뛰기");
  await click("건너뛰기");
  await click("아이디어 단계");
  await click("나중에 답할게요");
  await click("지원이 필요해요");
  await click("건너뛰기");
  await click("건너뛰기");
  await send("다음 준비 목표", "개발");
  await send("예산 기간", "1개월");
  await send("비용 용도", "개발비");
  await send("예상 비용", "500000");
  await box("가용 예산").fill("120000");
  await click("예산 기간 수정");
  await send("예산 기간", "2개월");
  await expect(box("예상 비용")).toHaveValue("");
  await send("예상 비용", "800000");
  page.once("dialog", (dialog) => dialog.accept());
  await send("가용 예산", "예산 기간 삭제");
  await expect(box("예산 기간")).toHaveValue("");
  await expect(page.getByText("저장 완료", { exact: true })).toBeVisible();
  await page.reload();
  const resumed = page.waitForResponse("**/ideas/drafts/*/");
  await page.getByRole("button", { name: /예산 검증 도우미/ }).click();
  const draft = await (await resumed).json();
  const answers = draft.inputs.supplemental_inputs.responses;
  expect(answers["funding.purpose"].value).toBe("개발비");
  for (const key of ["period", "expected_cost", "available_budget", "currency"])
    expect(answers["funding." + key]).toBeUndefined();
  expect(JSON.stringify(draft.conversation)).not.toMatch(
    /120000|500000|800000/,
  );
  await send("예산 기간", "3개월");
  await expect(box("예상 비용")).toHaveValue("");
  await send("예상 비용", "900000");
  await expect(box("가용 예산")).toHaveValue("");
});

test("가입과 로그인, 세션 복원, 로그아웃, 원래 보호 화면 복귀", async ({
  page,
}) => {
  const username = "founder_" + Date.now();
  const id = page.getByLabel("아이디", { exact: true });
  const secret = page.getByLabel("비밀번호", { exact: true });
  const login = page.getByRole("button", { name: "로그인", exact: true });
  const logout = page.getByRole("button", { name: "로그아웃" });
  await page.goto("/signup");
  await id.fill(username);
  await page.getByLabel("이메일").fill(username + "@example.org");
  await page.getByLabel("닉네임").fill("창업테스터");
  await secret.fill(password);
  await page.getByLabel("비밀번호 확인").fill(password);
  const stage = page.getByRole("combobox");
  await expect(stage).toHaveValue("");
  await expect(stage).toHaveJSProperty("required", true);
  await stage.selectOption("EARLY");
  const signup = page.getByRole("button", { name: "가입하고 시작하기" });
  await signup.scrollIntoViewIfNeeded();
  const created = page.waitForResponse("**/api/v1/accounts/signup/");
  await signup.click();
  expect((await created).status()).toBe(201);
  await expect(page).toHaveURL("/ideas/new");
  await expect(page.getByLabel("평가할 아이디어")).toBeVisible();

  const first = await refresh(page);
  expect(Boolean(first)).toBe(true);
  const me = page.waitForResponse("**/api/v1/accounts/me/");
  await page.reload();
  expect((await me).status()).toBe(200);
  const renewed = await refresh(page);
  expect(Boolean(renewed && renewed !== first)).toBe(true);
  await logout.click();
  await expect(page).toHaveURL("/");
  expect(await refresh(page)).toBeNull();
  const rejected = await page.request.post("/api/v1/accounts/token/refresh/", {
    data: { refresh: renewed },
  });
  expect(rejected.status()).toBe(401);

  await page.goto("/login");
  await id.fill(username);
  await secret.fill("incorrect-password");
  await login.click();
  await expect(page.getByRole("alert")).toContainText("아이디 또는 비밀번호");
  await secret.fill(password);
  await login.click();
  await expect(page).toHaveURL("/ideas/new");
  await page.goto("/signup?redirect=https%3A%2F%2Fexample.org");
  await expect(page).toHaveURL("/ideas/new");
  await logout.click();
  await expect(page).toHaveURL("/");

  const original = "/community?category=question#posts";
  await page.goto(original);
  await page.locator(".auth-switch").getByText("회원가입").click();
  await expect(page).toHaveURL(/\/signup\?redirect=/);
  await page.locator(".auth-switch").getByText("로그인").click();
  await expect(page).toHaveURL(/\/login\?redirect=/);
  await expect(login).toBeVisible();
  await id.fill(username);
  await secret.fill(password);
  await login.click();
  await expect(page).toHaveURL(original);
});

test("만료된 세션에서 보호 화면에 접근하면 로그인으로 안내한다", async ({
  page,
}) => {
  await page.goto("/");
  await page.evaluate(() =>
    sessionStorage.setItem("startfit.refresh", "expired"),
  );
  await page.goto("/ideas");
  await expect(page).toHaveURL(/\/login\?redirect=/);
  await expect(page.getByText(/로그인이 만료됐어요/)).toBeVisible();
  expect(await refresh(page)).toBeNull();
});

test("마이페이지 프로필 변경·취소·재시도와 선택 항목 삭제", async ({
  page,
}) => {
  const username = "profile_" + Date.now();
  const email = username + "@example.org";
  const signup = await page.request.post("/api/v1/accounts/signup/", {
    data: {
      username,
      email,
      password1: password,
      password2: password,
      nickname: "기존대표",
      startup_stage: "EARLY",
      interest_fields: ["AI/ML"],
    },
  });
  expect(signup.status()).toBe(201);
  await page.goto("/");
  await page.evaluate(
    (token) => sessionStorage.setItem("startfit.refresh", token),
    (await signup.json()).refresh,
  );
  const patches = [];
  let reads = 0;
  await page.route("**/api/v1/accounts/me/", async (route) => {
    const request = route.request();
    if (request.method() === "GET") reads++;
    if (request.method() === "PATCH") {
      patches.push(request.postDataJSON());
      if (patches.length === 1)
        return route.fulfill({
          status: 503,
          json: { detail: "잠시 후 다시 시도해주세요." },
        });
    }
    await route.continue();
  });
  await page.goto("/mypage");
  const button = (name) => page.getByRole("button", { name, exact: true });
  const nickname = page.getByLabel("닉네임", { exact: true });
  const bio = page.getByLabel("소개", { exact: true });
  await expect(page.getByText(email)).toBeVisible();
  expect(reads).toBe(1);
  await page.getByRole("link", { name: "StartFit 홈" }).click();
  await expect(page.getByRole("link", { name: "시작하기" })).toBeVisible();
  await page.getByRole("link", { name: "마이페이지" }).click();
  await expect(page.getByText(email)).toBeVisible();
  expect(reads).toBe(2);
  await button("프로필 수정").click();
  await nickname.fill("변경취소");
  await button("AI/ML").click();
  await button("취소").click();
  await button("프로필 수정").click();
  await expect(nickname).toHaveValue("기존대표");
  await expect(button("AI/ML")).toHaveAttribute("aria-pressed", "true");
  await nickname.fill("   ");
  await button("저장").click();
  await expect(page.getByRole("alert")).toContainText("닉네임");
  expect(patches).toHaveLength(0);
  await nickname.fill(" 새대표 ");
  await page.getByRole("combobox").selectOption("GROWTH");
  await button("FinTech").click();
  await bio.fill("결제 서비스 개발 중");
  await button("저장").click();
  await expect(page.getByRole("alert")).toContainText("다시 시도");
  await expect(bio).toHaveValue("결제 서비스 개발 중");
  await button("저장").click();
  await expect(
    page.getByRole("heading", { name: "새대표님의 공간" }),
  ).toBeVisible();
  expect(patches[1]).toEqual({
    nickname: "새대표",
    startup_stage: "GROWTH",
    interest_fields: ["AI/ML", "FinTech"],
    bio: "결제 서비스 개발 중",
  });
  await page.reload();
  await expect(page.getByText("성장·확장 중")).toBeVisible();
  expect(reads).toBe(3);
  await expect(page.getByText("AI/ML, FinTech")).toBeVisible();
  await expect(page.getByText("결제 서비스 개발 중")).toBeVisible();
  await page.setViewportSize({ width: 375, height: 812 });
  await button("프로필 수정").click();
  expect(
    await page.evaluate(
      () => document.documentElement.scrollWidth <= innerWidth,
    ),
  ).toBe(true);
  await button("AI/ML").click();
  await button("FinTech").click();
  await bio.fill("");
  await button("저장").click();
  await expect(page.getByText("미선택")).toBeVisible();
  expect(patches[2]).toEqual({ interest_fields: [], bio: "" });
});

test("비공개 초안 이어쓰기, 저장·구조화·분석 실패 후 수정 및 삭제", async ({
  page,
}) => {
  test.setTimeout(60000);
  const username = "idea_" + Date.now();
  const signup = await page.request.post("/api/v1/accounts/signup/", {
    data: {
      username,
      email: username + "@example.org",
      password1: password,
      password2: password,
      nickname: "창업자",
      startup_stage: "EARLY",
    },
  });
  expect(signup.status()).toBe(201);
  await page.goto("/");
  await page.evaluate(
    (token) => sessionStorage.setItem("startfit.refresh", token),
    (await signup.json()).refresh,
  );
  const button = (name) => page.getByRole("button", { name, exact: true });
  const send = async (name, value) => {
    const field = page.getByRole("textbox", { name, exact: true });
    await field.fill(value);
    await field.press("Enter");
  };
  let analyses = 0;
  await page.route("**/ideas/*/analyze/", async (route) => {
    analyses++;
    await route.fulfill({
      status: 503,
      json: { error: { message: "분석 서버 점검 중" } },
    });
  });
  await page.goto("/ideas/new");
  await send("평가할 아이디어", "문의 분류 서비스");
  await send("아이디어 이름", "분류 도우미");
  await expect(page.getByText("저장 완료", { exact: true })).toBeVisible();
  await page.reload();
  await page.getByRole("button", { name: /분류 도우미/ }).click();
  await send("목표 고객", "판매자");
  await send("해결하려는 문제", "반복 문의");
  await button("건너뛰기").click();
  await button("미정으로 남기고 넘어갈게요").click();
  await button("건너뛰기").click();
  await button("미정으로 남기고 넘어갈게요").click();
  await button("아이디어 단계").click();
  await button("나중에 답할게요").click();
  await button("미정으로 남기고 넘어갈게요").click();
  await button("현재 예산으로 진행할 수 있어요").click();
  for (let step = 0; step < 2; step++) {
    await button("건너뛰기").click();
    await button("미정으로 남기고 넘어갈게요").click();
  }
  await send("다음 준비 목표", "없음");
  await button("추천받을게요").click();
  page.once("dialog", (d) => d.accept());
  await send("답변 변경 요청", "목표 고객 지워줘");
  await send("목표 고객", "소상공인");
  await button("건너뛰기").click();
  await button("미정으로 남기고 넘어갈게요").click();
  await button("저장하고 분석 시작").click();
  await expect(page.getByRole("alert")).toContainText("분석 서버 점검 중", {
    timeout: 15000,
  });
  expect(analyses).toBe(1);
  await expect(page.getByText("소상공인", { exact: true })).toBeVisible();
  await button("제목 수정").click();
  await page.getByLabel("아이디어 이름").fill("문의 도우미");
  await button("저장").click();
  await expect(
    page.getByRole("heading", { name: "문의 도우미" }),
  ).toBeVisible();
  await page.getByRole("link", { name: "내용 수정" }).click();
  await button("목표 고객 수정").click();
  await send("목표 고객", "고객 지원팀");
  await button("건너뛰기").click();
  await button("미정으로 남기고 넘어갈게요").click();
  await button("수정 저장").click();
  await expect(
    page.locator("dd").filter({ hasText: "고객 지원팀" }),
  ).toBeVisible();
  expect(analyses).toBe(1);
  page.on("dialog", (d) => d.accept());
  await button("아이디어 삭제").click();
  await expect(page).toHaveURL("/ideas");
  await expect(page.getByText("첫 아이디어를 남겨보세요")).toBeVisible();
});

test("복사본 편집·비교·재분석과 버전 삭제 후 번호 보존", async ({ page }) => {
  test.setTimeout(60000);
  const username = "version_" + Date.now();
  const res = await page.request.post("/api/v1/accounts/signup/", {
    data: {
      username,
      email: username + "@example.org",
      nickname: "테스터",
      startup_stage: "EARLY",
      password1: password,
      password2: password,
    },
  });
  const { access, refresh } = await res.json();
  const created = await page.request.post("/api/v1/ideas/", {
    headers: { Authorization: "Bearer " + access },
    data: {
      title: "문의 도우미",
      revenue_model: "월 구독",
      solution_summary: "분류 서비스",
      problem_statement: "반복 문의",
      target_customer: "판매자",
      preparation_stage: "IDEA",
      has_funding_need: false,
    },
  });
  expect(created.status()).toBe(201);
  const { id } = await created.json();
  await page.goto("/");
  await page.evaluate(
    (token) => sessionStorage.setItem("startfit.refresh", token),
    refresh,
  );
  await page.goto("/ideas/" + id);
  const button = (name) => page.getByRole("button", { name, exact: true });
  const select = page.getByLabel("아이디어 버전");
  await expect(select).toHaveValue("1");
  page.on("dialog", (d) => d.accept());
  await button("새 버전").click();
  await button("아니요").click();
  await page.getByLabel("고객 접근 방법", { exact: true }).fill("판매자 모임");
  await button("답변 보내기").click();
  await button("네").click();
  await button("아니요").click();
  await button("아니요").click();
  await page.getByLabel("시험 대상 기능", { exact: true }).fill("문의 분류");
  await button("답변 보내기").click();
  await button("계속 진행할 수 있어요").click();
  for (const value of ["베타 출시", "3개월", "개발", "-10", "300,000", "0"]) {
    const box = page.locator(".idea-composer textarea, .amount-entry input");
    await box.fill(value);
    await box.press("Enter");
    if (value === "-10")
      await expect(page.getByLabel("비용 계산 확인")).toContainText("음수");
  }
  await button("필수 준비가 멈춰요").click();
  await button("추천받을게요").click();
  await expect(page.getByText(/v1의 답변을 v2/)).toBeVisible();
  await button("목표 고객 수정").click();
  const input = page.getByRole("textbox", { name: "목표 고객", exact: true });
  await input.fill("온라인 브랜드");
  await input.press("Enter");
  await button("건너뛰기").click();
  await button("미정으로 남기고 넘어갈게요").click();
  await button("수정 저장").click();
  await expect(select).toHaveValue("2");
  const saved = await page.request.get("/api/v1/ideas/" + id + "/", {
    headers: { Authorization: "Bearer " + access },
  });
  const versions = (await saved.json()).versions;
  const responses = versions.find((v) => v.version_no === 2).supplemental_inputs
    .responses;
  expect(responses["funding.expected_cost"].value).toBe(300000);
  expect(responses["funding.available_budget"].value).toBe(0);
  expect(responses["funding.blocking_next_step"].value).toBe(true);
  expect(responses["technical_validation.tested"].value).toBe(false);
  expect(responses["market_validation.validated"].answer_status).toBe(
    "UNANSWERED",
  );
  expect(responses["market_validation.first_customer"]).toBeUndefined();
  expect(responses["market_validation.price_is_core"].value).toBe(true);
  expect(responses["market_validation.price_validated"].value).toBe(false);
  expect(responses.program_opt_in.value).toBe(true);
  const confirmed = versions.find((v) => v.version_no === 2).supplemental_inputs
    .confirmed_fields;
  expect(confirmed).toContain("funding.available_budget");
  expect(confirmed).not.toContain("market_validation.first_customer");
  expect(confirmed).not.toContain("market_validation.validated");
  await page.getByRole("link", { name: "버전 비교" }).click();
  await expect(page.getByText("판매자 → 온라인 브랜드")).toBeVisible();
  await expect(page.getByText(/최종 보고서가 필요/)).toBeVisible();
  await expect(page.getByText("종합 점수")).toHaveCount(0);
  await page.setViewportSize({ width: 375, height: 812 });
  expect(
    await page.evaluate(
      () => document.documentElement.scrollWidth <= innerWidth,
    ),
  ).toBe(true);
  await page.getByRole("link", { name: "v1 상세·분석" }).click();
  await expect(page.locator("dd").filter({ hasText: "판매자" })).toBeVisible();
  await select.selectOption("2");
  await expect(
    page.locator("dd").filter({ hasText: "온라인 브랜드" }),
  ).toBeVisible();
  const calls = [];
  await page.route("**/ideas/*/analyze/", async (r) => {
    calls.push(r.request().postDataJSON());
    await r.fulfill({ json: { status: "TRACK_A_COMPLETED", report_id: 101 } });
  });
  await button("분석 시작").click();
  await button("재분석").click();
  await expect.poll(() => calls.length).toBe(2);
  expect(calls[1]).toMatchObject({ version_no: 2, force_refresh: true });
  await button("버전 삭제").click();
  await expect(select).toHaveValue("1");
  await button("새 버전").click();
  await expect(page.getByText(/v1의 답변을 v3/)).toBeVisible();
});

test("커뮤니티 게시글·공개 요약·댓글·답글·반응과 필터", async ({ page }) => {
  test.setTimeout(60000);
  const username = "writer_" + Date.now();
  const res = await page.request.post("/api/v1/accounts/signup/", {
    data: {
      username,
      email: username + "@example.org",
      nickname: "테스터",
      startup_stage: "EARLY",
      password1: password,
      password2: password,
    },
  });
  const { refresh } = await res.json();

  await page.goto("/");
  await page.evaluate(
    (token) => sessionStorage.setItem("startfit.refresh", token),
    refresh,
  );
  await page.goto("/community/new");
  const button = (name) => page.getByRole("button", { name, exact: true });
  await page.getByLabel("제목", { exact: true }).fill("팀원 구해요");
  await page.getByLabel("내용", { exact: true }).fill("본문");
  await page.getByLabel("태그", { exact: true }).fill("팀, 개발");
  await page.getByLabel("아이디어·보고서 요약 공유").check();
  await page.getByLabel("공개 요약").fill("회원용 요약");
  await button("등록").click();
  await expect(page.getByText("회원용 요약")).toBeVisible();
  await page.goto("/mypage");
  const activity = page.getByRole("region", { name: "내 활동" });
  await button("공유한 요약").click();
  await activity.getByRole("link", { name: /회원용 요약/ }).click();
  await expect(page.locator("article h1")).toHaveText("팀원 구해요");
  await button("좋아요 0").click();
  await expect(button("좋아요 1")).toHaveAttribute("aria-pressed", "true");
  await button("북마크").click();
  await expect(button("북마크 해제")).toBeVisible();
  await page.getByLabel("댓글 내용").fill("질문");
  await button("댓글 등록").click();
  await button("답글").click();
  await page.getByLabel("답글 내용").fill("답변");
  await button("답글 등록").click();
  await page.locator(".reply").getByText("수정").click();
  await page.getByLabel("댓글 수정 내용").fill("수정된 답변");
  await button("수정 저장").click();
  await expect(page.locator(".reply")).toContainText("수정된 답변");
  await page.getByText("글 수정", { exact: true }).click();
  await page.getByLabel("아이디어·보고서 요약 공유").uncheck();
  await page.getByLabel("제목", { exact: true }).fill("모집 완료");
  await button("수정 저장").click();
  await expect(page.locator("article h1")).toHaveText("모집 완료");
  await expect(page.getByText("회원용 요약")).toHaveCount(0);
  await expect(page.locator(".reply")).toContainText("수정된 답변");
  page.on("dialog", (dialog) => dialog.accept());
  await button("삭제").first().click();
  await expect(page.locator(".comment")).toHaveCount(0);
  await page.goto("/mypage");
  await button("공유한 요약").click();
  await expect(activity).toContainText("현재 공유 중인 요약이 없어요.");
  await button("작성한 글").click();
  await activity.getByRole("link", { name: /모집 완료/ }).click();
  await expect(page.locator("article h1")).toHaveText("모집 완료");
  await page.goto("/community");
  await page.getByLabel("북마크").check();
  await page.getByLabel("내 글", { exact: true }).check();
  await page.getByLabel("게시글 검색").fill("#없는태그");
  await expect(page.locator(".empty-state")).toBeVisible();
  await page.getByLabel("게시글 검색").fill("#개발");
  await page.locator(".post-row").filter({ hasText: "모집 완료" }).click();
  await button("글 삭제").click();
  await expect(page).toHaveURL("/community");
  await expect(page.locator(".empty-state")).toBeVisible();
});

test("백그라운드 분석·보고서·맞춤 추천·과제 완료와 공고 답변 재분석", async ({
  page,
}) => {
  test.setTimeout(90000);
  const username = "async_" + Date.now();
  const res = await page.request.post("/api/v1/accounts/signup/", {
    data: {
      username,
      email: username + "@example.org",
      nickname: "테스터",
      startup_stage: "EARLY",
      password1: password,
      password2: password,
    },
  });
  const { access, refresh } = await res.json();
  const created = await page.request.post("/api/v1/ideas/", {
    headers: { Authorization: "Bearer " + access },
    data: {
      title: "문의 도우미",
      solution_summary: "분류 서비스",
      supplemental_inputs: {
        responses: {
          program_opt_in: { answer_status: "ANSWERED", value: true },
        },
      },
      problem_statement: "반복 문의",
      target_customer: "판매자",
      preparation_stage: "IDEA",
      has_funding_need: false,
    },
  });
  expect(created.status()).toBe(201);
  const { id } = await created.json();
  await page.goto("/");
  await page.evaluate(
    (token) => sessionStorage.setItem("startfit.refresh", token),
    refresh,
  );
  await page.goto("/ideas/" + id);
  const button = (name) => page.getByRole("button", { name, exact: true });

  const sent = page.waitForResponse("**/ideas/*/analyze/");
  await button("분석 시작").click();
  expect((await sent).status()).toBe(202);
  await expect(page.locator(".job-stages li")).toHaveCount(5);
  await page.getByRole("link", { name: /내 평가 내역/ }).click();
  await expect(page.locator(".idea-card progress")).toBeVisible();
  await page.reload();
  await expect(page.locator(".job-count")).toHaveText("● 1");
  await page.setViewportSize({ width: 375, height: 812 });
  expect(
    await page.evaluate(
      () => document.documentElement.scrollWidth <= innerWidth,
    ),
  ).toBe(true);
  await page.getByRole("link", { name: "커뮤니티", exact: true }).click();
  await expect(page.locator(".job-notices")).toContainText(
    "분석이 완료되었어요",
    { timeout: 20000 },
  );
  await expect(page).toHaveURL("/community");
  await page.locator(".job-notices a").click();
  await expect(page.locator(".report-intro > div > small")).toContainText(
    "문의 도우미",
  );
  await expect(page.locator(".ov-ring strong.pending")).toHaveText("보류");
  await expect(page.locator("#scores dl dt")).toHaveCount(5);
  await expect(page.locator("#risks dt")).toHaveCount(5);
  await page.getByText("실행 준비도 평가 근거").click();
  await expect(page.getByText(/MVP 보유 · 미확인/)).toBeVisible();
  await expect(
    page.getByRole("heading", { name: "실행 로드맵" }),
  ).toBeVisible();
  await expect(page.getByRole("alert")).toHaveCount(0);
  const reportUrl = page.url();
  await page.goto("/mypage");
  const activity = page.getByRole("region", { name: "내 활동" });
  await expect(
    activity.getByRole("link", { name: /문의 도우미/ }),
  ).toBeVisible();
  await activity
    .getByRole("button", { name: /문의 도우미 평가 보고서 이력/ })
    .click();
  await activity.getByRole("link", { name: /보고서 보기/ }).click();
  await expect(page).toHaveURL(reportUrl);
  await page.getByRole("link", { name: "보고서 이력" }).click();
  await page
    .getByRole("button", { name: /문의 도우미 평가 보고서 이력/ })
    .click();
  await page.getByRole("link", { name: /종합점수 보류 · 보고서 보기/ }).click();
  await expect(page).toHaveURL(reportUrl);
  await expect(page.locator("#scores")).toBeVisible();
  expect(
    await page.evaluate(
      () => document.documentElement.scrollWidth <= innerWidth,
    ),
  ).toBe(true);
  await expect(page.locator(".job-count")).toHaveCount(0);
  await page.getByRole("link", { name: /유사 기업 목록 보기/ }).click();
  await expect(
    page.getByRole("heading", { name: "유사 기업", exact: true }),
  ).toBeVisible();
  await page.getByRole("link", { name: "문의 도우미 기업 상세 보기" }).click();
  await expect(page.getByText("고객 응대 도구 출시").first()).toBeVisible();
  await expect(
    page.getByRole("link", { name: "기업 홈페이지 ↗", exact: true }),
  ).toHaveAttribute("href", "https://example.org/home");
  expect(
    await page.evaluate(
      () => document.documentElement.scrollWidth <= innerWidth,
    ),
  ).toBe(true);
  await page
    .getByRole("link", { name: "평가 보고서 보기", exact: true })
    .click();
  await expect(page).toHaveURL(reportUrl);
  await page.getByRole("link", { name: /맞춤 추천 보기/ }).click();
  await expect(page.getByRole("heading", { name: "맞춤 추천" })).toBeVisible();
  const firstTask = page.locator("article[id^='task-']").first();
  const taskId = await firstTask.getAttribute("id");
  await firstTask.getByRole("button", { name: /완료 표시/ }).click();
  await expect(
    firstTask.getByRole("button", { name: /완료 취소/ }),
  ).toBeVisible();
  await page.reload();
  await page
    .locator("#" + taskId)
    .getByRole("button", { name: /완료 취소/ })
    .click();
  await expect(
    page.locator("#" + taskId).getByRole("button", { name: /완료 표시/ }),
  ).toBeVisible();
  await expect(
    page.getByText("판매자 문의 분류 서비스 개발 지원", { exact: true }),
  ).toBeVisible();
  await firstTask.getByRole("button", { name: /완료 표시/ }).click();
  await expect(
    firstTask.getByRole("button", { name: /완료 취소/ }),
  ).toBeVisible();
  await button("신청 조건 확인").click();
  await page
    .getByRole("combobox", { name: /답변 방식/ })
    .selectOption("ANSWERED");
  await page.locator("fieldset input").fill("광주");
  expect(
    await page.evaluate(
      () => document.documentElement.scrollWidth <= innerWidth,
    ),
  ).toBe(true);
  page.once("dialog", (d) => d.accept());
  const saved = page.waitForResponse("**/ideas/*/versions/");
  const started = page.waitForResponse("**/ideas/*/analyze/");
  await button("새 버전에 저장하고 분석").click();
  const next = await (await saved).json();
  expect(next.version_no).toBe(2);
  expect(next.applicant_context.business_region).toBe("광주");
  expect(
    next.supplemental_inputs.responses["applicant_context.business_region"]
      .value,
  ).toBe("광주");
  expect((await started).status()).toBe(202);
  await expect(page).toHaveURL("/ideas/" + id + "?version=2");
  await expect(page.locator(".job-notices")).toContainText(
    "분석이 완료되었어요",
    { timeout: 20000 },
  );
  await page.locator(".job-notices a").click();
  await expect(page.getByText(/평가 보고서 · v2/)).toBeVisible();
  await page.getByRole("link", { name: /맞춤 추천 보기/ }).click();
  await expect(page.getByText(/개 중 0개 완료/)).toBeVisible();
  await button("신청 조건 확인").click();
  await expect(page.getByText(/저장 당시 결과예요/)).toBeVisible();
  await expect(page.getByRole("combobox", { name: /답변 방식/ })).toHaveCount(
    0,
  );
  await page.goto(reportUrl + "/actions");
  await expect(
    page.locator("#" + taskId).getByRole("button", { name: /완료 취소/ }),
  ).toBeVisible();
  await button("신청 조건 확인").click();
  await expect(page.getByRole("combobox", { name: /답변 방식/ })).toHaveValue(
    "",
  );
});

test("자연어 비용의 미확정 상태와 직접 고친 정리를 실제 초안에 보존한다", async ({
  page,
}) => {
  test.setTimeout(90000);
  const username = "cost_" + Date.now();
  const signup = await page.request.post("/api/v1/accounts/signup/", {
    data: {
      username,
      email: username + "@example.org",
      password1: password,
      password2: password,
      nickname: "비용테스터",
      startup_stage: "EARLY",
    },
  });
  expect(signup.status()).toBe(201);
  await page.goto("/");
  await page.evaluate(
    (token) => sessionStorage.setItem("startfit.refresh", token),
    (await signup.json()).refresh,
  );
  await page.goto("/ideas/new");
  const click = async (name) => {
    await page.getByRole("button", { name, exact: true }).click();
    if (["건너뛰기", "나중에 답할게요"].includes(name))
      await page
        .getByRole("button", {
          name: "미정으로 남기고 넘어갈게요",
          exact: true,
        })
        .click();
  };
  const send = async (label, value) => {
    const box = page.getByRole("textbox", { name: label, exact: true });
    await box.fill(value);
    await box.press("Enter");
  };
  for (const [label, value] of [
    ["평가할 아이디어", "문의 분류 도구"],
    ["아이디어 이름", "비용 확인 도우미"],
    ["목표 고객", "판매자"],
    ["해결하려는 문제", "반복 문의"],
    ["핵심 기능·기술", "문의 분류"],
  ])
    await send(label, value);
  await click("건너뛰기");
  await click("아이디어 단계");
  await click("나중에 답할게요");
  await click("지원이 필요해요");
  await click("건너뛰기");
  await click("건너뛰기");
  await send("다음 준비 목표", "뭐 시제품 개발이겠지?");
  await send("예산 기간", "한 6개월 정도?");
  await send("비용 용도", "인건비, 기자재");
  await send("예상 비용", "인건비 월 200만원씩 3개월, 기자재 100만원");
  await expect(page.getByText("저장 완료", { exact: true })).toBeVisible();
  await page.reload();
  await page.getByRole("button", { name: /비용 확인 도우미 ·/ }).click();
  await expect(page.getByLabel("비용 계산 확인")).toContainText("7,000,000원");
  await click("이 금액으로 정리할게요");
  await send("가용 예산", "0");
  await click("계속 진행할 수 있어요");
  await click("건너뛰기");
  await expect(page.locator(".review")).toContainText("약 6개월");
  await click("아이디어 이름 정리 수정");
  await send("아이디어 이름", "직접 고친 비용 도우미");
  await expect(page.getByText("저장 완료", { exact: true })).toBeVisible();
  await page.reload();
  const read = page.waitForResponse("**/ideas/drafts/*/");
  await page.getByRole("button", { name: /직접 고친 비용 도우미 ·/ }).click();
  const stored = await (await read).json();
  expect(
    stored.inputs.supplemental_inputs.responses["funding.expected_cost"].value,
  ).toBe(7000000);
  expect(stored.conversation.input_state.manual_fields).toContain("title");
  expect(
    stored.conversation.input_state.raw_answers["funding.expected_cost"],
  ).toContain("200만원씩 3개월");
  expect(stored.conversation.input_state.pending_costs).toEqual({});
  await expect(page.locator(".review")).toContainText("직접 고친 비용 도우미");
  await click("예상 비용 정리 수정");
  await send("예상 비용", "모르겠어요");
  await expect(page.getByText("저장 완료", { exact: true })).toBeVisible();
  await expect(page.locator(".latest")).toContainText("어느 부분");
  await expect(
    page.getByRole("textbox", { name: "예상 비용", exact: true }),
  ).toBeVisible();
  const token = await page.evaluate(() =>
    sessionStorage.getItem("startfit.refresh"),
  );
  const renewed = await page.request.post("/api/v1/accounts/token/refresh/", {
    data: { refresh: token },
  });
  const access = (await renewed.json()).access;
  const latest = await page.request.get(
    "/api/v1/ideas/drafts/" + stored.id + "/",
    { headers: { Authorization: "Bearer " + access } },
  );
  const answers = (await latest.json()).inputs.supplemental_inputs.responses;
  expect(answers["funding.expected_cost"]).toEqual({
    answer_status: "ANSWERED",
    value: 7000000,
  });
  expect(
    (await latest.json()).conversation.input_state.interview[
      "funding.expected_cost"
    ].intent,
  ).toBe("UNCERTAIN");
  expect(answers["funding.available_budget"]).toEqual({
    answer_status: "ANSWERED",
    value: 0,
  });
});

test("AI 추출 오류가 있어도 화장품 앱 첫 설명은 실제 서버에서 저장하고 다음 질문으로 진행한다", async ({
  page,
}) => {
  const username = "idea_" + Date.now();
  const signup = await page.request.post("/api/v1/accounts/signup/", {
    data: {
      username,
      email: username + "@example.org",
      password1: password,
      password2: password,
      nickname: "입력테스터",
      startup_stage: "EARLY",
    },
  });
  expect(signup.status()).toBe(201);
  const session = await signup.json();
  const headers = { Authorization: "Bearer " + session.access };
  await page.goto("/");
  await page.evaluate(
    (token) => sessionStorage.setItem("startfit.refresh", token),
    session.refresh,
  );
  await page.goto("/ideas/new");
  await page
    .getByLabel("평가할 아이디어", { exact: true })
    .fill("화장품에 대한 유해약품을 알려주는 앱");
  await page.getByLabel("평가할 아이디어", { exact: true }).press("Enter");
  await expect(page.getByLabel("아이디어 이름", { exact: true })).toBeVisible();
  await expect(page.getByText("저장 완료", { exact: true })).toBeVisible();
  await expect(page.getByTestId("chat-toast")).toHaveCount(0);
  const drafts = await page.request.get("/api/v1/ideas/drafts/", { headers });
  const summary = (await drafts.json()).results[0];
  const saved = await page.request.get(
    "/api/v1/ideas/drafts/" + summary.id + "/",
    { headers },
  );
  expect((await saved.json()).inputs.solution_summary).toBe(
    "화장품에 대한 유해약품을 알려주는 앱",
  );
});

test("명확한 없음은 실제 DB에서 NONE으로 보존하고 없는 준비 계획의 추가 질문을 생략한다", async ({
  page,
}) => {
  const username = "none_" + Date.now();
  const signup = await page.request.post("/api/v1/accounts/signup/", {
    data: {
      username,
      email: username + "@example.org",
      password1: password,
      password2: password,
      nickname: "없음테스터",
      startup_stage: "EARLY",
    },
  });
  expect(signup.status()).toBe(201);
  const session = await signup.json();
  const headers = { Authorization: "Bearer " + session.access };
  await page.goto("/");
  await page.evaluate(
    (token) => sessionStorage.setItem("startfit.refresh", token),
    session.refresh,
  );
  await page.goto("/ideas/new");
  const send = async (name, value) => {
    const box = page.getByRole("textbox", { name, exact: true });
    await box.fill(value);
    await box.press("Enter");
  };
  const click = (name) =>
    page.getByRole("button", { name, exact: true }).click();
  const skip = async () => {
    await click("건너뛰기");
    await click("미정으로 남기고 넘어갈게요");
  };
  await send("평가할 아이디어", "화장품 성분을 알려주는 앱");
  await send("아이디어 이름", "성분 도우미");
  await send("목표 고객", "화장품 성분을 확인하고 싶은 사람");
  await send("해결하려는 문제", "성분표를 이해하기 어려워요");
  await send("핵심 기능·기술", "없어 그런거");
  await send("수익모델", "없음");
  await click("아이디어 단계");
  await click("아직 없어요");
  await click("현재 예산으로 진행할 수 있어요");
  await skip();
  await skip();
  await send(
    "다음 준비 목표",
    "지금 별도로 진행할 준비 계획은 전혀 세우지 않았어요.",
  );
  await expect(
    page.getByRole("group", { name: "지원사업 추천" }),
  ).toBeVisible();
  await expect(page.getByText("저장 완료", { exact: true })).toBeVisible();
  const list = await page.request.get("/api/v1/ideas/drafts/", { headers });
  const id = (await list.json()).results[0].id;
  const savedResponse = await page.request.get(
    "/api/v1/ideas/drafts/" + id + "/",
    { headers },
  );
  const saved = await savedResponse.json();
  expect(saved.inputs.core_technology).toBeNull();
  expect(saved.inputs.revenue_model).toBeNull();
  expect(saved.inputs.supplemental_inputs.responses["funding.step"]).toEqual({
    answer_status: "NONE",
    value: null,
  });
  expect(
    saved.inputs.supplemental_inputs.responses["funding.expected_cost"],
  ).toBeUndefined();
  expect(saved.conversation.input_state.absent_fields).toContain(
    "revenue_model",
  );
  await page.reload();
  await page.getByRole("button", { name: /^성분 도우미 ·/ }).click();
  await expect(
    page.getByRole("group", { name: "지원사업 추천" }),
  ).toBeVisible();
  await expect(page.getByLabel("예산 기간", { exact: true })).toHaveCount(0);
});

for (const namedInDescription of [false, true]) {
  test(
    "이름은 한 번만 받고 실제 초안 저장·재개에서 유지한다: " +
      (namedInDescription ? "첫 설명에 이름 포함" : "별도로 이름 입력"),
    async ({ page }) => {
      const username = "name_" + Date.now();
      const signup = await page.request.post("/api/v1/accounts/signup/", {
        data: {
          username,
          email: username + "@example.org",
          password1: password,
          password2: password,
          nickname: "이름테스터",
          startup_stage: "EARLY",
        },
      });
      expect(signup.status()).toBe(201);
      const session = await signup.json();
      const headers = { Authorization: "Bearer " + session.access };
      await page.goto("/");
      await page.evaluate(
        (token) => sessionStorage.setItem("startfit.refresh", token),
        session.refresh,
      );
      await page.goto("/ideas/new");
      const description = namedInDescription
        ? "서비스 이름은 장바구니 도우미예요. 구매할 물건을 정리하는 앱이에요."
        : "구매할 물건을 정리하는 앱";
      await page
        .getByLabel("평가할 아이디어", { exact: true })
        .fill(description);
      await page.getByLabel("평가할 아이디어", { exact: true }).press("Enter");
      if (!namedInDescription) {
        const name = page.getByLabel("아이디어 이름", { exact: true });
        await expect(name).toBeVisible();
        await name.fill("이름은 장바구니 도우미로 할게요");
        await name.press("Enter");
      }
      await expect(page.getByLabel("목표 고객", { exact: true })).toBeVisible();
      await expect(
        page.getByLabel("아이디어 이름", { exact: true }),
      ).toHaveCount(0);
      await expect(page.getByLabel("정리한 내용", { exact: true })).toHaveCount(
        0,
      );
      await expect(page.getByText("저장 완료", { exact: true })).toBeVisible();
      const response = await page.request.get("/api/v1/ideas/drafts/", {
        headers,
      });
      const draft = (await response.json()).results[0];
      expect(draft.title).toBe("장바구니 도우미");
      const savedResponse = await page.request.get(
        "/api/v1/ideas/drafts/" + draft.id + "/",
        { headers },
      );
      const saved = await savedResponse.json();
      expect(saved.inputs.solution_summary).toBe(description);
      expect(saved.title).toBe("장바구니 도우미");
      expect(
        saved.conversation.messages.some((message) =>
          message.content.includes("이 내용으로 정리해볼까요?"),
        ),
      ).toBe(false);
      await page.reload();
      await page.getByRole("button", { name: /^장바구니 도우미 ·/ }).click();
      await expect(page.getByLabel("목표 고객", { exact: true })).toBeVisible();
      await expect(
        page.getByLabel("아이디어 이름", { exact: true }),
      ).toHaveCount(0);
    },
  );
}

async function startBoundaryChat(page, prefix) {
  const username = "fixed_interview_" + prefix + Date.now();
  const response = await page.request.post("/api/v1/accounts/signup/", {
    data: {
      username,
      email: username + "@example.org",
      password1: password,
      password2: password,
      nickname: "입력검증",
      startup_stage: "EARLY",
    },
  });
  expect(response.status()).toBe(201);
  const session = await response.json();
  await page.goto("/");
  await page.evaluate(
    (token) => sessionStorage.setItem("startfit.refresh", token),
    session.refresh,
  );
  await page.goto("/ideas/new");
  return { Authorization: "Bearer " + session.access };
}

test("실제 서버에서 주변 사람 동의는 고객으로 저장하지 않고 미산정 선택은 보존한다", async ({
  page,
}) => {
  const headers = await startBoundaryChat(page, "meaning");
  const send = async (label, value) => {
    const box = page.getByLabel(label, { exact: true });
    await box.fill(value);
    await box.press("Enter");
  };
  const click = (name) =>
    page.getByRole("button", { name, exact: true }).click();
  await send("평가할 아이디어", "쇼핑몰 문의를 분류하는 앱");
  await send("아이디어 이름", "문의 분류");
  await send("목표 고객", "있음");
  await expect(page.locator(".latest")).toContainText("어떤 일을 하거나");
  await expect(page.getByLabel("목표 고객", { exact: true })).toBeVisible();
  await send("목표 고객", "쇼핑몰 판매자");
  await send("해결하려는 문제", "반복 문의에 오래 걸려요");
  await send("핵심 기능·기술", "없음");
  await send("수익모델", "없음");
  await click("아이디어 단계");
  await click("아직 없어요");
  await click("아직 필요한 비용을 계산해보지 않았어요");
  await expect(
    page.getByRole("group", { name: "고객 반응 확인" }),
  ).toBeVisible();
  await expect(page.getByText("저장 완료", { exact: true })).toBeVisible();
  const list = await page.request.get("/api/v1/ideas/drafts/", { headers });
  const id = (await list.json()).results[0].id;
  const response = await page.request.get("/api/v1/ideas/drafts/" + id + "/", {
    headers,
  });
  const saved = await response.json();
  expect(saved.inputs.target_customer).toBe("쇼핑몰 판매자");
  expect(saved.inputs.has_funding_need).toBeNull();
  expect(saved.inputs.supplemental_inputs.responses.has_funding_need).toEqual({
    answer_status: "UNKNOWN",
    selected_option: "COST_NOT_ESTIMATED",
    value: null,
  });
});

test("긴 대화가 누적돼도 실제 서버는 한도 내 요청을 받고 원문 전체를 저장한다", async ({
  page,
}) => {
  test.setTimeout(60000);
  const headers = await startBoundaryChat(page, "long");
  const lengths = [];
  page.on("request", (request) => {
    if (!request.url().endsWith("/ideas/interview-turn/")) return;
    const body = request.postDataJSON();
    lengths.push(
      body.utterance.length +
        Object.values(body.context).reduce((n, value) => n + value.length, 0) +
        body.messages.reduce((n, message) => n + message.content.length, 0),
    );
  });
  const send = async (label, value) => {
    const box = page.getByLabel(label, { exact: true });
    await box.fill(value);
    const received = page.waitForResponse("**/ideas/interview-turn/");
    await box.press("Enter");
    expect((await received).status()).toBe(200);
    await expect(page.locator(".idea-composer textarea")).toBeEnabled();
  };
  await send(
    "평가할 아이디어",
    "판매자 문의 분류 서비스입니다. ".repeat(800).slice(0, 9000),
  );
  await send("아이디어 이름", "긴 대화 확인");
  await send("목표 고객", "쇼핑몰 판매자");
  const raw =
    "장문 검토 사례 " +
    "반복 문의의 처리에 시간이 오래 걸립니다. ".repeat(600).slice(0, 8900);
  for (let i = 0; i < 10; i++) await send("해결하려는 문제", raw);
  expect(Math.max(...lengths)).toBeLessThanOrEqual(76000);
  await expect(page.getByText("저장 완료", { exact: true })).toBeVisible();
  const list = await page.request.get("/api/v1/ideas/drafts/", { headers });
  const id = (await list.json()).results[0].id;
  const response = await page.request.get("/api/v1/ideas/drafts/" + id + "/", {
    headers,
  });
  const saved = await response.json();
  expect(
    saved.conversation.messages.reduce(
      (n, message) => n + message.content.length,
      0,
    ),
  ).toBeGreaterThan(80000);
  expect(
    saved.conversation.messages.some(
      (message) => message.content === raw.trim(),
    ),
  ).toBe(true);
  expect(JSON.stringify(saved.conversation)).not.toContain(
    "[이전 대화 일부 생략]",
  );
});
