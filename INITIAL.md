# INITIAL.md - BFSI Copilot

> Fill this out, then run `/generate-prp INITIAL.md`

---

## PRODUCT

**Name:** BFSI Copilot

**Description:**
An AI-powered chatbot for insurance claim adjusters, policy analysts, and fraud
investigators. Three modules in one interface — Claims Investigation, Policy Q&A,
and Fraud Detection. Powered by LangChain + Claude Sonnet 4.6 with Graph-RAG
retrieval (FAISS + Neo4j), MCP tool servers per domain, and an n8n connector
layer for Slack alerts and case management automation.
Write actions (SIU flagging, fraud alerts) require explicit adjuster approval
before executing — human-in-the-loop is a first-class feature, not an afterthought.

**Type:** Internal Tool / AI Copilot

---

## TECH STACK

| Layer       | Choice                                      |
|-------------|---------------------------------------------|
| Backend     | FastAPI + Python 3.11+                      |
| Frontend    | React + Vite (JSX — no TypeScript for speed)|
| Database    | PostgreSQL (audit log) + FAISS (vectors)    |
| Graph       | Neo4j Aura (entity knowledge graph)         |
| Agent       | LangChain + Claude Sonnet 4.6               |
| Extraction  | Claude Haiku 4.5 (query rewrite)            |
| Embeddings  | Voyage voyage-3 (1024-dim)                  |
| Auth        | JWT (single-user local dev, multi later)    |
| UI          | Custom CSS — dark BFSI theme, no UI library |
| Payments    | None                                        |
| Automation  | n8n (optional, local desktop)               |

---

## MODULES

---

### Module 1: Authentication (Built-in)

**Models:** User, Session

**Endpoints:**
- POST /auth/login
- POST /auth/logout
- GET  /auth/me

**Pages:** /login

**Notes:** Single-user for local dev. JWT token stored in localStorage.
Expand to multi-user when moving to VPS.

---

### Module 2: Claims Investigation

**Description:**
Adjuster pastes a claim ID or describes a claim scenario. The LangChain agent
calls `get_claim` and `get_claimant_history` via MCP tools, reasons across
both, and returns a grounded answer with tool call trace visible in the UI.
`flag_siu` is a write tool — requires approval modal before executing.

**Models:**
```
ClaimAuditLog:
  - id
  - session_id (FK → Session)
  - claim_id: str
  - tool_called: str
  - tool_args: JSON
  - tool_result: JSON
  - approved: bool | None
  - created_at
```

**MCP Tools (backend/mcp_servers/tools.py):**
```
get_claim(claim_id)              → claim status, type, ICD codes, amounts
get_claimant_history(claimant_id, years)  → prior claims, risk note
flag_siu(claim_id, reason)       → WRITE — requires approval
```

**Endpoints:**
```
POST /api/chat                   → start agent turn, returns session_id
WS   /ws/{session_id}            → stream tokens + tool events
POST /api/approve                → adjuster approves/rejects write action
GET  /api/audit/{session_id}     → retrieve audit trail for a session
```

**Pages:**
```
/ (tab: Claims)                  → chat interface, tool trace panel
```

---

### Module 3: Policy Q&A

**Description:**
Adjuster asks a coverage or exclusion question in natural language.
The agent calls `search_policy_chunks` (FAISS vector search over ingested PDFs)
followed by `get_policy_entity` (Neo4j graph lookup for related clauses).
Returns a grounded answer with expandable citation cards per chunk.
Graph-RAG: vector search → entity extraction → 1-hop graph expansion → answer.

**Models:**
```
IngestedDocument:
  - id
  - filename: str
  - source_type: str       # policy | sop | circular | icd
  - ingested_at
  - chunk_count: int
  - status: str            # pending | complete | failed
```

**MCP Tools:**
```
search_policy_chunks(query, top_k)     → FAISS vector search, returns passages
get_policy_entity(name)                → Neo4j entity + related clauses
graph_rag_answer(question, top_k)      → one-shot RAG answer with citations
```

