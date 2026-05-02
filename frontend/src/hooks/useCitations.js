import { useMemo } from "react";
import { parseCitations } from "../utils/parseCitations.js";

/**
 * useCitations(content, toolEvents)
 * Returns { citations } — memoised so it only recomputes when inputs change.
 */
export function useCitations(content, toolEvents) {
  const citations = useMemo(
    () => parseCitations(content, toolEvents),
    [content, toolEvents]
  );
  return { citations };
}
