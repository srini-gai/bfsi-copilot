import { useState, useRef, useEffect, useCallback } from "react";
import ReactMarkdown from "react-markdown";

const API = import.meta.env.VITE_API_URL || "http://localhost:8000";

const TABS = [
  { id: "claims", label: "Claims",  icon: "⚖️",  color: "#4f7ef7" },
  { id: "policy", label: "Policy",  icon: "📋",  color: "#2db58a" },
  { id: "fraud",  label: "Fraud",   icon: "🔍",  color: "#e97b3c" },
];

const STARTERS = {
  claims: [
    "Investigate claim CLM-2024-00123 for whiplash — check history and SIU criteria",
    "Does claimant CLM-00881 have prior soft-tissue claims in the last 36 months?",
    "Should CLM-2024-00123 be flagged for SIU? Check all §5.3 criteria",
  ],
  policy: [
    "What is the waiting period for cataract under Arogya Sanjeevani?",
    "Is whiplash covered in year one? What exclusions apply under §4.2?",
    "What specific illness waiting periods apply and which conditions are listed?",
  ],
  fraud: [
    "Score claim CLM-2024-00123 for fraud risk and trigger alert if score exceeds 0.80",
    "What are the three §5.3 SIU trigger criteria and does this claim meet them?",
    "Run a complete fraud assessment on CLM-2024-00123 including claimant history",
  ],
};

/* ── small components ──────────────────────────────────────────── */

function ToolEvent({ e }) {
  const isStart = e.type === "tool_start";
  const toolLabel = e.tool
    ?.replace("search_policy_chunks", "📋 Policy Search")
    ?.replace("graph_rag_answer",     "🔍 RAG Answer")
    ?.replace("get_claim",            "📄 Claim Lookup")
    ?.replace("get_claimant_history", "👤 Claimant History")
    ?.replace("score_claim_fraud",    "🎯 Fraud Scoring")
    ?.replace("trigger_fraud_alert",  "🚨 Fraud Alert")
    ?.replace("flag_siu",             "⚑ SIU Flag")
    ?.replace("get_policy_entity",    "🏛 Policy Entity")
    || e.tool;
  return (
    <div style={{
      display:"flex", alignItems:"center", gap:8,
      padding:"5px 10px", margin:"3px 0",
      background: isStart ? "rgba(79,126,247,.1)" : "rgba(79,126,247,.05)",
      border:`1px solid rgba(79,126,247,${isStart?.25:.12})`,
      borderRadius:6, fontSize:11, fontFamily:"monospace",
      color:"#7ba3f5",
    }}>
      <span>{isStart ? "▶" : "✓"}</span>
      <span style={{fontWeight:600}}>{toolLabel}</span>
      {e.input && (
        <span style={{opacity:.65, overflow:"hidden", textOverflow:"ellipsis", whiteSpace:"nowrap", maxWidth:220}}>
          {e.input}
        </span>
      )}
    </div>
  );
}

function Citation({ c, idx }) {
  const [open, setOpen] = useState(false);
  return (
    <div onClick={() => setOpen(o=>!o)} style={{
      border:"1px solid rgba(255,255,255,.08)", borderRadius:8,
      padding:"8px 12px", marginTop:6, cursor:"pointer",
      background: open ? "rgba(255,255,255,.04)" : "transparent",
    }}>
      <div style={{display:"flex", alignItems:"center", gap:8, fontSize:11}}>
        <span style={{background:"#4f7ef7",color:"#fff",borderRadius:4,padding:"1px 6px",fontWeight:700}}>
          [{idx}]
        </span>
        <span style={{color:"#666", flex:1, overflow:"hidden", textOverflow:"ellipsis", whiteSpace:"nowrap"}}>
          {c.source}
        </span>
        <span style={{color:"#555",fontFamily:"monospace"}}>{Math.round(c.score*100)}%</span>
        <span style={{color:"#555"}}>{open?"▲":"▼"}</span>
      </div>
      {open && (
        <div style={{marginTop:8, fontSize:12, lineHeight:1.7, color:"#aaa"}}>{c.body}</div>
      )}
    </div>
  );
}

