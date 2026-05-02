import { useState } from "react";
import { useCitations } from "../hooks/useCitations.js";

/* ── CitationCard — same visual style as Citation in App.jsx ────── */
function CitationCard({ c, idx }) {
  const [open, setOpen] = useState(false);
  return (
    <div
      onClick={() => setOpen((o) => !o)}
      style={{
        border: "1px solid rgba(255,255,255,.08)",
        borderRadius: 8,
        padding: "8px 12px",
        marginTop: 6,
        cursor: "pointer",
        background: open ? "rgba(255,255,255,.04)" : "transparent",
      }}
    >
      <div style={{ display: "flex", alignItems: "center", gap: 8, fontSize: 11 }}>
        <span
          style={{
            background: "#4f7ef7",
            color: "#fff",
            borderRadius: 4,
            padding: "1px 6px",
            fontWeight: 700,
          }}
        >
          [{idx}]
        </span>
        <span
          style={{
            color: "#666",
            flex: 1,
            overflow: "hidden",
            textOverflow: "ellipsis",
            whiteSpace: "nowrap",
          }}
        >
          {c.source}
        </span>
        <span style={{ color: "#555", fontFamily: "monospace" }}>
          {Math.round(c.score * 100)}%
        </span>
        <span style={{ color: "#555" }}>{open ? "▲" : "▼"}</span>
      </div>
      {open && (
        <div
          style={{ marginTop: 8, fontSize: 12, lineHeight: 1.7, color: "#aaa" }}
        >
          {c.body}
        </div>
      )}
    </div>
  );
}

/* ── ToolEvent — same visual style as ToolEvent in App.jsx ─────── */
function ToolEventRow({ e }) {
  const isStart = e.type === "tool_start";
  return (
    <div
      style={{
        display: "flex",
        alignItems: "center",
        gap: 8,
        padding: "5px 10px",
        margin: "3px 0",
        background: isStart
          ? "rgba(79,126,247,.1)"
          : "rgba(79,126,247,.05)",
        border: `1px solid rgba(79,126,247,${isStart ? 0.25 : 0.12})`,
        borderRadius: 6,
        fontSize: 11,
        fontFamily: "monospace",
        color: "#7ba3f5",
      }}
    >
      <span>{isStart ? "▶" : "✓"}</span>
      <span style={{ fontWeight: 600 }}>{e.tool}</span>
      {e.input && (
        <span
          style={{
            opacity: 0.65,
            overflow: "hidden",
            textOverflow: "ellipsis",
            whiteSpace: "nowrap",
            maxWidth: 220,
          }}
        >
          {e.input}
        </span>
      )}
    </div>
  );
}

/* ── ChatMessage ─────────────────────────────────────────────────── */

/**
 * ChatMessage renders a single chat turn (user or assistant).
 *
 * Props: msg — same shape as the msg objects in App.jsx:
 *   { id, role, content, streaming, toolEvents, citations }
 *
 * Extends App.jsx's Bubble by running parseCitations and rendering
 * CitationCard entries for any [N] markers found in the content.
 */
export default function ChatMessage({ msg }) {
  const user = msg.role === "user";
  const { citations } = useCitations(msg.content, msg.toolEvents);

  return (
    <div
      style={{
        display: "flex",
        flexDirection: user ? "row-reverse" : "row",
        gap: 10,
        marginBottom: 18,
        alignItems: "flex-start",
      }}
    >
      {/* Avatar */}
      <div
        style={{
          width: 32,
          height: 32,
          borderRadius: "50%",
          flexShrink: 0,
          background: user ? "#4f7ef7" : "#1e2230",
          display: "flex",
          alignItems: "center",
          justifyContent: "center",
          fontSize: 14,
          color: user ? "#fff" : "#888",
        }}
      >
        {user ? "A" : "⚡"}
      </div>

      {/* Bubble + tool events + citations */}
      <div style={{ maxWidth: "76%", minWidth: 0 }}>
        {msg.toolEvents?.length > 0 && (
          <div style={{ marginBottom: 6 }}>
            {msg.toolEvents.map((e, i) => (
              <ToolEventRow key={i} e={e} />
            ))}
          </div>
        )}

        <div
          style={{
            background: user ? "#4f7ef7" : "#1a1e2a",
            color: user ? "#fff" : "#dde1ef",
            borderRadius: user
              ? "16px 16px 4px 16px"
              : "16px 16px 16px 4px",
            padding: "12px 15px",
            fontSize: 13.5,
            lineHeight: 1.75,
            whiteSpace: "pre-wrap",
            wordBreak: "break-word",
          }}
        >
          {msg.content ||
            (msg.streaming && (
              <span style={{ opacity: 0.45 }}>Thinking…</span>
            ))}
          {msg.streaming && (
            <span style={{ animation: "blink 1s step-end infinite" }}>▌</span>
          )}
        </div>

        {/* Parsed citations take priority; fall back to msg.citations prop */}
        {(citations.length > 0 ? citations : msg.citations ?? []).map(
          (c, i) => (
            <CitationCard key={i} c={c} idx={c.idx ?? i + 1} />
          )
        )}
      </div>
    </div>
  );
}
