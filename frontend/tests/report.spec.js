import { test, expect } from "@playwright/test";

const date = "2026-12-12T06:20:00Z";
const ready = {
  status: "COMPLETED",
  track_b_status: "COMPLETED",
  version_no: 2,
  created_at: date,
};
const card = {
  title: "기술 실증 지원",
  support_program_id: 7,
  source_url: "https://example.org/program",
  application_status: "OPEN",
  support_summary: "실증 비용 지원",
  match_reason: "기술 검증 필요",
  condition_summary: { message: "신청 전 조건 확인" },
  detail_available: true,
};
const report = {
  ...ready,
  id: 31,
  idea_id: 4,
  idea_title: "분석 당시 제목",
  result_available: true,
  result_is_current: false,
  overall_score: 70,
  score_breakdown: { market: 0 },
  evaluation_rationale: [{ criterion: "market", fact: "인터뷰 4건" }],
  market_tech_analysis: { analytical_hypotheses: ["추가 검증 필요"] },
  track_a_handoff: {
    sources: {
      "news:1": {
        source_name: "뉴스",
        source_url: "javascript:alert(1)",
        collected_at: date,
      },
    },
    market_news: [
      { title: "시장 소식", source_ref: "news:1", summary: "공개 자료" },
    ],
    patent_search: {
      items: [
        {
          patent_id: 1,
          application_no: "A123",
          title: "분류 방법",
          abstract: "분류 장치의 기술 설명",
        },
      ],
    },
  },
  similar_companies: [
    { company_id: 5, name: "사례 기업", similarity_score: 0.72 },
  ],
  risk_assessments: [
    {
      risk_type: "FUNDING_GAP",
      status: "NEEDS_REVIEW",
      evidence_fact: "금액 미입력",
      missing_evidence: ["가용 예산"],
    },
  ],
  program_recommendations: [card],
  recommendations: [
    {
      task_key: "task",
      priority_rank: 1,
      title: "고객 조사",
      is_completed: true,
    },
  ],
  roadmap_summary: [{ task_key: "task", phase: "1개월" }],
};