function Bubble({ msg }) {
  const user = msg.role === "user";
  const content = typeof msg.content === "string"
    ? msg.content
    : (msg.content?.text || JSON.stringify(msg.content || ""));
  return (
    <div style={{
      display:"flex", flexDirection:user?"row-reverse":"row",
      gap:10, marginBottom:18, alignItems:"flex-start",
    }}>
      <div style={{
        width:32, height:32, borderRadius:"50%", flexShrink:0,
        background: user ? "#4f7ef7" : "#1e2230",
        display:"flex", alignItems:"center", justifyContent:"center",
        fontSize:14, color: user ? "#fff" : "#888",
      }}>
        {user ? "A" : "⚡"}
      </div>
      <div style={{maxWidth:"76%", minWidth:0}}>
        {msg.toolEvents?.length > 0 && (
          <div style={{marginBottom:6}}>
            {msg.toolEvents.map((e,i) => <ToolEvent key={i} e={e}/>)}
          </div>
        )}
        <div style={{
          background: user ? "#4f7ef7" : "#1a1e2a",
          color: user ? "#fff" : "#dde1ef",
          borderRadius: user ? "16px 16px 4px 16px" : "16px 16px 16px 4px",
          padding:"12px 15px", fontSize:13.5, lineHeight:1.75,
          whiteSpace: user ? "pre-wrap" : undefined, wordBreak:"break-word",
        }}>
          {msg.streaming
            ? (
              <div style={{display:"flex", alignItems:"center", gap:8, opacity:.6}}>
                <div style={{
                  width:8, height:8, borderRadius:"50%",
                  background:"#4f7ef7",
                  animation:"pulse 1.5s ease-in-out infinite",
                }}/>
                <span style={{fontSize:12, color:"#9ba3b8", fontFamily:"monospace"}}>
                  Agent reasoning…
                </span>
              </div>
            )
            : <ReactMarkdown
                components={{
                  table: ({node, ...props}) => (
                    <table style={{borderCollapse:"collapse", width:"100%",
                      fontSize:13, marginBottom:8}} {...props}/>
                  ),
                  th: ({node, ...props}) => (
                    <th style={{padding:"6px 10px", borderBottom:"1px solid #2a2e3e",
                      textAlign:"left", color:"#7ba3f5", fontWeight:600}} {...props}/>
                  ),
                  td: ({node, ...props}) => (
                    <td style={{padding:"6px 10px", borderBottom:"1px solid #1c2030",
                      color:"#dde1ef", verticalAlign:"top"}} {...props}/>
                  ),
                  h2: ({node, ...props}) => (
                    <h2 style={{fontSize:15, fontWeight:700, color:"#dde1ef",
                      margin:"14px 0 6px"}} {...props}/>
                  ),
                  h3: ({node, ...props}) => (
                    <h3 style={{fontSize:13, fontWeight:600, color:"#9ba3b8",
                      margin:"10px 0 4px"}} {...props}/>
                  ),
                  strong: ({node, ...props}) => (
                    <strong style={{color:"#dde1ef", fontWeight:700}} {...props}/>
                  ),
                  p: ({node, ...props}) => (
                    <p style={{margin:"4px 0", lineHeight:1.7}} {...props}/>
                  ),
                  li: ({node, ...props}) => (
                    <li style={{marginBottom:3, lineHeight:1.6}} {...props}/>
                  ),
                  hr: () => <hr style={{border:"none",
                    borderTop:"1px solid #1c2030", margin:"12px 0"}}/>,
                  blockquote: ({node, ...props}) => (
                    <blockquote style={{borderLeft:"3px solid #4f7ef7",
                      paddingLeft:12, margin:"8px 0", color:"#9ba3b8",
                      fontStyle:"italic"}} {...props}/>
                  ),
                }}
              >
                {content}
              </ReactMarkdown>
          }
        </div>
        {msg.citations?.length > 0 && (
          <div style={{marginTop:4}}>
            {msg.citations.map((c,i) => <Citation key={i} c={c} idx={i+1}/>)}
          </div>
        )}
      </div>
    </div>
  );
}

