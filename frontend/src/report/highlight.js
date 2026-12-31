// Match the saved phrase against the final display text, including legacy reports.
export function highlightParts(raw, phrase) {
  const text = String(raw ?? "");
  const plain = { before: text, match: "", after: "" };
  if (
    typeof phrase !== "string" ||
    phrase !== phrase.trim() ||
    [...phrase].length < 6 ||
    [...phrase].length > 34 ||
    /[.!?。！？,;:\n\r<>]/.test(phrase)
  )
    return plain;
  const start = text.indexOf(phrase);
  if (start < 0 || start !== text.lastIndexOf(phrase)) return plain;
  const before = text.slice(0, start);
  const after = text.slice(start + phrase.length);
  if (/[\p{L}\p{N}_]$/u.test(before) || /^[\p{L}\p{N}_]/u.test(after))
    return plain;
  return { before, match: phrase, after };
}

export function renderHighlightedHtml(raw, tone, escFn, phrase) {
  const { before, match, after } = highlightParts(raw, phrase);
  if (!match) return escFn(before);
  const cls =
    tone === "green" ? "hl-green" : tone === "coral" ? "hl-coral" : "hl-blue";
  return `${escFn(before)}<span class="${cls}">${escFn(match)}</span>${escFn(after)}`;
}
