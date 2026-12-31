import { toResponse, restoreEvidence } from "../src/data/evidence.js";
import { test } from "node:test";
import assert from "node:assert/strict";
import { parseCost } from "../src/data/costInput.js";
import {
  choiceValue,
  tidyAnswer,
  outsideInputScope,
} from "../src/data/conversationInput.js";
import { buildInterviewRequest } from "../src/data/interviewRequest.js";
import { hasVisibleText } from "../src/data/answerMeaning.js";

test("잘못된 숫자 구문의 일부를 금액으로 사용하지 않는다", () => {
  for (const raw of ["1e6원", "1E+6원", "1/2만원", "1⁄2만원", "1÷2만원"])
    assert.equal(parseCost(raw).status, "clarify", raw);
});
test("제로폭 문자만 있는 입력과 정상 이모지·한글을 구분한다", () => {
  for (const text of ["", " ", "\u200b\u200c\u200d", "\u0301"])
    assert.equal(hasVisibleText(text), false);
  for (const text of ["🙂", "가", "가\u200b나", "👨‍👩‍👧‍👦"])
    assert.equal(hasVisibleText(text), true);
});
test("AI 요청만 한도 내로 줄이고 확정 정보와 원문을 보존한다", () => {
  const source = Array.from({ length: 30 }, (_, i) => ({
    role: i % 2 ? "assistant" : "user",
    content: "이전 설명 ".repeat(1500).slice(0, 10000),
  }));
  const original = JSON.stringify(source);
  const context = {
    solution_summary: "가".repeat(10000),
    problem_statement: "나".repeat(10000),
    "funding.period": "6개월",
  };
  const utterance = "현재 문제 ".repeat(1500).slice(0, 9000);
  const request = buildInterviewRequest(
    "problem_statement",
    utterance,
    context,
    source,
  );
  const length =
    request.utterance.length +
    Object.values(request.context).reduce((a, v) => a + v.length, 0) +
    request.messages.reduce((a, m) => a + m.content.length, 0);
  assert.ok(length <= 76000);
  assert.equal(request.utterance, utterance);
  assert.equal(request.context["funding.period"], "6개월");
  assert.equal(request.context.solution_summary, context.solution_summary);
  assert.equal(JSON.stringify(source), original);
  assert.ok(request.messages.length <= 20);
});
test("큰 확정 맥락과 이모지도 요청 한도와 유효한 유니코드를 지킨다", () => {
  const context = Object.fromEntries(
    Array.from({ length: 30 }, (_, i) => ["known" + i, "🙂".repeat(5000)]),
  );
  const request = buildInterviewRequest("target_customer", "판매자", context, [
    { role: "user", content: "🙂".repeat(5000) },
  ]);
  const values = [
    ...Object.values(request.context),
    ...request.messages.map((m) => m.content),
  ];
  assert.ok(
    values.reduce((n, value) => n + value.length, request.utterance.length) <=
      76000,
  );
  for (const value of values) assert.equal(value.isWellFormed(), true);
});
test("비용 미산정 선택과 일반적인 모름을 구분한다", () => {
  const choices = {
    NEEDED: "지원이 필요해요",
    COVERED: "현재 예산으로 진행할 수 있어요",
    COST_NOT_ESTIMATED: "아직 필요한 비용을 계산해보지 않았어요",
  };
  assert.equal(
    choiceValue({ key: "funding_answer" }, choices.COST_NOT_ESTIMATED, choices),
    "COST_NOT_ESTIMATED",
  );
  assert.equal(
    choiceValue({ key: "funding_answer" }, "아직 모르겠어요", choices),
    null,
  );
});

