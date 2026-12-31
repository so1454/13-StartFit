import { mockInterview } from "./interviewMock.js";
import { test, expect } from "@playwright/test";
test.beforeEach(async ({ page }) => mockInterview(page));
const production = process.env.TEST_PRODUCTION === "1";

test("비로그인 사용자의 비공개 화면은 로그인으로 안내한다", async ({
  page,
}) => {
  await page.goto("/community");
  await expect(page).toHaveURL(/\/login\?redirect=/);
  await expect(
    page.getByRole("heading", { name: "다시 만나 반가워요" }),
  ).toBeVisible();
});

test("시작하기를 눌러 로그인한 뒤 대화형 입력 화면으로 복귀한다", async ({
  page,
}) => {
  await page.route("**/api/v1/analysis-jobs/", (r) => r.fulfill({ json: [] }));
  let revision = 0;
  await page.route("**/api/v1/ideas/drafts/**", (route) => {
    const request = route.request();
    if (request.method() === "GET")
      return route.fulfill({ json: { results: [], next: null, count: 0 } });
    const body = request.postDataJSON();
    if (request.method() === "PATCH") expect(body.revision).toBe(revision);
    return route.fulfill({
      status: request.method() === "POST" ? 201 : 200,
      json: { ...body, revision: ++revision },
    });
  });
  await page.route("**/api/v1/accounts/login/", async (route) =>
    route.fulfill({
      json: {
        access: "test-token",
        refresh: "test-refresh",
        user: { username: "tester", nickname: "테스터" },
      },
    }),
  );
  await page.goto("/");
  await expect(page.getByLabel("평가할 아이디어")).toHaveCount(0);
  await page
    .getByRole("link", { name: "내 아이디어 분석하기", exact: true })
    .click();
  await expect(page).toHaveURL(/\/login/);
  await page.getByLabel("아이디", { exact: true }).fill("tester");
  await page.getByLabel("비밀번호", { exact: true }).fill("test-password");
  await page.getByRole("button", { name: "로그인", exact: true }).click();
  await expect(page).toHaveURL(/\/ideas\/new/);
  await expect(page.getByLabel("평가할 아이디어")).toBeVisible();
  await page.getByRole("link", { name: "StartFit 홈" }).click();
  await page
    .getByRole("link", { name: "내 아이디어 분석하기", exact: true })
    .click();
  await expect(page).toHaveURL(/\/ideas\/new/);
  await page.route("**/api/v1/ideas/draft-questions/", (route) =>
    route.fulfill({
      json: {
        questions: { target_customer: "처음 도울 판매자는 누구인가요?" },
      },
    }),
  );
  await page.getByLabel("평가할 아이디어").fill("문의 분류 서비스");
  await page.getByRole("button", { name: "아이디어 보내기" }).click();
  await expect(
    page.getByText("문의 분류 서비스", { exact: true }),
  ).toBeVisible();
  await expect(
    page.getByText("아이디어에 맞는 질문을 준비하고 있어요…"),
  ).toHaveCount(0);
  await page.getByRole("textbox", { name: "아이디어 이름" }).fill("셀러메이트");
  await page.getByRole("button", { name: /^답변 (보내기|저장)$/ }).click();
  await expect(
    page.getByRole("heading", { name: "처음 도울 판매자는 누구인가요?" }),
  ).toBeVisible();
  await expect(page.getByText("저장 완료", { exact: true })).toBeVisible();
  expect(revision).toBeGreaterThan(1);
});

test("빌드에서는 preview 쿼리로 인증을 우회하지 못한다", async ({ page }) => {
  test.skip(!production, "배포 빌드에서 별도 실행");
  await page.goto("/ideas/new?preview=1");
  await expect(page).toHaveURL(/\/login\?redirect=/);
  await expect(page.getByRole("status")).toHaveCount(0);
});