test.beforeEach(async ({ page }) => {
  await page.addInitScript(() =>
    sessionStorage.setItem("startfit.refresh", "token"),
  );
  for (const [path, json] of Object.entries({
    "analysis-jobs/": [],
    "accounts/token/refresh/": { access: "a", refresh: "token" },
    "accounts/me/": { id: 12, nickname: "창업자" },
    "ideas/": [{ id: 4, title: "현재 제목" }],
    "ideas/4/reports/": [
      {
        ...ready,
        report_id: 33,
        status: "TRACK_A_COMPLETED",
        track_b_status: "NOT_STARTED",
      },
      { ...ready, report_id: 32, overall_score: null },
      { ...ready, report_id: 31, overall_score: 70 },
    ],
    "reports/31/": report,
    "reports/31/track-b/": {
      result: { component_status: { program_recommendations: "COMPLETED" } },
      reference_programs: [
        {
          ...card,
          title: "작년 모집",
          support_program_id: 9,
          application_status: "CLOSED",
        },
      ],
      upcoming_programs: [],
    },
  }))
    await page.route("**/api/v1/" + path, (r) => r.fulfill({ json }));
});
test("같은 버전의 과거 보고서 선택과 점수·근거·출처 표시", async ({ page }) => {
  await page.goto("/ideas");
  await page.getByRole("button", { name: /평가 보고서 이력/ }).click();
  await expect(page.locator(".entry")).toHaveCount(3);
  await expect(page.locator(".entry").first()).toHaveAttribute(
    "href",
    "/ideas/4?version=2",
  );
  await expect(page.locator(".entry").nth(1)).toHaveAttribute(
    "href",
    "/reports/32",
  );
  await page.getByRole("link", { name: /70점 · 보고서 보기/ }).click();
  await expect(page.locator(".report-intro > div > small")).toContainText(
    "분석 당시 제목",
  );
  await expect(page.getByText(/저장 당시의 분석 결과/)).toBeVisible();
  await page.getByText("시장성 평가 근거").click();
  await expect(page.getByText("인터뷰 4건")).toBeVisible();
  const marketScore = page.locator("#scores dd").filter({
    has: page.getByText("시장성 평가 근거", { exact: true }),
  });
  await expect(marketScore).toHaveText(/^\s*0점/);
  await page.getByText("시장 소식").click();
  await expect(page.getByText("공개 자료")).toBeVisible();
  await expect(page.locator('a[href^="javascript:"]')).toHaveCount(0);
  await page.getByText("분류 방법").click();
  await expect(page.getByText(/A123/)).toBeVisible();
  await expect(page.getByText("판단 보류")).toBeVisible();
  await expect(page.getByText(/우선순위 1 · 1개월/)).toBeVisible();
  for (const path of ["companies", "companies/5", "actions"])
    await expect(
      page.locator('a[href="/reports/31/' + path + '"]'),
    ).toBeVisible();
  await expect(
    page.locator('a[href="/ideas/4/compare?target=2"]'),
  ).toBeVisible();
});
test("기본 요약을 AI 요약과 구분하고 과제에 연결된 제안을 표시한다", async ({
  page,
}) => {
  await page.route("**/reports/31/", (route) =>
    route.fulfill({
      json: {
        ...report,
        executive_summary: "예산 항목을 확인하세요.",
        market_tech_analysis: { ai04_status: "fallback" },
        roadmap_summary: [
          {
            task_key: "task",
            phase: "1개월",
            ai_suggestion: {
              method: "카페 방문 고객에게 예약 화면을 보여주세요.",
              observe: "주문을 멈춘 지점을 기록하세요.",
            },
          },
        ],
      },
    }),
  );
  await page.goto("/reports/31");
  await page.getByText(/^기본 요약/).click();
  await expect(page.getByText("예산 항목을 확인하세요.")).toBeVisible();
  await expect(page.getByText(/AI 분석 요약/)).toHaveCount(0);
  await expect(page.locator("#plan dl")).toContainText("주문을 멈춘 지점");
});
test("선정 기업이 없을 때 참고 사례와 원문만 별도 표시한다", async ({
  page,
}) => {
  await page.route("**/reports/31/", (route) =>
    route.fulfill({
      json: {
        ...report,
        similar_companies: [],
        track_a_handoff: {
          ...report.track_a_handoff,
          processing_status: { company_search: "ok" },
          company_search_summary: { scored_count: 1091, eligible_count: 0 },
        },
        market_tech_analysis: {
          related_examples: [
            {
              company_id: 7,
              name: "주문 사례",
              reason: "주문 접수를 비교하세요.",
              source_url: "https://example.org/menu",
            },
          ],
        },
      },
    }),
  );
  await page.goto("/reports/31");
  await expect(page.getByText("참고할 만한 사례")).toBeVisible();
  await expect(
    page.locator('a[href="https://example.org/menu"]'),
  ).toBeVisible();
  await expect(
    page.getByText("유사 기업 목록 보기", { exact: true }),
  ).toHaveCount(0);
  await expect(page.locator('a[href="/reports/31/companies/7"]')).toHaveCount(
    0,
  );
});
test("실행 로드맵에서 완료와 미완료 상태를 숨긴다", async ({ page }) => {
  await page.route("**/reports/31/", (route) =>
    route.fulfill({
      json: {
        ...report,
        recommendations: [
          ...report.recommendations,
          {
            task_key: "next",
            priority_rank: 2,
            title: "비용 확인",
            is_completed: false,
          },
        ],
      },
    }),
  );
  await page.goto("/reports/31");
  const plan = page.locator("#plan dl");
  await expect(plan).toContainText("고객 조사");
  await expect(plan).toContainText("비용 확인");
  await expect(plan).not.toContainText("완료");
});
test("공고 선택 후에만 질문을 불러오고 지난 모집과 구분한다", async ({
  page,
}) => {
  let calls = 0;
  await page.route("**/reports/31/programs/7/", (r) => {
    calls++;
    return r.fulfill({
      json: {
        questions: [
          { field: "team_size", label: "팀 규모", why_needed: "인원 조건" },
        ],
        source_items_to_verify: ["program.application_period"],
        source_note: "원문 확인 필요",
      },
    });
  });
  await page.goto("/reports/31");
  await expect(page.getByText("작년 모집")).toBeVisible();
  expect(calls).toBe(0);
  await page.getByRole("button", { name: "신청 조건 확인" }).first().click();
  await expect(page.getByText(/팀 규모/)).toBeVisible();
  await expect(page.getByText(/원문 확인 필요/)).toBeVisible();
  expect(calls).toBe(1);
});
test("미완료·실패 상태에서 점수와 추천을 노출하지 않는다", async ({ page }) => {
  await page.route("**/reports/31/", (r) =>
    r.fulfill({
      json: {
        ...report,
        status: "TRACK_A_COMPLETED",
        track_b_status: "FAILED",
      },
    }),
  );
  await page.goto("/reports/31");
  await expect(page.getByText(/분석 실패 · 아직/)).toBeVisible();
  await expect(page.getByText(/종합점수|실행 로드맵/)).toHaveCount(0);
});
test("이력 조회 오류와 빈 목록 및 보고서 권한 오류", async ({ page }) => {
  let retry = false;
  await page.route("**/ideas/4/reports/", (r) => {
    const status = retry ? 200 : 503;
    retry = true;
    return r.fulfill({
      status,
      json: status === 200 ? [] : { error: { message: "점검 중" } },
    });
  });
  await page.goto("/ideas");
  await page.getByRole("button", { name: /평가 보고서 이력/ }).click();
  await page.getByRole("button", { name: "다시 시도" }).click();
  await expect(page.getByText(/아직 보고서가 없어요/)).toBeVisible();
  await page.route("**/reports/31/", (r) =>
    r.fulfill({
      status: 403,
      json: { error: { message: "접근 권한이 없어요" } },
    }),
  );
  await page.goto("/reports/31");
  await expect(page.getByRole("alert")).toContainText("접근 권한이 없어요");
  await expect(page.getByText("분석 당시 제목")).toHaveCount(0);
});
test("지원사업 미요청과 정상 조회 0건을 구분한다", async ({ page }) => {
  await page.route("**/reports/31/", (r) =>
    r.fulfill({ json: { ...report, program_recommendations: [] } }),
  );
  let status = "NOT_REQUESTED";
  await page.route("**/reports/31/track-b/", (r) =>
    r.fulfill({
      json: {
        result: { component_status: { program_recommendations: status } },
        upcoming_programs: [],
        reference_programs: [],
      },
    }),
  );
  await page.goto("/reports/31");
  await expect(page.getByText(/추천을 요청하지 않았어요/)).toBeVisible();
  await expect(page.getByText("해당하는 공고가 없어요.")).toHaveCount(0);
  status = "COMPLETED";
  await page.reload();
  await expect(page.getByText("해당하는 공고가 없어요.")).toHaveCount(3);
});
