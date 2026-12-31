const money =
  /(?:\d+(?:\.\d+)?\s*(?:억|천만|백만|십만|만|천|백)\s*)+(?:\d+)?\s*원?|\d+(?:\.\d+)?\s*원/g;
const unitValue = {
  억: 100000000,
  천만: 10000000,
  백만: 1000000,
  십만: 100000,
  만: 10000,
  천: 1000,
  백: 100,
};
const format = (v) => v.toLocaleString("ko-KR") + "원";
function won(text) {
  const clean = text.replace(/\s|원/g, "");
  if (/^\d+$/.test(clean)) return Number(clean);
  let total = 0,
    lastUnit = Infinity,
    used = "";
  for (const m of clean.matchAll(
    /(\d+(?:\.\d+)?)(억|천만|백만|십만|만|천|백)?/g,
  )) {
    const unit = unitValue[m[2]] || 1;
    if (unit >= lastUnit) return NaN;
    lastUnit = unit;
    total += Number(m[1]) * unit;
    used += m[0];
  }
  return used === clean ? total : NaN;
}
function duration(text, frequency) {
  const units =
    frequency === "월"
      ? /(\d+)\s*(개월|달|년)/
      : frequency === "년"
        ? /(\d+)\s*(년)/
        : /(\d+)\s*(일)/;
  const m = text.match(units);
  return m
    ? Number(m[1]) * (frequency === "월" && m[2] === "년" ? 12 : 1)
    : null;
}
export function parseCost(raw, period = "") {
  const text = raw
    .trim()
    .replace(/\d{1,3}(?:,\d{3})+/g, (n) => n.replaceAll(",", ""));
  if (/^\d+$/.test(text)) {
    const total = Number(text);
    if (Number.isSafeInteger(total))
      return { status: "ready", direct: true, total, rows: [], question: "" };
  }
  const rows = [],
    missing = [];
  const reject = (question) => ({
    status: "clarify",
    rows,
    total: rows.reduce((sum, row) => sum + row.total, 0),
    question,
  });
  if (/\d\s*(?:[eE][+\-]?\s*\d|[/⁄∕÷]\s*\d)/u.test(text))
    return reject(
      "지수·분수 표기는 금액의 일부만 읽힐 수 있어요.\n이번 계산에 사용할 원 단위 숫자나 ‘50만원’처럼 적어주세요.",
    );
  if (
    /[-−~～〜–]|부터|사이|최소|최대|달러|USD|유로|엔\b|[$€¥]|억원?\s*이하/.test(
      text,
    )
  )
    return reject(
      "범위·음수·다른 통화는 합계를 바로 확정하기 어려워요.\n이번 계산에 사용할 원화 금액을 항목별로 알려주세요.",
    );
  if (/^(?:총(?:액|합계)?|합계|소계)\s*.+[,;\n+]/.test(text))
    return reject(
      "총액과 항목별 금액을 중복 계산하지 않도록 항목별 비용만 적어주세요.",
    );
  for (const [index, chunk] of text
    .split(/[,;\n+]+|그리고\s*|(?:\s및\s)/)
    .entries()) {
    const part = chunk.trim();
    if (!part) continue;
    if (/^(?:총(?:액|합계)?|합계|소계)\s*/.test(part) && rows.length)
      return reject(
        "개별 비용과 총액을 함께 더하지 않도록 확인이 필요해요.\n총액을 빼고 항목별 금액만 적어주세요.",
      );
    const matches = [...part.matchAll(money)];
    if (matches.length !== 1) {
      missing.push(part);
      continue;
    }
    const match = matches[0],
      amount = won(match[0]);
    if (!Number.isSafeInteger(amount) || amount < 0) {
      missing.push(part);
      continue;
    }
    const before = part.slice(0, match.index).trim();
    const after = part.slice(match.index + match[0].length).trim();
    const frequency = /(?:매달|매월|월(?:마다)?)\s*$/.test(before)
      ? "월"
      : /(?:매년|연간|연)\s*$/.test(before)
        ? "년"
        : /(?:매일|일당)\s*$/.test(before)
          ? "일"
          : null;
    const explicit = frequency && duration(part, frequency);
    const context = frequency && duration(period, frequency);
    let count = 1,
      suffix = "";
    if (frequency) {
      count = explicit || context;
      if (!count)
        return reject(
          "반복되는 비용의 계산 기간이 필요해요.\n예: 인건비 월 200만 원씩 3개월",
        );
      if (explicit && context && explicit > context)
        return reject(
          "입력한 비용의 기간이 앞서 정한 예산 기간보다 길어요.\n기간이나 비용을 다시 확인해주세요.",
        );
      suffix = " × " + count + (frequency === "월" ? "개월" : frequency);
    }
    if (/인당|개당|대당/.test(before)) {
      const people = after.match(/(\d+)\s*(명|개(?!월)|대)/);
      if (!people)
        return reject(
          "개당·인당 비용의 수량을 알려주세요.\n예: 인당 월 200만 원, 대신 한 항목에 인원과 기간도 함께 적어주세요.",
        );
      count *= Number(people[1]);
      suffix += " × " + people[1] + people[2];
    } else if (/\d+\s*(명|개(?!월)|대)/.test(part))
      return reject("금액이 전체 금액인지 개당·인당 금액인지 확인해주세요.");
    if (!frequency && /\d+\s*(개월|달|년|일)/.test(after))
      return reject(
        "적어주신 금액이 해당 기간의 총액인지 월·연 비용인지 알려주세요.",
      );
    const residual = after
      .replace(/\d+\s*(개월|달|년|일|명|개|대)/g, "")
      .replace(
        /씩|동안|정도|약|총|합계|예상|필요(?:해요)?|들(?:어요|것같아요|거같아요)|입니다|이에요|예요|이요|일회성|한번|한 번|원|[.:\s]/g,
        "",
      );
    if (residual) {
      missing.push(part);
      continue;
    }
    const label =
      before
        .replace(
          /(?:(?:매달|매월|매년|매일|인당|개당|대당|월|연간|연|일당|약|총|예상)|[:\s])+$/g,
          "",
        )
        .trim() || "비용 " + (index + 1);
    const total = amount * count;
    if (!Number.isSafeInteger(total) || total < 0)
      return reject(
        "계산할 수 있는 금액 범위를 넘었어요. 금액과 수량을 확인해주세요.",
      );
    rows.push({
      label,
      total,
      formula: format(amount) + suffix + " = " + format(total),
      recurring: !!frequency,
    });
  }
  const total = rows.reduce((sum, row) => sum + row.total, 0);
  if (!Number.isSafeInteger(total))
    return reject("합계를 확인해주세요. 금액이 너무 커요.");
  if (missing.length || !rows.length)
    return {
      status: "missing",
      rows,
      total,
      question:
        "금액을 확인하지 못한 항목이 있어요: " +
        missing.join(", ") +
        "\n각 항목의 대략적인 금액을 함께 적어주세요. 모르면 건너뛸 수 있어요.\n알려주신 모든 항목을 포함해 다시 적어주시면 계산할게요.",
    };
  return {
    status: "ready",
    direct: false,
    total,
    rows,
    question:
      "총 " +
      format(total) +
      "으로 계산했어요.\n반복 표시가 없는 항목은 일회성으로 계산했어요. 기간과 항목을 확인해주세요.",
  };
}