**Endpoints:**
```
POST /api/ingest                 → ingest a PDF into FAISS + Neo4j
GET  /api/documents              → list ingested documents
DELETE /api/documents/{id}       → remove a document and its chunks
GET  /api/documents/{id}/status  → check ingestion progress
```

**Pages:**
```
/ (tab: Policy)                  → chat interface with citation cards
/documents                       → upload and manage PDFs
```

**BFSI document sources (public, use for testing):**
```
- IRDAI health insurance circulars (irdai.gov.in)
- Standard individual health insurance policy wording (IRDAI mandated)
- ICD-10 Chapter XIX (S00-T98) injury codes
- Claims settlement SOP (internal — write your own stub)
```

---

### Module 4: Fraud Detection

**Description:**
Adjuster asks to score a claim or map a claimant network.
The agent calls `score_claim_fraud` (ML-style scorer, returns 0-1 risk + indicators).
If score > 0.80, agent may call `trigger_fraud_alert` — this fires an n8n webhook
that routes to Slack and creates a case management ticket.
`trigger_fraud_alert` is a write tool — requires approval modal.

**Models:**
```
FraudAlert:
  - id
  - claim_id: str
  - fraud_score: float
  - risk_level: str        # HIGH | MEDIUM | LOW
  - indicators: JSON
  - alert_sent: bool
  - n8n_response: JSON | None
  - adjuster_approved: bool
  - created_at
```

**MCP Tools:**
```
score_claim_fraud(claim_id, claimant_id)   → fraud score + indicators
trigger_fraud_alert(claim_id, score, reason) → WRITE — fires n8n webhook
```

**Endpoints:**
```
POST /api/n8n/callback           → n8n posts status back after workflow runs
GET  /api/n8n/events             → UI polls for n8n status badges
GET  /api/fraud/alerts           → list all fraud alerts for this session
```

**Pages:**
```
/ (tab: Fraud)                   → chat interface with risk score cards
```

---

### Module 5: Agent Core (LangChain + Claude)

**Description:**
The LangChain AgentExecutor with Claude Sonnet 4.6. This is not a UI module —
it is the shared brain that all three tabs route through. Streaming via
AsyncCallbackHandler → asyncio.Queue → WebSocket → React UI.
Haiku 4.5 rewrites every query before retrieval (cheap, fast).
MAX_ITERATIONS=8 caps runaway loops. ConversationBufferWindowMemory (k=10).

**Files (already written — do not regenerate):**
```
backend/agent/langchain_agent.py    ← LangChain agent, StreamingCallback
backend/mcp_servers/tools.py        ← all 8 tools, approval gate
backend/config.py                   ← pydantic-settings reads .env
backend/api/main.py                 ← FastAPI, WebSocket, approve endpoint
frontend/src/App.jsx                ← React chat UI, three tabs
```

**Instruction to Claude Code:**
These files are the source of truth. Do not overwrite them.
Reference them when building the database models and any missing scaffolding.

---

### Module 6: Knowledge Graph Ingestion (kg_rag.py)

**Description:**
Offline ingestion pipeline. PDFs → chunks → FAISS embeddings → Neo4j entities.
Already built as kg_rag.py (v2 FAISS variant). The Policy Q&A module's
`search_policy_chunks` tool calls into this.

**Files (already written — do not regenerate):**
```
backend/kg_rag.py                   ← ingest + retrieve, FAISS + Neo4j
```

**CLI:**
```bash
python kg_rag.py ingest path/to/policy.pdf
python kg_rag.py ask "Is whiplash covered in year one?"
```

---

## MVP SCOPE

Must Have:
- [x] Three-tab chat UI (Claims, Policy, Fraud)
- [x] LangChain + Claude Sonnet 4.6 agent with streaming
- [x] 8 MCP tools across 3 domains
- [x] Approval modal for write tools
- [x] Tool call trace panel in UI
- [x] FAISS vector search + Neo4j graph expansion
- [ ] PostgreSQL audit log (ClaimAuditLog, FraudAlert tables)
- [ ] Document upload + ingestion UI (/documents page)
- [ ] Citation card population from real chunk results
- [ ] Langfuse tracing on StreamingCallback