test("월 비용과 일회성 비용을 계산한다", () => {
  const result = parseCost(
    "인건비 월 200만 원씩 3개월, 기자재 100만 원",
    "3개월",
  );
  assert.equal(result.status, "ready");
  assert.equal(result.total, 7000000);
  assert.equal(
    parseCost("인건비 월 200만원, 기자재 100만원", "약 3개월").total,
    7000000,
  );
  assert.equal(
    parseCost("인건비 인당 월 200만원씩 3개월 2명", "3개월").total,
    12000000,
  );
});
test("항목 누락·기간 불명·범위·외화·음수는 확정하지 않는다", () => {
  for (const raw of [
    "인건비, 기자재, 소모품",
    "인건비 월 200만원",
    "100~200만원",
    "-100만원",
    "10달러",
    "USD 100",
  ]) {
    assert.notEqual(parseCost(raw).status, "ready", raw);
  }
  const partial = parseCost("기자재 100만원, 소모품");
  assert.equal(partial.status, "missing");
  assert.equal(partial.total, 1000000);
  assert.equal(
    parseCost("인건비 월 200만원씩 6개월", "3개월").status,
    "clarify",
  );
});
test("큰 단위·소수 단위·0원·정수와 수량을 보수적으로 해석한다", () => {
  assert.equal(parseCost("총 1억 2000만원").total, 120000000);
  assert.equal(parseCost("150.5만원").total, 1505000);
  assert.equal(parseCost("연구비 100만원").total, 1000000);
  assert.equal(parseCost("0").total, 0);
  assert.equal(parseCost("1,000").total, 1000);
  assert.notEqual(parseCost("200만원 3명").status, "ready");
  assert.notEqual(parseCost("100.1원").status, "ready");
});
test("문장 정리는 사실과 불확실성을 유지한다", () => {
  assert.equal(
    tidyAnswer("뭐 다음은 그러면 시제품 개발이겠지?", "funding.step"),
    "시제품 개발",
  );
  assert.equal(tidyAnswer("한 6개월 정도?", "funding.period"), "약 6개월");
  assert.equal(tidyAnswer("약 6개월", "funding.period"), "약 6개월");
  assert.equal(
    tidyAnswer("매출은 아직 없어요", "revenue_model"),
    "매출은 아직 없어요",
  );
});
test("명확한 선택 의미만 매핑하고 다른 주제로 벗어나지 않는다", () => {
  assert.equal(
    choiceValue({ key: "mvp_answer" }, "아직 만들지 않았어요", {
      ANSWERED: "있어요",
      NONE: "아직 없어요",
      UNKNOWN: "잘 모르겠어요",
    }),
    "NONE",
  );
  assert.equal(
    choiceValue({ key: "technical_validation.blocking_next_step" }, "있어요", {
      YES: "필수 준비가 멈춰요",
      NO: "계속 진행할 수 있어요",
    }),
    null,
  );
  assert.equal(
    choiceValue({ key: "funding_answer" }, "지원은 필요 없어요", {
      COVERED: "현재 예산으로 진행할 수 있어요",
    }),
    "COVERED",
  );
  assert.ok(outsideInputScope("다른 사업 아이디어 추천해줘"));
  assert.ok(outsideInputScope("오늘 날씨 알려줘"));
  assert.ok(!outsideInputScope("날씨 정보를 알려주는 서비스"));
});

test("단위가 뒤섞이거나 합계가 섞인 비용은 임의 합산하지 않는다", () => {
  for (const raw of [
    "기자재 1백50만원",
    "인건비 2천5백만원",
    "기자재 100만원, 총 100만원",
    "총 100만원, 기자재 100만원",
    "인건비 3명 월 200만원",
  ])
    assert.notEqual(parseCost(raw, "3개월").status, "ready", raw);
  const partial = parseCost("기자재 100만원, 인건비 월 200만원");
  assert.equal(partial.status, "clarify");
  assert.equal(partial.total, 1000000);
});

test("선택 근거의 모름은 숫자 0이나 미응답으로 바뀌지 않는다", () => {
  const field = { amount: true };
  assert.deepEqual(toResponse(field, "UNKNOWN"), {
    answer_status: "UNKNOWN",
    value: null,
  });
  assert.deepEqual(toResponse(field, "0"), {
    answer_status: "ANSWERED",
    value: 0,
  });
  assert.equal(
    restoreEvidence({ answer_status: "UNKNOWN", value: null }, field),
    "UNKNOWN",
  );
});

test("짧은 동의어도 선택지의 의미에 맞게 처리한다", () => {
  const mvp = { ANSWERED: "있어요", NONE: "아직 없어요" };
  assert.equal(
    choiceValue({ key: "funding_answer" }, "ㅇㅇ", {
      NEEDED: "지원이 필요해요",
      COVERED: "현재 예산으로 진행할 수 있어요",
    }),
    "NEEDED",
  );
  assert.equal(
    choiceValue({ key: "funding_answer" }, "ㄴㄴ", {
      NEEDED: "지원이 필요해요",
      COVERED: "현재 예산으로 진행할 수 있어요",
    }),
    "COVERED",
  );
  for (const text of ["있음", "있어", "있어요", "ㅇㅇ", "응", "네"])
    assert.equal(
      choiceValue({ key: "mvp_answer" }, text, mvp),
      "ANSWERED",
      text,
    );
  for (const text of ["없음", "없어", "없어요", "ㄴㄴ", "아뇨"])
    assert.equal(choiceValue({ key: "mvp_answer" }, text, mvp), "NONE", text);
  for (const text of ["있음", "ㅇㅇ"])
    assert.equal(
      choiceValue({ key: "target_customer" }, text, {
        YES: "있어요",
        NO: "떠오르는 사람이 없어요",
      }),
      "YES",
      text,
    );
  assert.equal(
    choiceValue({ key: "technical_validation.blocking_next_step" }, "있음", {
      YES: "멈춰요",
      NO: "계속 가능해요",
    }),
    null,
  );
});

