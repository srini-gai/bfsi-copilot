import { useState, useRef, useEffect, useCallback } from "react";

const API  = import.meta.env.VITE_API_URL || "http://localhost:8000";
const WS   = API.replace(/^http/, "ws");

const TABS = [
  { id: "claims", label: "Claims",  icon: "⚖️",  color: "#4f7ef7" },
  { id: "policy", label: "Policy",  icon: "📋",  color: "#2db58a" },
  { id: "fraud",  label: "Fraud",   icon: "🔍",  color: "#e97b3c" },
];

const STARTERS = {
  claims: [
    "Investigate claim CLM-2024-00123 for whiplash",
    "Does this claimant have prior soft-tissue claims?",
    "Should CLM-2024-00123 be referred to SIU?",
  ],
  policy: [
    "Is whiplash covered in year one of the Gold plan?",
    "What are the SIU trigger conditions under §5.3?",
    "Explain the pre-existing condition clause §3.1",
  ],
  fraud: [
    "Score claim CLM-2024-00123 for fraud risk",
    "What indicators triggered on this claim?",
    "Trigger a fraud alert for CLM-2024-00123",
  ],
};

/* ── small components ──────────────────────────────────────────── */

function ToolEvent({ e }) {
  const isStart = e.type === "tool_start";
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
      <span style={{fontWeight:600}}>{e.tool}</span>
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
          whiteSpace:"pre-wrap", wordBreak:"break-word",
        }}>
          {msg.content || (msg.streaming && <span style={{opacity:.45}}>Thinking…</span>)}
          {msg.streaming && <span style={{animation:"blink 1s step-end infinite"}}>▌</span>}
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
  const wsRef     = useRef(null);

  const activeTab = TABS.find(t => t.id === tab);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior:"smooth" });
  }, [msgs]);

  const switchTab = (t) => {
    wsRef.current?.close();
    setTab(t); setMsgs([]); setInput(""); setBusy(false);
  };

  const send = useCallback(async (text) => {
    if (!text.trim() || busy) return;
    const userMsg = { id: Date.now(),     role:"user",      content:text };
    const botId   = Date.now() + 1;
    const botMsg  = { id: botId, role:"assistant", content:"", streaming:true, toolEvents:[], citations:[] };

    setMsgs(m => [...m, userMsg, botMsg]);
    setInput("");
    setBusy(true);

    try {
      const res = await fetch(`${API}/api/chat`, {
        method:"POST",
        headers:{"Content-Type":"application/json"},
        body: JSON.stringify({ message:text, tab }),
      });
      const { session_id } = await res.json();

      const ws = new WebSocket(`${WS}/ws/${session_id}`);
      wsRef.current = ws;

      ws.onmessage = ({ data }) => {
        const ev = JSON.parse(data);

        if (ev.type === "approval_required") {
          setPending({ tool:ev.tool, args:ev.args, key:ev.key });
          return;
        }

        setMsgs(m => m.map(msg => {
          if (msg.id !== botId) return msg;
          if (ev.type === "token")
            return { ...msg, content: msg.content + ev.data };
          if (ev.type === "tool_start" || ev.type === "tool_end")
            return { ...msg, toolEvents: [...msg.toolEvents, ev] };
          if (ev.type === "done" || ev.type === "error")
            return { ...msg, streaming:false };
          return msg;
        }));

        if (ev.type === "done" || ev.type === "error") {
          setBusy(false);
          ws.close();
        }
      };

      ws.onerror = () => {
        setBusy(false);
        setMsgs(m => m.map(msg =>
          msg.id === botId ? {...msg, content:"Connection error.", streaming:false} : msg
        ));
      };
    } catch (err) {
      setBusy(false);
      setMsgs(m => m.map(msg =>
        msg.id === botId ? {...msg, content:`Error: ${err.message}`, streaming:false} : msg
      ));
    }
  }, [tab, busy]);

  const handleApproval = async (approved) => {
    if (!pending) return;
    await fetch(`${API}/api/approve`, {
      method:"POST",
      headers:{"Content-Type":"application/json"},
      body: JSON.stringify({ key:pending.key, approved }),
    });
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