function ApprovalModal({ p, onDecide }) {
  if (!p) return null;
  return (
    <div style={{
      position:"fixed", inset:0, background:"rgba(0,0,0,.6)",
      display:"flex", alignItems:"center", justifyContent:"center", zIndex:999,
    }}>
      <div style={{
        background:"#13161f", border:"1px solid #2a2e3e",
        borderRadius:14, padding:"28px 32px", maxWidth:440, width:"90%",
        boxShadow:"0 20px 60px rgba(0,0,0,.4)",
      }}>
        <div style={{fontSize:11,fontWeight:700,letterSpacing:".1em",color:"#e97b3c",marginBottom:10}}>
          APPROVAL REQUIRED
        </div>
        <div style={{fontSize:16,fontWeight:700,marginBottom:8,color:"#dde1ef"}}>
          {p.tool}
        </div>
        <pre style={{
          background:"rgba(0,0,0,.3)", borderRadius:7, padding:"10px 12px",
          fontSize:12, color:"#7b8aaa", marginBottom:20, overflowX:"auto",
        }}>
          {JSON.stringify(p.args, null, 2)}
        </pre>
        <p style={{fontSize:12, color:"#556", lineHeight:1.6, marginBottom:22}}>
          This action writes to a backend system. Confirm only after reviewing the case.
        </p>
        <div style={{display:"flex", gap:10}}>
          <button onClick={() => onDecide(true)} style={{
            flex:1, padding:"11px 0", borderRadius:8, border:"none",
            background:"#4f7ef7", color:"#fff", fontWeight:700, fontSize:13, cursor:"pointer",
          }}>Approve</button>
          <button onClick={() => onDecide(false)} style={{
            flex:1, padding:"11px 0", borderRadius:8,
            border:"1px solid #2a2e3e", background:"transparent",
            color:"#dde1ef", fontWeight:600, fontSize:13, cursor:"pointer",
          }}>Reject</button>
        </div>
      </div>
    </div>
  );
}

/* ── main app ──────────────────────────────────────────────────── */