test("비용 원문 표현이 달라도 금액과 기존 기간을 계산한다", () => {
  for (const raw of ["500000", "50만원", "인건비 50만원"]) {
    assert.equal(parseCost(raw, "6개월").status, "ready");
    assert.equal(parseCost(raw, "6개월").total, 500000);
  }
  assert.equal(parseCost("인건비 월 50만원", "6개월").total, 3000000);
});
test("작성 예시는 사용자가 확인한 맥락을 재사용한다", async () => {
  const { contextualExample } =
    await import("../src/data/interviewExamples.js");
  const draft = {
    solution_summary: "테스트하기 귀찮은 개발자를 위한 시스템",
    target_customer: "테스트 작성이 번거로운 개발자",
    "funding.purpose": "서버 임대",
    "funding.period": "6개월",
  };
  assert.match(contextualExample({ key: "target_customer" }, draft), /개발자/);
  assert.match(
    contextualExample({ key: "problem_statement" }, draft),
    /개발자/,
  );
  assert.match(
    contextualExample({ key: "funding.expected_cost" }, draft),
    /서버 임대.*6개월/,
  );
  assert.equal(
    contextualExample({ key: "title" }, draft, "테스트 도우미"),
    "테스트 도우미",
  );
  assert.doesNotMatch(
    contextualExample({ key: "revenue_model" }, draft),
    /쇼핑몰|판매자/,
  );
});

test("연결·시간초과·AI 형식·화면 반영 오류를 같은 연결 문제로 안내하지 않는다", async () => {
  const { interviewFailureMessage: message } =
    await import("../src/data/interviewFeedback.js");
  assert.match(message({ request: {} }), /서버에 연결/);
  assert.match(message({ code: "ECONNABORTED", request: {} }), /기다리는 시간/);
  assert.match(
    message({
      response: {
        status: 503,
        data: { error: { reason: "INVALID_RESPONSE" } },
      },
    }),
    /답변 형식/,
  );
  assert.doesNotMatch(message({ response: { status: 503 } }), /연결/);
  assert.match(message({ response: { status: 400 } }), /전달하는 과정/);
  assert.match(message(new TypeError("Cannot read properties")), /화면에 반영/);
});

test("명시적 없음은 모름·보류·0원과 구분하고 짧은 거절을 같은 의미로 받는다", async () => {
  const { isExplicitAbsence, ABSENT } =
    await import("../src/data/answerMeaning.js");
  const { registrationPayload } = await import("../src/data/interview.js");
  for (const text of [
    "없음",
    "없어 그런거",
    "그런 건 없어요",
    "그런거 없어",
    "없어, 그런 거",
  ])
    assert.equal(isExplicitAbsence(text), true, text);
  for (const text of [
    "모르겠어요",
    "없어도 되나요?",
    "없으면 어떡해요",
    "아직 생각 안 해봤어요",
    "있을 수도 없을 수도 있어요",
  ])
    assert.equal(isExplicitAbsence(text), false, text);
  assert.deepEqual(toResponse({ amount: true }, ABSENT), {
    answer_status: "NONE",
    value: null,
  });
  assert.equal(
    restoreEvidence({ answer_status: "NONE", value: null }, {}),
    ABSENT,
  );
  assert.equal(
    restoreEvidence({ answer_status: "ANSWERED", value: "없음" }, {}),
    ABSENT,
  );
  assert.equal(
    registrationPayload({ revenue_model: ABSENT }).revenue_model,
    null,
  );
  assert.equal(
    choiceValue({ key: "mvp_answer" }, "없어 그런거", {
      ANSWERED: "있어요",
      NONE: "아직 없어요",
    }),
    "NONE",
  );
});

test("없는 준비 계획·비용 용도에는 종속 질문을 붙이지 않고 다른 사실은 분리한다", async () => {
  const { evidenceFields } = await import("../src/data/evidence.js");
  const shown = (draft, key) => {
    const field = evidenceFields.find((f) => f.key === key);
    return !field.when || field.when(draft);
  };
  const draft = {
    funding_answer: "COVERED",
    "funding.step": "NONE",
    revenue_model: "NONE",
  };
  for (const key of [
    "funding.period",
    "funding.purpose",
    "funding.expected_cost",
    "funding.available_budget",
  ])
    assert.equal(shown(draft, key), false, key);
  assert.equal(shown(draft, "market_validation.price_is_core"), false);
  assert.equal(shown(draft, "technical_validation.tested"), true);
  draft["funding.step"] = "시제품";
  draft["funding.purpose"] = "NONE";
  assert.equal(shown(draft, "funding.expected_cost"), false);
  draft["funding.purpose"] = "서버";
  draft["funding.expected_cost"] = "100000";
  draft["funding.available_budget"] = "NONE";
  assert.equal(shown(draft, "funding.blocking_next_step"), true);
});

test("대화 문단을 나누되 금액과 기존 줄바꿈의 내용을 보존한다", async () => {
  const { chatParagraphs } = await import("../src/data/answerMeaning.js");
  assert.deepEqual(
    chatParagraphs(
      "예산은 없다고 답했어요. 다음 준비는 계속 가능한가요?\n\n예: 월 10.5만원",
    ),
    [
      "예산은 없다고 답했어요.",
      "다음 준비는 계속 가능한가요?",
      "예: 월 10.5만원",
    ],
  );
});
