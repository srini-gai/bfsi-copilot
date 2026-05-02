/**
 * parseCitations(messageContent, toolEvents)
 *
 * Scans the assistant message for [1], [2] … citation markers, then
 * correlates with tool_end events from search_policy_chunks or
 * graph_rag_answer to build a rich citation list.
 *
 * Returns: Array of { idx, body, source, score }
 */
export function parseCitations(messageContent, toolEvents) {
  if (!messageContent || !toolEvents?.length) return [];

  const markerRe = /\[(\d+)\]/g;
  const indices = new Set();
  let m;
  while ((m = markerRe.exec(messageContent)) !== null) {
    indices.add(Number(m[1]));
  }
  if (indices.size === 0) return [];

  const passages = [];
  for (const ev of toolEvents) {
    if (ev.type !== "tool_end") continue;
    if (ev.tool !== "search_policy_chunks" && ev.tool !== "graph_rag_answer") continue;

    const raw = ev.output ?? "";
    let parsed;
    try {
      parsed = typeof raw === "string" ? JSON.parse(raw) : raw;
    } catch {
      continue;
    }

    const chunks = parsed?.passages ?? parsed?.chunks ?? [];
    for (const chunk of chunks) {
      passages.push({
        body:   chunk.body   ?? chunk.text ?? "",
        source: chunk.source ?? chunk.filename ?? "unknown",
        score:  chunk.score  ?? 0,
      });
    }
  }

  return [...indices]
    .sort((a, b) => a - b)
    .map((idx) => {
      const chunk = passages[idx - 1];
      if (!chunk) return null;
      return { idx, body: chunk.body, source: chunk.source, score: chunk.score };
    })
    .filter(Boolean);
}