test.describe("개발 전용 화면 검수", () => {
  test.describe("답변 수정 중 임시 입력", () => {
    const click = (page, name) =>
      page.getByRole("button", { name, exact: true }).click();
    const box = (page, name) =>
      page.getByRole("textbox", { name, exact: true });
    async function send(page, name, value) {
      const input = box(page, name);
      await input.fill(value);
      await input.press("Enter");
    }
    test.beforeEach(async ({ page }) => {
      await page.goto("/?preview=1");
      await page
        .getByRole("link", { name: "내 아이디어 분석하기", exact: true })
        .click();
      await send(page, "평가할 아이디어", "판매자 문의 분류 서비스");
      await send(page, "아이디어 이름", "분류 도우미");
      await send(page, "목표 고객", "판매자");
      await send(page, "해결하려는 문제", "반복 문의");
      await send(page, "핵심 기능·기술", "문의 유형 분류");
      await click(page, "건너뛰기");
      await click(page, "아이디어 단계");
      await click(page, "나중에 답할게요");
      await click(page, "지원이 필요해요");
    });

    async function budget(page) {
      await click(page, "건너뛰기");
      await click(page, "건너뛰기");
      await send(page, "다음 준비 목표", "개발");
      await send(page, "예산 기간", "1개월");
      await send(page, "비용 용도", "인건비");
    }

    test("가용 예산이 기간 변경 후 예상 비용으로 옮겨가지 않는다", async ({
      page,
    }) => {
      await budget(page);
      await send(page, "예상 비용", "500,000");
      await box(page, "가용 예산").fill("120000");
      await click(page, "예산 기간 수정");
      await send(page, "예산 기간", "3개월");
      await expect(box(page, "예상 비용")).toHaveValue("");
      await send(page, "예상 비용", "900000");
      await expect(box(page, "가용 예산")).toHaveValue("");
      await send(page, "가용 예산", "0");
      await expect(
        page.getByRole("group", { name: "자금 부족 영향" }),
      ).toBeVisible();
    });

    test("수정 취소·동일 답변·무관한 수정은 작성 중 금액을 유지하고 용도 변경은 초기화한다", async ({
      page,
    }) => {
      await budget(page);
      const cost = box(page, "예상 비용");
      await cost.fill("120,000");
      await click(page, "예산 기간 수정");
      await box(page, "예산 기간").fill("2개월");
      await click(page, "취소");
      await expect(cost).toHaveValue("120,000");
      await click(page, "예산 기간 수정");
      await send(page, "예산 기간", "1개월");
      await expect(cost).toHaveValue("120,000");
      await click(page, "아이디어 이름 수정");
      await send(page, "아이디어 이름", "새 도우미");
      await expect(cost).toHaveValue("120,000");
      await click(page, "비용 용도 수정");
      await send(page, "비용 용도", "홍보비");
      await expect(cost).toHaveValue("");
    });

    test("앞선 답변을 재사용하고 고객 수정 뒤에도 무관한 기술 입력은 보존한다", async ({
      page,
    }) => {
      await click(page, "네");
      await expect(box(page, "첫 고객군")).toHaveCount(0);
      await expect(box(page, "검증할 문제")).toHaveCount(0);
      await click(page, "건너뛰기");
      await click(page, "네");
      await expect(box(page, "시험 대상 기능")).toHaveCount(0);
      await expect(
        page.getByRole("group", { name: "기술 문제 영향" }),
      ).toBeVisible();
      await click(page, "목표 고객 수정");
      await send(page, "목표 고객", "해외 판매자");
      await click(page, "네");
      await click(page, "건너뛰기");
      await expect(
        page.getByRole("group", { name: "기술 문제 영향" }),
      ).toBeVisible();
      await expect(box(page, "시험 대상 기능")).toHaveCount(0);
    });

    test("모바일에서 자금 질문을 숨겼다 다시 열어도 이전 금액은 사라진다", async ({
      page,
    }) => {
      await page.setViewportSize({ width: 375, height: 812 });
      await budget(page);
      await send(page, "예상 비용", "300000");
      await box(page, "가용 예산").fill("200000");
      await click(page, "자금 지원 필요 여부 수정");
      await click(page, "아직 필요한 비용을 계산해보지 않았어요");
      await click(page, "자금 지원 필요 여부 수정");
      await click(page, "지원이 필요해요");
      await expect(box(page, "다음 준비 목표")).toHaveValue("");
      await send(page, "다음 준비 목표", "시험");
      await send(page, "예산 기간", "2개월");
      await send(page, "비용 용도", "재료비");
      await expect(box(page, "예상 비용")).toHaveValue("");
      await send(page, "예상 비용", "400000");
      await expect(box(page, "가용 예산")).toHaveValue("");
    });
  });

  test("검수용 마이페이지는 실제 프로필을 요청하지 않는다", async ({
    page,
  }) => {
    const requests = [];
    page.on("request", (request) => {
      if (request.url().includes("/accounts/me/"))
        requests.push(request.method());
    });
    await page.goto("/mypage?preview=1");
    await expect(
      page.getByText(/실제 프로필을 조회하거나 수정하지 않아요/),
    ).toBeVisible();
    await expect(page.getByRole("button", { name: "프로필 수정" })).toHaveCount(
      0,
    );
    expect(requests).toEqual([]);
  });
  test.skip(production, "검수 모드는 개발 서버 전용");

  test("랜딩 본문 팔레트와 공통 헤더·데스크톱 여백을 유지한다", async ({
    page,
  }) => {
    await page.goto("/?preview=1");
    await expect(page.locator("body")).toHaveCSS(
      "background-color",
      "rgb(252, 253, 252)",
    );
    await expect(
      page.getByRole("navigation", { name: "주 메뉴" }),
    ).toBeVisible();
    await expect(page.locator(".landing-page")).toHaveCSS(
      "background-color",
      "rgb(252, 253, 252)",
    );
    const bounds = await page
      .locator(".landing-container")
      .first()
      .boundingBox();
    expect(bounds.x).toBeGreaterThanOrEqual(100);
    await expect(page.locator("aside")).toHaveCount(0);
    await expect(
      page.getByRole("heading", { name: "내 아이디어, 사업이 될 수 있을까?" }),
    ).toBeVisible();
  });

  test("목적 설명형 질문과 미확인 응답을 보존하고 서버 요청 없이 저장한다", async ({
    page,
  }) => {
    const requests = [];
    page.on("request", (request) => {
      if (new URL(request.url()).pathname.startsWith("/api/v1/"))
        requests.push(request.url());
    });
    await page.goto("/?preview=1");
    await page
      .getByRole("link", { name: "내 아이디어 분석하기", exact: true })
      .click();
    await expect(page.locator(".home-services")).toHaveCount(0);
    for (const [name, text] of [
      ["평가할 아이디어", "판매자 반복 문의를 분류해주는 서비스"],
      ["아이디어 이름", "셀러메이트"],
      ["목표 고객", "1인 온라인 판매자"],
      ["해결하려는 문제", "반복 문의에 시간이 오래 걸려요"],
    ]) {
      const input = page.getByRole("textbox", { name });
      await input.fill(text);
      await input.press("Enter");
    }
    await page.getByRole("button", { name: "건너뛰기" }).click();
    await page.getByRole("button", { name: "건너뛰기" }).click();
    await page.getByRole("button", { name: "아이디어 단계" }).click();
    await page.getByRole("button", { name: "있어요", exact: true }).click();
    await expect(page.getByTestId("chat-toast")).toContainText("다시 확인");
    await page.getByRole("button", { name: "나중에 답할게요" }).click();
    await page
      .getByRole("button", { name: "아직 필요한 비용을 계산해보지 않았어요" })
      .click();
    for (let i = 0; i < 3; i++)
      await page.getByRole("button", { name: "건너뛰기" }).click();
    await expect(
      page.getByRole("heading", { name: "답변을 이렇게 정리했어요." }),
    ).toBeVisible();
    await page.getByRole("button", { name: "목표 고객 수정" }).click();
    await page
      .getByRole("textbox", { name: "목표 고객" })
      .fill("소규모 온라인 판매자");
    await page.getByRole("button", { name: /^답변 (보내기|저장)$/ }).click();
    await page.getByRole("button", { name: "건너뛰기" }).click();
    await expect(page.locator(".review")).toContainText("소규모 온라인 판매자");
    await page.getByRole("button", { name: "검수용으로 저장" }).click();
    await expect(
      page.getByRole("heading", { name: "셀러메이트" }),
    ).toBeVisible();
    const mvp = page
      .locator(".detail-list > div")
      .filter({ has: page.locator("dt", { hasText: /^MVP$/ }) });
    await expect(mvp.locator("dd")).toHaveText("미확인");
    const funding = page
      .locator(".detail-list > div")
      .filter({ has: page.locator("dt", { hasText: "자금 지원 필요 여부" }) });
    await expect(funding.locator("dd")).toHaveText("미확인");
    expect(requests).toEqual([]);
  });

  test("커뮤니티 분류와 검색 결과 없음 상태를 표시한다", async ({ page }) => {
    await page.goto("/community?preview=1");
    await expect(page.locator(".post-row")).toHaveCount(4);
    await page.getByRole("button", { name: "질문·답변", exact: true }).click();
    await expect(page.locator(".post-row")).toHaveCount(2);
    await page
      .getByLabel("게시글 검색", { exact: true })
      .fill("없는 검색어 1234");
    await expect(page.getByText("아직 표시할 이야기가 없어요")).toBeVisible();
  });

  test("검수용 글과 댓글을 작성할 수 있고 HTML을 실행하지 않는다", async ({
    page,
  }) => {
    await page.goto("/community/new?preview=1");
    await page.getByLabel("제목", { exact: true }).fill("검수용 질문");
    await page
      .getByLabel("내용", { exact: true })
      .fill(
        "<script>window.__unsafe = true</script>고객 인터뷰 경험이 궁금해요",
      );
    await page.getByRole("button", { name: "검수용으로 등록" }).click();
    await expect(
      page.getByRole("heading", { name: "검수용 질문", exact: true }),
    ).toBeVisible();
    await expect(page.locator(".article-body")).toContainText("<script>");
    expect(await page.evaluate(() => window.__unsafe)).toBeUndefined();
    await page.getByLabel("댓글 내용").fill("검수용 댓글이에요");
    await page.getByRole("button", { name: "검수용 댓글 등록" }).click();
    await expect(page.locator(".comment")).toContainText("검수용 댓글이에요");
  });

  test("375px 화면에서도 상단 메뉴와 카드가 가로로 넘치지 않는다", async ({
    page,
  }) => {
    await page.setViewportSize({ width: 375, height: 812 });
    for (const path of [
      "/?preview=1",
      "/ideas/new?preview=1",
      "/community?preview=1",
      "/signup?preview=1",
    ]) {
      await page.goto(path);
      await expect(
        page.getByRole("navigation", { name: "주 메뉴" }),
      ).toBeVisible();
      expect(
        await page.evaluate(
          () => document.documentElement.scrollWidth <= window.innerWidth,
        ),
      ).toBe(true);
      await expect(page.locator("aside")).toHaveCount(0);
    }
  });

  test("종료한 검수 모드는 다음 이동에서 되살아나지 않는다", async ({
    page,
  }) => {
    await page.goto("/?preview=1");
    await page.getByRole("button", { name: "검수 종료" }).click();
    await expect(
      page.getByText("화면 검수 모드", { exact: false }),
    ).toHaveCount(0);
    await page
      .getByRole("navigation")
      .getByRole("link", { name: "커뮤니티", exact: true })
      .click();
    await expect(page).toHaveURL(/\/login\?redirect=/);
  });
});