export default function App() {
  const [tab,      setTab]     = useState("claims");
  const [msgs,     setMsgs]    = useState([]);
  const [input,    setInput]   = useState("");
  const [busy,     setBusy]    = useState(false);
  const [pending,  setPending] = useState(null);
  const bottomRef = useRef(null);

  const activeTab = TABS.find(t => t.id === tab);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior:"smooth" });
  }, [msgs]);

  const switchTab = (t) => {
    setTab(t); setMsgs([]); setInput(""); setBusy(false);
  };

  const send = useCallback(async (text) => {
    if (!text.trim() || busy) return;
    const userMsg = { id: Date.now(), role: "user", content: text };
    const botId = Date.now() + 1;
    const botMsg = { id: botId, role: "assistant", content: "", streaming: true, toolEvents: [], citations: [] };

    setMsgs(m => [...m, userMsg, botMsg]);
    setInput("");
    setBusy(true);

    try {
      const res = await fetch(`${API}/api/chat/sync`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          message: text,
          tab,
          history: msgs
            .filter(m => m.role === "user" || (m.role === "assistant" && m.content))
            .slice(-6)
            .map(m => ({
              role: m.role,
              content: typeof m.content === "string" ? m.content : (m.content?.text || ""),
            })),
        }),
      });
      const data = await res.json();

      if (data.pending_approvals && data.pending_approvals.length > 0) {
        const approval = data.pending_approvals[0];
        setPending({ tool: approval.tool, args: approval.args, key: approval.key });
      }

      setMsgs(m => m.map(msg => {
        if (msg.id !== botId) return msg;
        return {
          ...msg,
          content: typeof data.output === "string"
            ? data.output
            : (data.output?.text || JSON.stringify(data.output || "")),
          streaming: false,
          toolEvents: data.tool_events || [],
        };
      }));
    } catch (err) {
      setMsgs(m => m.map(msg =>
        msg.id === botId
          ? { ...msg, content: `Error: ${err.message}`, streaming: false }
          : msg
      ));
    } finally {
      setBusy(false);
    }
  }, [tab, busy]);

  const handleApproval = async (approved) => {
    if (!pending) return;

    if (approved) {
      const res = await fetch(`${API}/api/execute-approved`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ tool: pending.tool, args: pending.args, key: pending.key }),
      });
      await res.json();
      setMsgs(m => m.map((msg, i) => {
        if (i !== m.length - 1) return msg;
        return {
          ...msg,
          content: msg.content + "\n\n**Action executed:** " + pending.tool + " completed successfully.",
        };
      }));
    } else {
      await fetch(`${API}/api/approve`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ key: pending.key, approved: false }),
      });
    }

    setPending(null);
  };

  return (
    <>
      <style>{`
        @import url('https://fonts.googleapis.com/css2?family=DM+Sans:wght@300;400;500;600;700&family=JetBrains+Mono:wght@400;500&display=swap');
        *,*::before,*::after{box-sizing:border-box;margin:0;padding:0}
        body{background:#0c0e16;color:#dde1ef;font-family:'DM Sans',sans-serif;height:100vh;overflow:hidden}
        @keyframes blink{50%{opacity:0}}
        @keyframes fadeUp{from{opacity:0;transform:translateY(10px)}to{opacity:1;transform:none}}
        @keyframes pulse{0%,100%{opacity:1}50%{opacity:.3}}
        textarea{font-family:'DM Sans',sans-serif}
        ::-webkit-scrollbar{width:6px}
        ::-webkit-scrollbar-track{background:transparent}
        ::-webkit-scrollbar-thumb{background:#2a2e3e;border-radius:3px}
      `}</style>

      <div style={{display:"flex", height:"100vh", overflow:"hidden"}}>

        {/* ── Sidebar ────────────────────────────────────────────── */}
        <aside style={{
          width:200, background:"#10131c",
          borderRight:"1px solid #1c2030",
          display:"flex", flexDirection:"column", flexShrink:0,
        }}>
          <div style={{padding:"22px 18px 18px"}}>
            <div style={{fontSize:10,letterSpacing:".12em",color:"#3a4060",marginBottom:6}}>BFSI COPILOT</div>
            <div style={{fontSize:15,fontWeight:700,letterSpacing:"-.02em",lineHeight:1.2}}>
              Claims · Policy<br/>Fraud
            </div>
          </div>

          <nav style={{padding:"6px 10px", flex:1}}>
            <div style={{fontSize:9,letterSpacing:".1em",color:"#3a4060",padding:"4px 8px",marginBottom:4}}>MODULES</div>
            {TABS.map(t => (
              <button key={t.id} onClick={() => switchTab(t.id)} style={{
                display:"flex", alignItems:"center", gap:9,
                width:"100%", padding:"9px 10px", borderRadius:7, border:"none",
                background: tab===t.id ? `${t.color}18` : "transparent",
                color: tab===t.id ? t.color : "#556",
                fontFamily:"'DM Sans',sans-serif", fontWeight: tab===t.id ? 600 : 400,
                fontSize:13, cursor:"pointer", textAlign:"left",
                borderLeft: `3px solid ${tab===t.id ? t.color : "transparent"}`,
                marginBottom:2, transition:"all .15s",
              }}>
                <span style={{fontSize:15}}>{t.icon}</span>
                {t.label}
              </button>
            ))}
          </nav>

          <div style={{padding:"14px 18px 18px", borderTop:"1px solid #1c2030", fontSize:10, color:"#3a4060", fontFamily:"monospace", lineHeight:2}}>
            <div>● LangChain</div>
            <div>● Claude Sonnet 4.6</div>
            <div>● FAISS + Neo4j</div>
            <div>● n8n connectors</div>
          </div>
        </aside>

        {/* ── Main ───────────────────────────────────────────────── */}
        <main style={{flex:1, display:"flex", flexDirection:"column", minWidth:0}}>

          {/* Header */}
          <header style={{
            padding:"14px 24px", borderBottom:"1px solid #1c2030",
            display:"flex", alignItems:"center", gap:12, flexShrink:0,
          }}>
            <span style={{fontSize:20}}>{activeTab?.icon}</span>
            <div>
              <div style={{fontWeight:700, fontSize:15}}>{activeTab?.label} Investigation</div>
              <div style={{fontSize:11, color:"#3a4060"}}>Graph-RAG · MCP tools · Human-in-the-loop</div>
            </div>
          </header>

          {/* Messages */}
          <div style={{flex:1, overflowY:"auto", padding:"24px 28px"}}>
            {msgs.length === 0 ? (
              <div style={{animation:"fadeUp .4s ease"}}>
                <div style={{fontSize:24, fontWeight:700, marginBottom:6}}>
                  {activeTab?.icon} {activeTab?.label}
                </div>
                <div style={{color:"#556", marginBottom:28, fontSize:13, lineHeight:1.7, maxWidth:520}}>
                  Powered by LangChain + Claude Sonnet 4.6 with graph-RAG retrieval.
                  Write actions require your approval before executing.
                </div>
                <div style={{display:"grid", gridTemplateColumns:"repeat(3,1fr)", gap:10, maxWidth:640}}>
                  {STARTERS[tab].map((s,i) => (
                    <button key={i} onClick={() => send(s)} style={{
                      padding:"14px", borderRadius:10, textAlign:"left",
                      border:"1px solid #1c2030", background:"#10131c",
                      color:"#aab", fontFamily:"'DM Sans',sans-serif",
                      fontSize:12, lineHeight:1.5, cursor:"pointer", transition:"border-color .2s",
                    }}
                    onMouseOver={e=>e.currentTarget.style.borderColor=activeTab.color}
                    onMouseOut={e=>e.currentTarget.style.borderColor="#1c2030"}
                    >{s}</button>
                  ))}
                </div>
              </div>
            ) : (
              msgs.map(m => <Bubble key={m.id} msg={m}/>)
            )}
            <div ref={bottomRef}/>
          </div>

          {/* Input bar */}
          <div style={{padding:"14px 24px 18px", borderTop:"1px solid #1c2030", background:"#10131c", flexShrink:0}}>
            <div style={{
              display:"flex", gap:10, alignItems:"flex-end",
              background:"#13161f", border:"1px solid #1c2030",
              borderRadius:12, padding:"10px 14px", transition:"border-color .2s",
            }}
            onFocusCapture={e=>e.currentTarget.style.borderColor=activeTab.color+"80"}
            onBlurCapture={e=>e.currentTarget.style.borderColor="#1c2030"}
            >
              <textarea
                value={input}
                onChange={e=>setInput(e.target.value)}
                onKeyDown={e=>{if(e.key==="Enter"&&!e.shiftKey){e.preventDefault();send(input)}}}
                placeholder={`Ask about ${activeTab?.label.toLowerCase()}…  (Enter to send)`}
                rows={1}
                style={{
                  flex:1, background:"transparent", border:"none", resize:"none",
                  color:"#dde1ef", fontSize:13, lineHeight:1.6,
                  maxHeight:120, overflowY:"auto", outline:"none",
                }}
              />
              <button
                onClick={() => send(input)}
                disabled={busy || !input.trim()}
                style={{
                  padding:"8px 18px", borderRadius:8, border:"none",
                  background: busy ? "#1c2030" : activeTab?.color,
                  color:"#fff", fontFamily:"'DM Sans',sans-serif",
                  fontWeight:600, fontSize:13,
                  cursor: busy ? "not-allowed" : "pointer",
                  flexShrink:0, transition:"background .2s", opacity: busy ? .5 : 1,
                }}
              >
                {busy ? "…" : "Send"}
              </button>
            </div>
            <p style={{marginTop:7, fontSize:11, color:"#2a2e3e", textAlign:"center"}}>
              Write actions (SIU flag, fraud alert) require adjuster approval before executing
            </p>
          </div>
        </main>
      </div>

      <ApprovalModal p={pending} onDecide={handleApproval}/>
    </>
  );
}
