// Bound only the model request. The private draft keeps the complete conversation.
const MAX_REQUEST = 76000;
const MAX_CONTEXT = 48000;
const OMITTED = "[이전 대화 일부 생략]\n";

function excerpt(value, budget, tail = false) {
  if (value.length <= budget) return value;
  if (budget <= OMITTED.length) return "";
  const size = budget - OMITTED.length;
  if (tail)
    return OMITTED + value.slice(-size).replace(/^[\uDC00-\uDFFF]/u, "");
  return (
    value.slice(0, size).replace(/[\uD800-\uDBFF]$/u, "") + "\n[일부 생략]"
  );
}

export function buildInterviewRequest(field, utterance, accepted, history) {
  const entries = Object.entries(accepted).map(([key, value]) => [
    key,
    String(value),
  ]);
  const contextLimit = Math.max(
    0,
    Math.min(MAX_CONTEXT, MAX_REQUEST - utterance.length),
  );
  const contextSize = entries.reduce((sum, [, value]) => sum + value.length, 0);
  const cap =
    contextSize > contextLimit
      ? Math.floor(contextLimit / (entries.length || 1))
      : 10000;
  const context = Object.fromEntries(
    entries.map(([key, value]) => [key, excerpt(value, Math.min(cap, 10000))]),
  );
  let remaining =
    MAX_REQUEST -
    utterance.length -
    Object.values(context).reduce((sum, text) => sum + text.length, 0);
  const messages = [];
  for (const message of history.slice(-20).reverse()) {
    if (remaining <= OMITTED.length) break;
    const content = excerpt(
      String(message.content),
      Math.min(remaining, 10000),
      true,
    );
    if (!content) break;
    messages.unshift({ role: message.role, content });
    remaining -= content.length;
  }
  return { field, utterance, context, messages };
}
