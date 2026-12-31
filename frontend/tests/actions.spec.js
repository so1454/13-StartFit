import { test, expect } from "@playwright/test";
const url = "/reports/17/actions";
const task = {
  id: 45,
  task_key: "budget",
  priority_rank: 1,
  title: "예산 정리",
  description: "예산 확인",
  match_reason: "비용 미확인",
  completion_conditions: ["필수 지출 구분"],
  is_completed: false,
  is_active: true,
};
const patent = {
  ...task,
  id: 47,
  priority_rank: 2,
  title: "기능 대조",
  task_key: "patent-1",
  prerequisites: ["budget"],
  patent_review_status: "UNREVIEWED",
  patent_snapshot: {
    title: "문의 분류 장치",
    application_no: "KR-1",
    source: { source_name: "KIPRIS", source_url: "https://example.org/patent" },
  },
};
const program = {
  support_program_id: 9,
  title: "시제품 지원",
  application_status: "OPEN",
  application_target: "초기 창업팀",
  eligibility_status: "NEEDS_REVIEW",
  related_risk_types: ["TECH_VALIDATION_GAP"],
  match_reason: "시제품 제작",
  detail_available: true,
};
const report = {
  id: 17,
  idea_id: 8,
  version_no: 2,
  idea_title: "기존 버전",
  status: "COMPLETED",
  track_b_status: "COMPLETED",
  result_available: true,
  risk_assessments: [
    {
      risk_type: "TECH_VALIDATION_GAP",
      status: "NEEDS_REVIEW",
      missing_evidence: ["시험 방법"],
    },
  ],
  risk_gaps: [],
  recommendations: [patent, task],
  program_recommendations: [program],
  patent_review_summary: {
    source_coverage_status: "PARTIAL",
    delivered_unique_count: 1,
    reviewed_unique_count: 0,
  },
};
function question(field, label, input_type, common = false) {
  return {
    field,
    label,
    input_type,
    response_key: "applicant_context." + field,
    save_path: common ? "applicant_context." + field : null,
    answer_statuses: ["ANSWERED", "NONE", "UNKNOWN"],
  };
}
const questions = [
  question("team_size", "팀 인원", "number", true),
  question("founded_on", "설립일", "date", true),
  question("requirement_operating", "정상 운영", "boolean"),
  question("industry", "분야", "text"),
  question("requirement_check", "조건 확인", "boolean"),
  question("requirement_optional", "추가 조건", "text"),
];
const respond = (page, pattern, json, status = 200) =>
  page.route("**/api/v1/" + pattern, (r) => r.fulfill({ json, status }));
