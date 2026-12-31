import { highlightParts, renderHighlightedHtml } from "../src/report/highlight.js";
import test from "node:test";
import assert from "node:assert/strict";
import { reportModel } from "../src/report/model.js";

test("P07 보류 점수와 실제 0점, 과거 결과를 구분한다", () => {
  const m = reportModel({
    overall_score: null,
    score_breakdown: { market: 0 },
    result_is_current: false,
  });
  assert.equal(m.scores[0].value, 0);
  assert.equal(m.scores[1].value, null);
  assert.equal(m.total, "종합점수 보류");
  assert.ok(m.flags.length);
  assert.equal(m.profile.arcs.length, 0);
  assert.equal(reportModel({ overall_score: 0 }).total, "종합점수 0점");
});
test("P07 리스크 분포에서 확인 필요와 공백 없음은 다른 항목이다", () => {
  const risk_assessments = [
    ...["HIGH", "MEDIUM", "MEDIUM", "LOW"].map((severity) => ({
      status: "CONFIRMED_GAP",
      severity,
    })),
    { status: "NO_GAP_FOUND" },
    { status: "NEEDS_REVIEW" },
  ];
  const m = reportModel({ risk_assessments, result_available: true });
  assert.deepEqual(
    m.profile.legend.map((g) => [g.key, g.count]),
    [
      ["HIGH", 1],
      ["MEDIUM", 2],
      ["LOW", 1],
      ["NO_GAP_FOUND", 1],
      ["REVIEW", 1],
    ],
  );
  assert.equal(m.profile.arcs.length, 6);
  assert.equal(
    reportModel({ risk_assessments, result_available: false }).risks.length,
    0,
  );
});
test("P07 기업 미발견 안내와 공고 순위를 보존하고 일정은 과제 키로 연결한다", () => {
  const r = {
    result_available: true,
    track_a_handoff: {
      company_search_summary: { scored_count: 1091, eligible_count: 0 },
    },
    program_recommendations: [
      { support_program_id: 7 },
      { support_program_id: 4 },
    ],
    recommendations: [
      { task_key: "p", support_program_id: 7 },
      { task_key: "x" },
    ],
    roadmap_summary: [{ task_key: "x", phase: "3개월" }],
  };
  const m = reportModel(r);
  assert.match(m.caveat, /1,091/);
  assert.match(m.priority, /자격/);
  assert.deepEqual(
    m.programs.map((p) => p.support_program_id),
    [7, 4],
  );
  assert.deepEqual(
    m.tasks.map((t) => t.phase),
    ["일정 미정", "3개월"],
  );
  assert.deepEqual(
    m.coreTasks.map((t) => t.task_key),
    ["x"],
  );
  assert.equal(m.programTaskCount, 1);
  assert.equal(reportModel({}).caveat, "");
});

test("기계적인 정책 문구를 창업자 친화 문구로 바꿔 표시한다", () => {
  const m = reportModel({
    result_available: true,
    risk_assessments: [
      {
        risk_type: "TECH_VALIDATION_GAP",
        status: "NEEDS_REVIEW",
        evidence_fact: "시험 여부만으로 검증 완료나 심각도 완화를 판단하지 않아요.",
      },
      {
        risk_type: "MARKET_VALIDATION_GAP",
        status: "NEEDS_REVIEW",
        evidence_fact: "반응이 좋았다는 설명만으로 충분한 고객 검증이라고 판단하지 않아요.",
      },
    ],
  });
  assert.doesNotMatch(m.risks[0].display_fact, /심각도 완화/);
  assert.match(m.risks[0].display_fact, /실제 사용 환경/);
  assert.doesNotMatch(m.risks[1].display_fact, /충분한 고객 검증이라고 판단하지/);
  assert.match(m.risks[1].display_fact, /실제 결제/);
});

import { readFileSync } from "node:fs";
import pdf from "pdfmake/build/pdfmake.js";
import { reportDefinition } from "../src/report/layout.js";
import { buildPdfSheets, PDF_STYLES } from "../src/report/pdfHtml.js";
import { programCopy } from "../src/report/reading.js";
import { splitHeadlineTwoLines } from "../src/report/versionReview.js";

const fixture = {
  idea_title: "동네 카페 마감 할인 서비스",
  created_at: "2026-12-21T00:00:00Z",
  version_no: 2,
  result_available: true,
  overall_score: 83,
  score_breakdown: {
    market: 75,
    differentiation: 100,
    tech_readiness: 75,
    business_model: 100,
    execution_readiness: 62.5,
  },
  trend_snapshot: {
    series: [
      { period: "10월", ratio: 100 },
      { period: "11월", ratio: 0 },
      { period: "12월", ratio: 45 },
    ],
  },
  risk_assessments: [
    {
      risk_type: "FUNDING_GAP",
      status: "CONFIRMED_GAP",
      severity: "HIGH",
      metrics: { shortfall_krw: 12000000 },
    },
    { risk_type: "COMPETITION_OVERLAP", status: "NO_GAP_FOUND" },
    { risk_type: "TECH_DIFF_REVIEW", status: "NO_GAP_FOUND" },
  ],
  program_recommendations: [
    {
      title: "시장 검증",
      source_url: "https://example.org/1",
      matched_topics: ["마감 할인"],
    },
    { title: "창업 지원", source_url: "javascript:alert(1)" },
  ],
  patent_review_summary: {
    search_unique_count: 10,
    reviewed_unique_count: 10,
    related_unique_count: 2,
  },
};
const asset = (name) =>
  readFileSync(new URL("../src/report/" + name, import.meta.url));
