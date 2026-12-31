import { test, expect } from "@playwright/test";
test.skip(process.env.TEST_PRODUCTION === "1", "개발 전용 미리보기");
async function send(page, label, text) {
  const box = page.getByRole("textbox", { name: label, exact: true });
  await box.fill(text);
  await box.press("Enter");
}
const click = (page, name) =>
  page.getByRole("button", { name, exact: true }).click();
async function basics(page) {
  await page.emulateMedia({ reducedMotion: "reduce" });
  await page.goto("/ideas/new?preview=1");
  await send(page, "평가할 아이디어", "판매자 문의를 분류하는 서비스");
  await send(page, "아이디어 이름", "문의 도우미");
  await send(page, "목표 고객", "혼자 쇼핑몰을 운영하는 판매자");
  await send(page, "해결하려는 문제", "반복 문의 때문에 교환 요청을 놓쳐요");
  await send(page, "핵심 기능·기술", "문의 유형 분류");
  await click(page, "건너뛰기");
}
async function budget(page) {
  await basics(page);
  await click(page, "아이디어 단계");
  await click(page, "나중에 답할게요");
  await click(page, "지원이 필요해요");
  await click(page, "건너뛰기");
  await click(page, "건너뛰기");
  await send(page, "다음 준비 목표", "뭐 다음은 그러면 시제품 개발이겠지?");
  await send(page, "예산 기간", "한 6개월 정도?");
  await send(page, "비용 용도", "인건비와 기자재");
}
test("선택형에도 입력창이 남고 필수 표시와 편집 아이콘이 명확하다", async ({
  page,
}) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await basics(page);
  await expect(
    page.getByRole("textbox", { name: "제품 준비 단계", exact: true }),
  ).toBeVisible();
  await expect(page.locator(".latest .question-meta")).toContainText("필수");
  const meta = await page.locator(".latest .question-meta").boundingBox();
  const heading = await page.locator(".latest h2").boundingBox();
  expect(meta.y + meta.height).toBeLessThanOrEqual(heading.y);
  await expect(
    page
      .getByRole("button", { name: "목표 고객 수정", exact: true })
      .locator("svg"),
  ).toBeVisible();
  await send(page, "제품 준비 단계", "아이디어만 있어요");
  await send(page, "MVP 보유 여부", "아직 만들지 않았어요");
  await send(page, "자금 지원 필요 여부", "아직 계산 안 했어요");
  await expect(
    page.getByRole("group", { name: "고객 반응 확인" }),
  ).toBeVisible();
  expect(
    await page.evaluate(
      () => document.documentElement.scrollWidth <= innerWidth,
    ),
  ).toBeTruthy();
  await page.screenshot({ path: "test-results/conversation-mobile.png" });
});
test("기본 답변은 재사용하고 검증 근거만 추가하며 다른 주제는 저장하지 않는다", async ({
  page,
}) => {
  await basics(page);
  await click(page, "아이디어 단계");
  await click(page, "나중에 답할게요");
  await click(page, "아직 필요한 비용을 계산해보지 않았어요");
  await click(page, "아니요");
  await expect(
    page.getByRole("textbox", { name: "첫 고객군", exact: true }),
  ).toHaveCount(0);
  await expect(
    page.getByRole("textbox", { name: "검증할 문제", exact: true }),
  ).toHaveCount(0);
  await send(page, "고객 접근 방법", "다른 사업 아이디어 추천해줘");
  await expect(page.getByTestId("chat-toast")).toBeVisible();
  await expect(
    page.getByRole("textbox", { name: "고객 접근 방법", exact: true }),
  ).toBeVisible();
  await send(page, "고객 접근 방법", "판매자 모임");
  await click(page, "아니요");
  await expect(
    page.getByRole("textbox", { name: "시험 대상 기능", exact: true }),
  ).toHaveCount(0);
  await expect(
    page.getByRole("group", { name: "기술 문제 영향" }),
  ).toBeVisible();
});
test("항목별 자연어 비용을 확인 후 반영하고 최종 정리의 수동 수정은 보존한다", async ({
  page,
}) => {
  await budget(page);
  await send(page, "예상 비용", "인건비 월 200만 원씩 3개월, 기자재 100만 원");
  await expect(page.getByLabel("비용 계산 확인")).toContainText("7,000,000원");
  await expect(
    page.getByRole("textbox", { name: "예상 비용", exact: true }),
  ).toBeVisible();
  await click(page, "이 금액으로 정리할게요");
  await send(page, "가용 예산", "0");
  await click(page, "계속 진행할 수 있어요");
  await click(page, "건너뛰기");
  await expect(page.locator(".review")).toContainText("시제품 개발");
  await expect(page.locator(".review")).toContainText("약 6개월");
  await expect(page.locator(".review")).not.toContainText("개발이겠지");
  await click(page, "다음 준비 목표 정리 수정");
  await send(page, "다음 준비 목표", "직접 다듬은 목표입니다?");
  await send(page, "예산 기간", "6개월");
  await send(page, "비용 용도", "기자재");
  await send(page, "예상 비용", "7000000");
  await send(page, "가용 예산", "0");
  await click(page, "계속 진행할 수 있어요");
  await expect(page.locator(".review")).toContainText(
    "직접 다듬은 목표입니다?",
  );
  await click(page, "아이디어 이름 정리 수정");
  await send(page, "아이디어 이름", "새 도우미");
  await expect(page.locator(".review")).toContainText(
    "직접 다듬은 목표입니다?",
  );
  await page.screenshot({ path: "test-results/conversation-review.png" });
});
test("금액 없는 항목·일부 소계는 전체 비용으로 저장하지 않는다", async ({
  page,
}) => {
  await budget(page);
  await send(page, "예상 비용", "인건비, 기자재, 소모품");
  await expect(page.getByLabel("비용 계산 확인")).toContainText(
    "금액을 확인하지 못한 항목",
  );
  await expect(
    page.getByRole("button", { name: "이 금액으로 정리할게요" }),
  ).toHaveCount(0);
  await send(page, "예상 비용", "기자재 100만원, 소모품");
  await expect(page.getByLabel("비용 계산 확인")).toContainText(
    "전체 금액은 미확정",
  );
  await expect(
    page.getByRole("textbox", { name: "가용 예산", exact: true }),
  ).toHaveCount(0);
  await send(page, "예상 비용", "기자재 100만원, 소모품 30만원");
  await click(page, "비용을 다시 적을게요");
  await send(page, "예상 비용", "기자재 90만원, 소모품 30만원");
  await expect(page.getByLabel("비용 계산 확인")).toContainText("1,200,000원");
  await click(page, "이 금액으로 정리할게요");
  await expect(
    page.getByRole("textbox", { name: "가용 예산", exact: true }),
  ).toBeVisible();
});