test.beforeEach(async ({ page }) => {
  await page.addInitScript(() =>
    sessionStorage.setItem("startfit.refresh", "token"),
  );
  await respond(page, "accounts/token/refresh/", {
    access: "a",
    refresh: "token",
  });
  await respond(page, "accounts/me/", { id: 1, nickname: "창업자" });
  await respond(page, "analysis-jobs/", []);
  await respond(page, "reports/17/", report);
  await respond(page, "reports/17/track-b/", {
    result: { component_status: { program_recommendations: "COMPLETED" } },
    reference_programs: [],
    upcoming_programs: [],
  });
  await respond(page, "reports/17/programs/9/", {
    questions,
    source_items_to_verify: ["program.eligibility_conditions"],
    source_note: "공식 원문 필요",
  });
});
test("서버 우선순위와 미검토 특허, 보완 질문, 완료 조건", async ({ page }) => {
  await page.goto(url);
  await expect(page.locator("article[id^=task-] h3")).toHaveText([
    "예산 정리",
    "기능 대조",
  ]);
  await page.getByText(/기술 검증 부족 · 판단 보류/).click();
  await expect(page.getByText(/시험 방법/)).toBeVisible();
  await page.getByText(/관련성 미확인 · 문의 분류 장치/).click();
  await expect(page.getByText(/출원번호 KR-1/)).toBeVisible();
  await expect(page.getByText(/관련 0건/)).toHaveCount(0);
  await page.getByText("완료 기준").first().click();
  await expect(
    page.locator("#task-45").getByText("필수 지출 구분"),
  ).toBeVisible();
  await expect(page.getByText(/선행 과제 · 예산 정리/)).toBeVisible();
});
test("완료 저장 실패 시 상태 보존과 재시도, 이중 제출 차단", async ({
  page,
}) => {
  let calls = 0;
  let release;
  const held = new Promise((resolve) => (release = resolve));
  await page.route("**/recommendations/45/", async (r) => {
    calls++;
    expect(r.request().method()).toBe("PATCH");
    expect(r.request().postDataJSON()).toEqual({ is_completed: true });
    if (calls === 1)
      return r.fulfill({
        status: 409,
        json: { error: { message: "이전 과제" } },
      });
    await held;
    await r.fulfill({
      json: {
        ...task,
        is_completed: true,
        completed_at: "2026-12-20T12:00:00Z",
      },
    });
  });
  await page.goto(url);
  const mark = page.getByRole("button", { name: "예산 정리 완료 표시" });
  await expect(mark).toBeVisible();
  await expect(page.getByText("미완료", { exact: true })).toHaveCount(0);
  await mark.click();
  await expect(page.getByRole("alert")).toContainText("이전 과제");
  await expect(page.getByText(/2개 중 0개 완료/)).toBeVisible();
  await mark.click();
  await expect(mark).toBeDisabled();
  release();
  await expect(page.getByText(/2개 중 1개 완료/)).toBeVisible();
  expect(calls).toBe(2);
});
test("선택 공고의 답변 형식·취소·기존 버전 보존·저장 충돌", async ({
  page,
}) => {
  await respond(page, "ideas/8/", {
    versions: [
      { version_no: 3, revision: 8 },
      {
        version_no: 2,
        revision: 5,
        solution_summary: "보존",
        applicant_context: { business_region: "광주", startup_stage: "EARLY" },
        supplemental_inputs: {
          responses: {
            program_opt_in: { answer_status: "ANSWERED", value: true },
          },
        },
        conversation: { messages: [], summary: "요약" },
      },
    ],
  });
  let body = null;
  await page.route("**/ideas/8/versions/", (r) => {
    body = r.request().postDataJSON();
    return r.fulfill({
      status: 409,
      json: { error: { message: "버전 변경" } },
    });
  });
  await page.goto(url + "?program=9");
  await expect(page.getByText(/공식 원문 필요/)).toBeVisible();
  const save = page.getByRole("button", { name: "새 버전에 저장하고 분석" });
  await expect(save).toBeDisabled();
  for (const [name, status] of [
    ["팀 인원", "ANSWERED"],
    ["설립일", "ANSWERED"],
    ["정상 운영", "ANSWERED"],
    ["분야", "UNKNOWN"],
    ["조건 확인", "NONE"],
  ])
    await page.getByLabel(name + " 답변 방식").selectOption(status);
  await page.getByLabel("팀 인원", { exact: true }).fill("3");
  await page.getByLabel("설립일", { exact: true }).fill("2025-05-01");
  await page
    .getByLabel("정상 운영", { exact: true })
    .selectOption({ label: "아니요" });
  page.once("dialog", (d) => d.dismiss());
  await save.click();
  expect(body).toBeNull();
  page.once("dialog", (d) => d.accept());
  await save.click();
  await expect(page.getByRole("alert")).toContainText("버전 변경");
  expect(body).toMatchObject({
    source_version_no: 2,
    source_revision: 5,
    solution_summary: "보존",
    conversation: { summary: "요약" },
  });
  expect(body.applicant_context).toEqual({
    business_region: "광주",
    team_size: 3,
    founded_on: "2025-05-01",
  });
  expect(body.supplemental_inputs.responses).toEqual({
    program_opt_in: { answer_status: "ANSWERED", value: true },
    "applicant_context.team_size": { answer_status: "ANSWERED", value: 3 },
    "applicant_context.founded_on": {
      answer_status: "ANSWERED",
      value: "2025-05-01",
    },
    "applicant_context.requirement_operating": {
      answer_status: "ANSWERED",
      value: false,
    },
    "applicant_context.industry": { answer_status: "UNKNOWN", value: null },
    "applicant_context.requirement_check": {
      answer_status: "NONE",
      value: null,
    },
  });
});
test("미완료와 권한 오류에 과제 변경 차단", async ({ page }) => {
  await respond(page, "reports/17/", {
    ...report,
    status: "TRACK_A_COMPLETED",
    track_b_status: "NOT_STARTED",
  });
  await page.goto(url);
  await expect(page.getByText(/전체 평가 대기/)).toBeVisible();
  await expect(page.getByRole("button", { name: /완료 표시/ })).toHaveCount(0);
  await respond(page, "reports/17/", { error: { message: "권한 없음" } }, 403);
  await page.reload();
  await expect(page.getByRole("alert")).toContainText("권한 없음");
  await expect(page.getByText("기존 버전")).toHaveCount(0);
});
test("미요청, 특허 조회 실패 및 과제 0건 구분", async ({ page }) => {
  await respond(page, "reports/17/", {
    ...report,
    recommendations: [],
    program_recommendations: [],
    patent_review_summary: { source_coverage_status: "UNAVAILABLE" },
  });
  await respond(page, "reports/17/track-b/", {
    result: { component_status: { program_recommendations: "NOT_REQUESTED" } },
  });
  await page.goto(url);
  await expect(page.getByText(/특허 조회에 실패/)).toBeVisible();
  await expect(page.getByText(/추천을 요청하지 않았어요/)).toBeVisible();
  await expect(page.getByText(/추천된 실행 과제가 없어요/)).toBeVisible();
});