test("최종 보고서 비교와 선택한 버전의 재분석", async ({ page }) => {
  await page.route("**/api/v1/analysis-jobs/", (r) => r.fulfill({ json: [] }));
  await page.route("**/accounts/token/refresh/", (r) =>
    r.fulfill({ json: { access: "test", refresh: "token" } }),
  );
  await page.route("**/accounts/me/", (r) =>
    r.fulfill({ json: { id: 12, nickname: "창업자" } }),
  );
  const versions = [1, 3].map((n) => ({
    id: n,
    version_no: n,
    revision: 2,
    last_analysis_status: "COMPLETED",
    latest_report_id: n,
  }));
  await page.route("**/ideas/12/", (r) =>
    r.fulfill({
      json: { id: 12, title: "상담", versions, latest_version_no: 3 },
    }),
  );
  await page.route("**/ideas/12/compare/**", (r) =>
    r.fulfill({
      json: {
        base_version: {
          version_no: 1,
          report_id: 1,
          overall_score: 62,
          high_risk_count: 1,
        },
        target_version: {
          version_no: 3,
          report_id: 3,
          overall_score: 78,
          high_risk_count: 0,
        },
        comparison_available: true,
        changed_fields: [],
        score_delta: 16,
        added_companies: ["새 기업"],
        removed_companies: [],
        remaining_risks: [],
        resolved_risks: [],
        risk_changes: [
          {
            risk_type: "FUNDING_GAP",
            before: "HIGH",
            after: "MEDIUM",
            change: "IMPROVED",
          },
          {
            risk_type: "TECH_DIFF_REVIEW",
            before: "LOW",
            after: "NEEDS_REVIEW",
            change: "NEEDS_REVIEW",
          },
        ],
        recommendation_changes: {
          added: ["고객 인터뷰"],
          removed: [],
          updated: [],
        },
      },
    }),
  );
  await page.route("**/ideas/12/analyze/", (r) =>
    r.fulfill({ json: { status: "TRACK_A_COMPLETED", report_id: 4 } }),
  );
  await page.addInitScript(() =>
    sessionStorage.setItem("startfit.refresh", "token"),
  );
  await page.goto("/ideas/12/compare");
  await expect(page.getByText(/62 → 78/)).toBeVisible();
  await expect(page.getByText("1건 → 0건")).toBeVisible();
  await expect(page.getByText("고객 인터뷰")).toBeVisible();
  await expect(page.getByText("자금 부족")).toBeVisible();
  await expect(page.getByText("높음 → 중간 (완화)")).toBeVisible();
  await expect(page.getByText("낮음 → 미확인 (판단 보류)")).toBeVisible();
  await page.getByLabel("기준 버전").selectOption("3");
  await expect(page.getByRole("button", { name: "비교하기" })).toBeDisabled();
  await page.getByLabel("기준 버전").selectOption("1");
  await page.getByRole("button", { name: "비교하기" }).click();
  page.once("dialog", (d) => d.accept());
  const posted = page.waitForRequest("**/ideas/12/analyze/");
  await page.getByRole("link", { name: "v3 재분석" }).click();
  expect((await posted).postDataJSON()).toEqual({
    version_no: 3,
    revision: 2,
    force_refresh: true,
  });
  await expect(page.getByText(/시장·기업 분석 완료/)).toBeVisible();
});