Should Have:
- [ ] n8n fraud alert workflow (import JSON, configure Slack)
- [ ] Conversation history persisted to SQLite/Postgres per session
- [ ] Eval harness — 30 golden Q&A pairs per tab

Nice to Have:
- [ ] AutoGen swap option (30-min README explains how)
- [ ] VPS deploy (promote to Hostinger KVM2 when ready)
- [ ] Multi-user auth with role-based tool permissions

---

## ACCEPTANCE CRITERIA

- [ ] Adjuster can ask a claims question and see tool trace + grounded answer
- [ ] Policy Q&A returns answers citing specific PDF chunks with scores
- [ ] Fraud scoring returns risk level + indicators
- [ ] Write tools (flag_siu, trigger_fraud_alert) show approval modal before executing
- [ ] All tool calls are logged to ClaimAuditLog / FraudAlert tables
- [ ] Document upload ingests a PDF and makes it searchable in Policy tab
- [ ] Backend starts with: `uvicorn api.main:app --reload --port 8000`
- [ ] Frontend starts with: `npm run dev` from frontend/
- [ ] No secrets hardcoded — everything in .env

---

## ENVIRONMENT VARIABLES

```env
# Required
ANTHROPIC_API_KEY=sk-ant-...
VOYAGE_API_KEY=pa-...

# Neo4j (Aura free works)
NEO4J_URI=neo4j+s://<id>.databases.neo4j.io
NEO4J_USERNAME=neo4j
NEO4J_PASSWORD=...

# Postgres (local)
DATABASE_URL=postgresql://bfsi:password@localhost:5432/bfsi

# Local dev
BFSI_AUTO_APPROVE=1       # set 0 to test approval modal
KG_INDEX_DIR=./.kg_index  # FAISS index location
PORT=8000

# Optional
N8N_WEBHOOK_URL=http://localhost:5678/webhook/fraud-alert
VITE_API_URL=http://localhost:8000
```

---

## FOLDER STRUCTURE

```
bfsi-copilot/
├── CLAUDE.md                      ← from template, copied as-is
├── INITIAL.md                     ← this file
├── agents/                        ← from template, copied as-is
│   ├── ORCHESTRATOR.md
│   ├── backend-agent.md
│   ├── database-agent.md
│   └── frontend-agent.md
├── skills/                        ← from template, copied as-is
│   ├── BACKEND.md
│   ├── DATABASE.md
│   ├── DEPLOYMENT.md
│   ├── FRONTEND.md
│   └── TESTING.md
├── .claude/commands/              ← from template, copied as-is
│   ├── generate-prp.md
│   └── execute-prp.md
├── PRPs/                          ← generated by /generate-prp
│   └── bfsi-copilot-prp.md
├── backend/
│   ├── config.py                  ← GENERATED (do not overwrite)
│   ├── kg_rag.py                  ← GENERATED (do not overwrite)
│   ├── requirements.txt
│   ├── agent/
│   │   └── langchain_agent.py     ← GENERATED (do not overwrite)
│   ├── mcp_servers/
│   │   └── tools.py               ← GENERATED (do not overwrite)
│   ├── api/
│   │   └── main.py                ← GENERATED (do not overwrite)
│   └── app/
│       ├── models/                ← DATABASE-AGENT creates these
│       ├── schemas/               ← BACKEND-AGENT creates these
│       ├── routers/               ← BACKEND-AGENT creates these
│       └── services/              ← BACKEND-AGENT creates these
├── frontend/
│   ├── package.json
│   ├── vite.config.js
│   ├── index.html
│   └── src/
│       ├── main.jsx
│       ├── App.jsx                ← GENERATED (do not overwrite)
│       └── components/            ← FRONTEND-AGENT adds here
└── .env.example
```

---

## RUN

```bash
/generate-prp INITIAL.md
/execute-prp PRPs/bfsi-copilot-prp.md
```