const definition = (r) =>
  reportDefinition(r, reportModel(r), asset("f3.svg").toString());
const personalized = {
  ...fixture,
  executive_summary:
    "카페 마감 시간에 맞춰 예약한 고객이 실제로 방문하는지 확인하세요.",
  market_tech_analysis: { ai04_status: "ok" },
  recommendations: [
    {
      task_key: "a",
      title: "수령 과정 점검",
      priority_rank: 1,
      completion_conditions: ["예약 기록과 수령 내역 대조"],
    },
  ],
  roadmap_summary: [
    {
      task_key: "a",
      phase: "1개월",
      ai_suggestion: {
        method: "마감 직전 남은 메뉴를 단골 고객에게 소개해 보세요.",
        observe: "예약 뒤 수령하지 않은 이유를 기록하세요.",
      },
    },
  ],
};
test("요약 출처와 과제별 제안을 분리하고 비교 자료의 한계를 알린다", () => {
  const m = reportModel(personalized);
  assert.equal(m.next, "권장 행동 · 마감 직전 남은 메뉴를 단골 고객에게 소개해 보세요.");
  assert.match(m.conclusion, /직접 비교할 기업이 없어/);
  assert.match(m.firstCriteria, /수령 내역/);
  assert.match(
    JSON.stringify(definition(personalized).content),
    /수령하지 않은 이유/,
  );
  for (const [status, label] of [
    ["ok", "분석 요약"],
    ["fallback", "기본 요약"],
    [undefined, "저장된 요약"],
  ]) {
    const r = {
      ...personalized,
      is_fallback: true,
      market_tech_analysis: { ai04_status: status },
      roadmap_summary: [],
    };
    const content = JSON.stringify(definition(r).content);
    assert.doesNotMatch(content, /AI (제안|분석)/i);
    assert.ok(content.includes(label));
    assert.equal(content.includes('"text":"분석 요약"'), status === "ok");
    assert.doesNotMatch(content, /수령하지 않은 이유/);
  }
  assert.match(
    reportModel({ trend_snapshot: { series: [{ ratio: 0 }] } }).market,
    /모두 0/,
  );
});
test("보류된 근거와 추천 이유는 저장된 결과에서만 읽는다", () => {
  const r = {
    ...fixture,
    overall_score: null,
    score_breakdown: { ...fixture.score_breakdown, differentiation: null },
    patent_review_summary: {
      ...fixture.patent_review_summary,
      reviewed_unique_count: 9,
    },
  };
  const m = reportModel(r);
  assert.match(m.reason, /차별성/);
  assert.match(m.reason, /1건/);
  const multiMissing = reportModel({
    ...r,
    evaluation_rationale: [
      {
        criterion: "differentiation",
        missing_evidence: ["고객 문제", "접근 경로", "고객 문제"],
      },
    ],
  });
  assert.match(multiMissing.reason, /추가 확인 · 고객 문제 · 접근 경로/);
  assert.equal(multiMissing.reason.split("고객 문제").length - 1, 1);
  assert.equal(m.calculation, null);
  assert.match(programCopy(m.programs[0]).reason, /마감 할인/);
  assert.match(reportModel({}).program, /확인할 수 없/);
  assert.match(
    reportModel({
      result_available: true,
      program_discovery_summary: { checked_count: 7, recommended_count: 0 },
    }).program,
    /7건/,
  );
  assert.doesNotMatch(reportModel({}).patent, /0건/);
});
test("직접 비교와 채점에서 제외한 참고 사례를 PDF에서 구분한다", () => {
  const r = {
    ...fixture,
    track_a_handoff: {
      company_search_summary: { scored_count: 1091, eligible_count: 0 },
      similar_companies: [],
    },
    market_tech_analysis: {
      related_examples: [
        {
          company_id: 1,
          name: "주문 예시",
          reason: "주문 방식을 살펴보세요.",
          source_url: "https://example.org/menu",
        },
      ],
    },
  };
  const m = reportModel(r);
  assert.equal(m.companies.length, 0);
  assert.equal(m.examples.length, 1);
  const content = JSON.stringify(definition(r).content);
  assert.match(content, /참고할 만한 사례/);
  assert.match(content, /주문 예시/);
  assert.equal(m.total, reportModel(fixture).total);
  r.track_a_handoff.similar_companies.push({
    company_id: 2,
    name: "직접 비교",
  });
  r.track_a_handoff.company_search_summary.eligible_count = 1;
  assert.match(reportModel(r).sampleNote, /1곳/);
  assert.equal(reportModel(r).examples.length, 0);
});
test("PDF 소제목과 짧은 출처명은 중간에서 나누지 않는다", () => {
  const doc = definition({
    ...fixture,
    data_sources_used: ["KIPRIS Plus", "K-Startup"],
  });
  const i = doc.content.findIndex(
    (item) => item.text === "자료 출처와 조사 범위",
  );
  assert.equal(doc.content[i].noWrap, true);
  const names = doc.content[i + 1].text;
  assert.equal(names.length, 2);
  assert.ok(names.every((part) => part.noWrap));
  assert.ok(names[1].text.endsWith("K-Startup"));
});
test("공통 표지+6장 템플릿의 순서와 한글 PDF 생성, 긴 자료의 자동 분할", async () => {
  const m = reportModel(fixture);
  assert.match(m.calculation, /82.5/);
  assert.equal(m.findings.length, 3);
  assert.match(m.findings[0].text, /12,000,000/);
  assert.ok(m.positioning.archetype);
  assert.equal(m.fidelity.parts.length, 5);
  assert.doesNotMatch(m.friendlyScores[3].friendlyProof, /가격이 핵심 가정인가요/);
  const doc = definition(fixture);
  assert.equal(doc.content.filter((x) => x.pageBreak === "before").length, 6);
  assert.equal(doc.footer(1, 7), null);
  const [coverHtml] = buildPdfSheets(fixture, m, asset("f3.svg").toString("utf8"));
  assert.ok(!coverHtml.includes("Samsung SW·AI Academy for Youth"));
  assert.match(coverHtml, /class="cover-art"[^>]*>.*<path d="M/);
  const serialized = JSON.stringify(doc.content);
  assert.ok(!serialized.includes("Samsung SW·AI Academy for Youth"));
  assert.match(serialized, /<path d=\\"M/);
  assert.equal(serialized, JSON.stringify(definition(fixture).content));
  assert.ok(serialized.includes("https://example.org/1"));
  assert.ok(!serialized.includes("javascript:"));
  let last = -1;
  for (const title of [
    "창업전략가이드",
    "사용자 답변 성실도",
    "02 / 시장과 고객",
    "03 / 경쟁 환경과 선행 특허",
    "04 / 리스크와 실행 계획",
    "05 / 추천 지원사업",
    "평가 방법과 자료 출처",
  ]) {
    const i = serialized.indexOf(title);
    assert.ok(i > last, title);
    last = i;
  }
  pdf.addVirtualFileSystem(
    Object.fromEntries(
      ["Regular", "Bold"].map((n) => [
        n + ".ttf",
        asset("NanumGothic-" + n + ".ttf").toString("base64"),
      ]),
    ),
  );
  pdf.setFonts({ Nanum: { normal: "Regular.ttf", bold: "Bold.ttf" } });
  async function pages(r) {
    const buf = await pdf.createPdf(definition(r)).getBuffer();
    const raw = buf.toString("latin1");
    assert.ok(raw.startsWith("%PDF-") && raw.trimEnd().endsWith("%%EOF"));
    assert.match(raw, /Nanum/);
    return raw.match(/\/Type\s*\/Page\b/g).length;
  }
  assert.equal(await pages(fixture), 7);
  assert.equal(await pages(personalized), 7);
  assert.equal(await pages({}), 7);
  assert.ok(
    (await pages({
      ...fixture,
      track_a_handoff: {
        idea: { solution_summary: "한글 장문 입력 ".repeat(1050) },
      },
    })) > 7,
  );
});

test("한영 혼합 설명은 원본을 보존하고 보고서에는 한국어 발췌를 표시한다", () => {
  const idea = {
    solution_summary:
      "AI-native customer support platform for e-commerce companies. 쇼핑몰 AI 상담입니다. Support teams manage and resolve customer support tickets across chat and email.",
    problem_statement:
      "응답이 늦습니다. Customer support teams need to manage and resolve customer support tickets without switching between tools.",
    core_technology:
      "주문별 상담 이력 통합. AI customer support ticket management.",
  };
  const r = { ...fixture, track_a_handoff: { idea } };
  const m = reportModel(r);
  assert.equal(m.displayIdea.solution_summary, "쇼핑몰 AI 상담입니다.");
  assert.equal(m.displayIdea.problem_statement, "응답이 늦습니다.");
  assert.equal(m.displayIdea.core_technology, "주문별 상담 이력 통합.");
  assert.equal(m.hasExtract, true);
  assert.match(m.idea.solution_summary, /AI-native/);
  const def = definition(r);
  assert.doesNotMatch(
    JSON.stringify([def.header(), def.content]),
    /READINESS|KEY FINDINGS|RISK PROFILE|MARKET VALIDATION|COMPETITIVE LANDSCAPE|ACTION PLAN|SUPPORT PROGRAMS|METHOD & SOURCES|customer support/i,
  );
  for (const value of [
    "AI customer support ticket management.",
    "쇼핑몰 주문 연동. API v2.0. Support starts in 30 days.",
    "AI와 SaaS를 활용합니다.",
  ]) {
    assert.equal(
      reportModel({ track_a_handoff: { idea: { solution_summary: value } } })
        .displayIdea.solution_summary,
      value,
    );
  }
});

const versionReviewFixture = {
  ...fixture,
  version_no: 2,
  overall_score: 64,
  version_review: {
    prev_version_no: 1,
    curr_version_no: 2,
    prev_report_id: 10,
    headline: "시제품과 기술 검증을 보완해 종합점수가 55점에서 64점이 됐습니다.",
    subcopy:
      "v1과 v2가 모두 평가를 마친 결과입니다. 두 보고서의 영역별 점수를 비교하면 어떤 변화가 종합점수에 반영됐는지 알 수 있습니다.",
    overall: {
      prev_score: 55,
      curr_score: 64,
      score_delta: 9,
      weighted_delta: 8.75,
      status: "UP",
    },
    scores: [
      { key: "market", label: "시장성", weight: 25, prev: 50, curr: 50, delta: 0, weighted_delta: 0, status: "SAME" },
      { key: "differentiation", label: "차별성", weight: 25, prev: 50, curr: 50, delta: 0, weighted_delta: 0, status: "SAME" },
      { key: "tech_readiness", label: "기술 준비도", weight: 15, prev: 50, curr: 75, delta: 25, weighted_delta: 3.75, status: "UP" },
      { key: "business_model", label: "사업모델 구체성", weight: 15, prev: 50, curr: 50, delta: 0, weighted_delta: 0, status: "SAME" },
      { key: "execution_readiness", label: "실행 준비도", weight: 20, prev: 75, curr: 100, delta: 25, weighted_delta: 5, status: "UP" },
    ],
    contributions: [
      { key: "tech_readiness", label: "기술 준비도", weight: 15, prev: 50, curr: 75, delta: 25, weighted_delta: 3.75, status: "UP" },
      { key: "execution_readiness", label: "실행 준비도", weight: 20, prev: 75, curr: 100, delta: 25, weighted_delta: 5, status: "UP" },
    ],
    other_changed_count: 0,
    input_changes: [
      { key: "has_mvp", label: "시제품", before: "미보유", after: "시제품 보유", changed: true },
      { key: "technical_validation", label: "기술 검증", before: "필수 시험 필요", after: "기본 시험 완료, 제한적 점검만 남음", changed: true },
      { key: "price_validation", label: "가격 반응", before: "미검증", after: "미검증", changed: false },
    ],
    unchanged_note: {
      title: "아직 바뀌지 않은 부분",
      body: "가격 반응을 확인하지 않아 시장성과 사업모델 구체성 영역은 각각 50점으로 유지됐습니다. 다음 버전에는 가격을 제시한 상황과 고객 답변을 남기세요.",
    },
  },
};

test("버전 변화 리뷰는 v1에서 생략하고 v2 이상에서 05장 뒤·평가 방법 앞에 8쪽으로 삽입한다", async () => {
  const m1 = reportModel({ ...fixture, version_no: 1 });
  assert.equal(m1.versionReview, null);
  const v1Sheets = buildPdfSheets({ ...fixture, version_no: 1 }, m1, asset("f3.svg").toString("utf8"));
  assert.equal(v1Sheets.length, 7);
  assert.match(v1Sheets[6], /06 \/ 06/);
  assert.doesNotMatch(v1Sheets.join("\n"), /버전 변화 리뷰/);

  const m2 = reportModel(versionReviewFixture);
  assert.ok(m2.versionReview);
  const v2Sheets = buildPdfSheets(versionReviewFixture, m2, asset("f3.svg").toString("utf8"));
  assert.equal(v2Sheets.length, 8);
  assert.match(v2Sheets[5], /추천 지원사업/);
  assert.match(v2Sheets[6], /버전 변화 리뷰/);
  assert.match(v2Sheets[6], /v1 → v2/);
  assert.doesNotMatch(v2Sheets[6], /version review/i);
  assert.match(v2Sheets[6], /\+3\.75/);
  assert.match(v2Sheets[6], /\+5\.00/);
  assert.match(v2Sheets[6], /\+8\.75/);
  assert.match(v2Sheets[6], /\+9점/);
  assert.match(v2Sheets[6], /<circle /);
  assert.match(v2Sheets[6], /시제품 보유/);
  assert.match(v2Sheets[6], /아직 바뀌지 않은 부분/);
  assert.match(v2Sheets[6], /06 \/ 07/);
  assert.match(v2Sheets[7], /평가 방법과 자료 출처/);
  assert.match(v2Sheets[7], /07 \/ 07/);

  const doc = definition(versionReviewFixture);
  assert.equal(doc.content.filter((x) => x.pageBreak === "before").length, 7);
  const buf = await pdf.createPdf(doc).getBuffer();
  const raw = buf.toString("latin1");
  assert.equal(raw.match(/\/Type\s*\/Page\b/g).length, 8);
});

test("버전 변화 리뷰에서 보류(null) 점수는 0점으로 그리지 않고 보류로 표시한다", () => {
  const pendingFixture = {
    ...versionReviewFixture,
    version_no: 3,
    overall_score: null,
    version_review: {
      ...versionReviewFixture.version_review,
      prev_version_no: 2,
      curr_version_no: 3,
      overall: { prev_score: null, curr_score: null, score_delta: null, weighted_delta: null, status: "STILL_PENDING" },
      scores: [
        { key: "market", label: "시장성", weight: 25, prev: null, curr: null, delta: null, weighted_delta: null, status: "STILL_PENDING" },
        { key: "differentiation", label: "차별성", weight: 25, prev: 50, curr: 50, delta: 0, weighted_delta: 0, status: "SAME" },
        { key: "tech_readiness", label: "기술 준비도", weight: 15, prev: null, curr: 75, delta: null, weighted_delta: null, status: "NEWLY_SCORED" },
        { key: "business_model", label: "사업모델 구체성", weight: 15, prev: 50, curr: 50, delta: 0, weighted_delta: 0, status: "SAME" },
        { key: "execution_readiness", label: "실행 준비도", weight: 20, prev: 75, curr: 75, delta: 0, weighted_delta: 0, status: "SAME" },
      ],
      contributions: [
        { key: "tech_readiness", label: "기술 준비도", weight: 15, prev: null, curr: 75, delta: null, weighted_delta: 11.25, status: "NEWLY_SCORED", newly_scored: true },
      ],
    },
  };
  const m = reportModel(pendingFixture);
  const sheets = buildPdfSheets(pendingFixture, m, asset("f3.svg").toString("utf8"));
  assert.match(sheets[6], /v2 → v3/);
  assert.match(sheets[6], /보류 유지/);
  assert.match(sheets[6], /보류→75/);
  assert.match(sheets[6], /75점 산출 × 15%/);
  assert.match(sheets[6], /stroke-dasharray="3 4"/);
});

test("3개 버전 누적 리뷰(v1→v2→v3)는 멀티 범례·3개 입력 열·직전 대비 증감을 표시한다", async () => {
  const v3Fixture = {
    ...versionReviewFixture,
    version_no: 3,
    overall_score: 73,
    version_review: {
      max_visible: 4,
      total_version_count: 3,
      omitted_count: 0,
      omitted_version_nos: [],
      versions: [{ version_no: 1 }, { version_no: 2 }, { version_no: 3 }],
      prev_version_no: 1,
      immediate_prev_version_no: 2,
      curr_version_no: 3,
      headline: "v1에서 v3까지 시제품과 가격 반응을 보완해 종합점수가 50점에서 73점이 됐습니다.",
      subcopy: "v1 → v2 → v3 누적 변화를 한눈에 비교했습니다.",
      overall: {
        prev_score: 50,
        curr_score: 73,
        score_delta: 23,
        weighted_delta: 22.5,
        immediate_prev_score: 59,
        immediate_score_delta: 14,
        status: "UP",
      },
      scores: [
        {
          key: "market",
          label: "시장성",
          weight: 25,
          points: [{ version_no: 1, score: 50 }, { version_no: 2, score: 50 }, { version_no: 3, score: 75 }],
          prev: 50, curr: 75, delta: 25, weighted_delta: 6.25, status: "UP",
        },
        {
          key: "differentiation",
          label: "차별성",
          weight: 25,
          points: [{ version_no: 1, score: 50 }, { version_no: 2, score: 50 }, { version_no: 3, score: 50 }],
          prev: 50, curr: 50, delta: 0, weighted_delta: 0, status: "SAME",
        },
        {
          key: "tech_readiness",
          label: "기술 준비도",
          weight: 15,
          points: [{ version_no: 1, score: 50 }, { version_no: 2, score: 75 }, { version_no: 3, score: 75 }],
          prev: 50, curr: 75, delta: 25, weighted_delta: 3.75, status: "UP",
        },
        {
          key: "business_model",
          label: "사업모델 구체성",
          weight: 15,
          points: [{ version_no: 1, score: 50 }, { version_no: 2, score: 50 }, { version_no: 3, score: 100 }],
          prev: 50, curr: 100, delta: 50, weighted_delta: 7.5, status: "UP",
        },
        {
          key: "execution_readiness",
          label: "실행 준비도",
          weight: 20,
          points: [{ version_no: 1, score: 50 }, { version_no: 2, score: 75 }, { version_no: 3, score: 75 }],
          prev: 50, curr: 75, delta: 25, weighted_delta: 5, status: "UP",
        },
      ],
      contributions: [
        { key: "business_model", label: "사업모델 구체성", weight: 15, delta: 50, weighted_delta: 7.5, status: "UP" },
        { key: "market", label: "시장성", weight: 25, delta: 25, weighted_delta: 6.25, status: "UP" },
      ],
      other_changed_count: 2,
      input_changes: [
        { key: "has_mvp", label: "시제품", values: ["미보유", "시제품 보유", "시제품 보유"], before: "미보유", after: "시제품 보유", changed: true },
        { key: "price_validation", label: "가격 반응", values: ["미검증", "미검증", "가격 검증 완료"], before: "미검증", after: "가격 검증 완료", changed: true },
      ],
      unchanged_note: { title: "아직 바뀌지 않은 부분", body: "차별성 영역은 50점으로 유지됐습니다." },
    },
  };
  const m = reportModel(v3Fixture);
  const sheets = buildPdfSheets(v3Fixture, m, asset("f3.svg").toString("utf8"));
  assert.equal(sheets.length, 8);
  assert.match(sheets[6], /v1 → v2 → v3/);
  assert.match(sheets[6], /누적 가중합 변화/);
  assert.match(sheets[6], /직전 v2 대비 \+14점/);
  assert.match(sheets[6], /외 2개 영역 포함/);
  assert.match(sheets[6], /<\/span>v1<\/th>/);
  assert.match(sheets[6], /<\/span>v2<\/th>/);
  assert.match(sheets[6], /<\/span>v3<\/th>/);

  const buf = await pdf.createPdf(definition(v3Fixture)).getBuffer();
  assert.equal(buf.toString("latin1").match(/\/Type\s*\/Page\b/g).length, 8);
});

test("5개 이상 버전이면 앞부분을 생략하고 최근 4개 버전(v2→v3→v4→v5)만 표시한다", async () => {
  const v5Fixture = {
    ...versionReviewFixture,
    version_no: 5,
    overall_score: 78,
    version_review: {
      max_visible: 4,
      total_version_count: 5,
      omitted_count: 1,
      omitted_version_nos: [1],
      versions: [{ version_no: 2 }, { version_no: 3 }, { version_no: 4 }, { version_no: 5 }],
      prev_version_no: 2,
      immediate_prev_version_no: 4,
      curr_version_no: 5,
      headline: "v2에서 v5까지 종합점수가 54점에서 78점이 됐습니다.",
      subcopy: "앞 1개 버전(v1)을 생략하고 최근 4개 버전(v2 → v3 → v4 → v5)의 누적 변화를 비교했습니다.",
      overall: {
        prev_score: 54,
        curr_score: 78,
        score_delta: 24,
        weighted_delta: 23.75,
        immediate_prev_score: 68,
        immediate_score_delta: 10,
        status: "UP",
      },
      scores: [
        {
          key: "market",
          label: "시장성",
          weight: 25,
          points: [
            { version_no: 2, score: 50 },
            { version_no: 3, score: 75 },
            { version_no: 4, score: 75 },
            { version_no: 5, score: 75 },
          ],
          prev: 50, curr: 75, delta: 25, weighted_delta: 6.25, status: "UP",
        },
        {
          key: "differentiation",
          label: "차별성",
          weight: 25,
          points: [
            { version_no: 2, score: 50 },
            { version_no: 3, score: 50 },
            { version_no: 4, score: 50 },
            { version_no: 5, score: 50 },
          ],
          prev: 50, curr: 50, delta: 0, weighted_delta: 0, status: "SAME",
        },
        {
          key: "tech_readiness",
          label: "기술 준비도",
          weight: 15,
          points: [
            { version_no: 2, score: 75 },
            { version_no: 3, score: 75 },
            { version_no: 4, score: 75 },
            { version_no: 5, score: 75 },
          ],
          prev: 75, curr: 75, delta: 0, weighted_delta: 0, status: "SAME",
        },
        {
          key: "business_model",
          label: "사업모델 구체성",
          weight: 15,
          points: [
            { version_no: 2, score: 50 },
            { version_no: 3, score: 50 },
            { version_no: 4, score: 100 },
            { version_no: 5, score: 100 },
          ],
          prev: 50, curr: 100, delta: 50, weighted_delta: 7.5, status: "UP",
        },
        {
          key: "execution_readiness",
          label: "실행 준비도",
          weight: 20,
          points: [
            { version_no: 2, score: 50 },
            { version_no: 3, score: 50 },
            { version_no: 4, score: 50 },
            { version_no: 5, score: 100 },
          ],
          prev: 50, curr: 100, delta: 50, weighted_delta: 10, status: "UP",
        },
      ],
      contributions: [
        { key: "execution_readiness", label: "실행 준비도", weight: 20, delta: 50, weighted_delta: 10, status: "UP" },
        { key: "business_model", label: "사업모델 구체성", weight: 15, delta: 50, weighted_delta: 7.5, status: "UP" },
      ],
      other_changed_count: 1,
      input_changes: [
        { key: "has_mvp", label: "시제품", values: ["미보유", "미보유", "미보유", "시제품 보유"], before: "미보유", after: "시제품 보유", changed: true },
      ],
      unchanged_note: { title: "아직 바뀌지 않은 부분", body: "차별성 영역은 50점으로 유지됐습니다." },
    },
  };
  const m = reportModel(v5Fixture);
  const sheets = buildPdfSheets(v5Fixture, m, asset("f3.svg").toString("utf8"));
  assert.equal(sheets.length, 8);
  assert.match(sheets[6], /앞 1개 버전\(v1\) 생략/);
  assert.match(sheets[6], /v2 → v3 → v4 → v5/);
  assert.doesNotMatch(sheets[6], /<\/span>v1<\/th>/);
  assert.match(sheets[6], /<\/span>v2<\/th>/);
  assert.match(sheets[6], /<\/span>v5<\/th>/);

  const buf = await pdf.createPdf(definition(v5Fixture)).getBuffer();
  assert.equal(buf.toString("latin1").match(/\/Type\s*\/Page\b/g).length, 8);
});

test("버전 변화 리뷰 긴 제목은 어절 단위로 균형 있게 2줄로 나눈다", () => {
  assert.deepEqual(splitHeadlineTwoLines("짧은 제목입니다."), ["짧은 제목입니다."]);
  const lines2 = splitHeadlineTwoLines(
    "시제품과 기술 검증을 보완해 종합점수가 55점에서 64점이 됐습니다.",
  );
  assert.equal(lines2.length, 2);
  assert.equal(lines2[0], "시제품과 기술 검증을 보완해");
  assert.equal(lines2[1], "종합점수가 55점에서 64점이 됐습니다.");
  const lines5 = splitHeadlineTwoLines(
    "v2에서 v5까지 시제품과 고객 검증을 보완해 종합점수가 54점에서 78점이 됐습니다.",
  );
  assert.equal(lines5.length, 2);
  assert.equal(lines5[0], "v2에서 v5까지 시제품과 고객 검증을 보완해");
  assert.equal(lines5[1], "종합점수가 54점에서 78점이 됐습니다.");
  const commaLines = splitHeadlineTwoLines("사업모델은 갖춰졌지만, 차별성 보완이 먼저입니다.");
  assert.deepEqual(commaLines, ["사업모델은 갖춰졌지만,", "차별성 보완이 먼저입니다."]);
});

test("각 장은 한글 상단 라벨과 두괄식 구어체 헤드라인을 생성한다", () => {
  const m = reportModel(fixture);
  assert.ok(m.pageHeadlines.overview.length > 5);
  assert.ok(m.pageHeadlines.market.length > 5);
  assert.ok(m.pageHeadlines.landscape.length > 5);
  assert.ok(m.pageHeadlines.risks.length > 5);
  assert.ok(m.pageHeadlines.programs.length > 5);
  assert.ok(m.pageHeadlines.method.length > 5);
  assert.match(m.pageHeadlines.method, /격차|보류|만점/);
  const sheets = buildPdfSheets(fixture, m, asset("f3.svg").toString("utf8"));
  assert.doesNotMatch(sheets.slice(1).join("\n"), /chapter 0|version review|appendix/i);
  assert.match(sheets[1], /01<\/strong> &nbsp;\/&nbsp; 종합 요약/);
  assert.match(sheets[6], /06<\/strong> &nbsp;\/&nbsp; 평가 방법과 자료 출처/);
});

test("조언·주의·실행 팁·추천 이유는 생략하지 않고 외부 원문만 발췌하며 상단 우측 메타를 살짝 내린다", () => {
  const longCaution =
    "마감 직전 매장 판매와 예약 주문이 동시에 들어오면 재고 차감이 어긋나 품절 취소가 발생할 수 있으므로 현장 결제와 앱 예약의 재고 동기화 기준을 사전에 확정해야 합니다.";
  const longMethod =
    "동네 카페 두 곳과 동시 주문·현장 품절·픽업 지연 상황을 그대로 재현하고 취소와 환불까지 끝까지 처리해 보세요.";
  const longObserve =
    "재고가 어긋나는 정확한 순간과 취소·환불 과정에서 고객이 가장 크게 불편해하는 단계가 무엇인지 기록해 두세요.";
  const longReason =
    "소상공인 디지털 전환과 마감 재고 절감 주제가 공고의 핵심 지원 방향과 맞닿아 있으며 예비창업자 단계의 현장 검증 비용 확보에 바로 활용할 수 있습니다.";
  const longPatentReason =
    "청구항의 핵심 기능인 동적 할인율 산정과 픽업 시간대 슬롯 예약 구조가 아이디어의 기본 운영 흐름과 일부 겹치는 지점이 있어 원문 상세 대조가 필요합니다.";
  const longExtSummary =
    "예비창업자 및 초기 창업기업을 대상으로 사업화 자금, 시제품 제작, 멘토링, 판로 개척, 인증 획득, 글로벌 진출 지원 등을 종합적으로 제공하는 공식 공고 안내 문구입니다. 자세한 지원 한도와 세부 제출 서류 목록은 반드시 공고 원문 첨부파일을 확인해 주세요.";
  const longNewsTitle =
    "동네 카페 마감 할인 예약 플랫폼 이용률 급증하며 소상공인 재고 폐기 비용 절감 효과 주목받는 최신 업계 동향 분석 기사";

  const longFixture = {
    ...fixture,
    result_available: true,
    track_a_handoff: {
      ...fixture.track_a_handoff,
      market_news: [{ title: longNewsTitle, source_ref: "n1" }],
      sources: { n1: { source_url: "https://example.com/news/1" } },
    },
    patent_recommendations: [
      {
        application_no: "10-2025-0001234",
        patent_snapshot: { title: "재고 할인 예약 장치" },
        match_reason: longPatentReason,
      },
    ],
    risk_assessments: [
      {
        risk_type: "TECH_VALIDATION_GAP",
        status: "CONFIRMED_GAP",
        severity: "LOW",
        evidence_fact: "핵심 사용 조건 일부를 추가로 점검해야 해요.",
      },
    ],
    market_tech_analysis: {
      ...fixture.market_tech_analysis,
      risk_interpretations: [
        {
          risk_type: "TECH_VALIDATION_GAP",
          hypothesis_detail: longCaution,
        },
      ],
      risk_actions: {
        TECH_VALIDATION_GAP: {
          method: longMethod,
          observe: longObserve,
        },
      },
    },
    recommendations: [
      {
        task_key: "t1",
        title: "동시 주문·품절·환불 시범 운영 및 현장 재고 동기화 점검 과제 수행",
      },
    ],
    roadmap_summary: [
      {
        task_key: "t1",
        phase: "1개월",
        ai_suggestion: {
          method: longMethod,
          observe: longObserve,
        },
      },
    ],
    program_recommendations: [
      {
        support_program_id: 99,
        title: "소상공인 디지털 전환 지원사업",
        deadline: "2027-01-31",
        source_url: "https://example.com/program/99",
        support_summary: longExtSummary,
        match_reason: longReason,
        application_target: "예비창업자 및 3년 미만 초기 기업",
      },
    ],
  };

  const m = reportModel(longFixture);
  const sheets = buildPdfSheets(longFixture, m, asset("f3.svg").toString("utf8"));

  // Top-right meta label nudged slightly downward and benchmark badge wording updated
  assert.match(PDF_STYLES, /\.ch-meta\s*\{[^}]*position:\s*relative;\s*top:\s*10px;/);
  assert.match(sheets[1], /1,091 기업/);
  assert.doesNotMatch(sheets[1], /임베딩/);

  // Never-truncate fields rendered in full (no mid-sentence ellipsis)
  assert.ok(sheets[4].includes(longCaution), "주의 문구가 잘리지 않아야 함");
  assert.ok(sheets[4].includes(longMethod), "실행 팁(method)이 잘리지 않아야 함");
  assert.ok(sheets[4].includes(longObserve), "실행 팁(observe)이 잘리지 않아야 함");
  assert.ok(sheets[5].includes(longReason), "추천 이유가 잘리지 않아야 함");
  assert.ok(sheets[3].includes(longPatentReason), "특허 검토 사유가 잘리지 않아야 함");

  // External scraped raw summary and news title still excerpt cleanly
  assert.ok(!sheets[5].includes(longExtSummary), "외부 공고 원문 요약은 발췌되어야 함");
  assert.match(sheets[5], /공고 안내…|원문 첨부…|지원 한도와…|…/);
  assert.ok(!sheets[2].includes(longNewsTitle), "외부 기사 제목은 발췌되어야 함");
  assert.match(sheets[2], /동네 카페 마감 할인 예약 플랫폼[\s\S]*?…/);
});

test("강조 구절이 없거나 모호하면 원문을 그대로 둔다", () => {
  const text = "읽고 만족하는 데서 그치지 않고 다음 분석에도 돈을 내는지 확인하세요.";
  for (const phrase of [undefined, "", {}, "실제 결제 의향", "분석에도 돈", "음 분석에도 돈을", "돈을 내는지 확인하세요."]) {
    assert.deepEqual(highlightParts(text, phrase), { before: text, match: "", after: "" });
  }
  assert.equal(highlightParts(text + text, "다음 분석에도 돈을 내는지").match, "");
  assert.equal(highlightParts("실제 결제 의향을 먼저 확인하세요.").match, "");
});

test("웹과 PDF가 같은 구절만 강조하고 원문과 HTML 이스케이프를 보존한다", () => {
  const phrase = "다음 분석에도 돈을 내는지";
  const text = "읽고 만족하는 데서 그치지 않고 " + phrase + " <확인>";
  const { before, match, after } = highlightParts(text, phrase);
  assert.equal(match, phrase);
  assert.equal(before + match + after, text);
  const escape = (s) => s.replaceAll("<", "&lt;").replaceAll(">", "&gt;");
  assert.equal(renderHighlightedHtml(text, "blue", escape, phrase),
    before + '<span class="hl-blue">' + phrase + "</span> &lt;확인&gt;");
  assert.equal(renderHighlightedHtml(text, "blue", escape), escape(text));
});
