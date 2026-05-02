# BFSI Copilot

> AI-powered assistant for insurance claim adjusters, policy analysts, and fraud investigators.
> Three modules. One interface. Human-in-the-loop by design.

**Stack:** LangChain · Claude Sonnet 4.6 · Graph-RAG (FAISS + Neo4j) · MCP tool servers · n8n · FastAPI · React

---

## What it does

| Module | What the agent does |
|--------|---------------------|
| **Claims** | Looks up a claim, pulls claimant history, checks §5.3 SIU criteria, flags if warranted |
| **Policy Q&A** | Vector-searches ingested policy PDFs, expands via Neo4j graph, returns grounded answers with citation cards |
| **Fraud Detection** | Scores a claim 0–1, identifies risk indicators, fires an n8n webhook to Slack + case management if score > 0.80 |

Write actions (SIU flag, fraud alert) surface an **approval modal** before executing — the adjuster stays in control.

---

## Architecture

```
┌─────────────────────────────────────────────────────────────┐
│  React UI  (Vite · dark BFSI theme · ReactMarkdown)        │
│  Claims tab │ Policy tab │ Fraud tab │ Approval modal       │
└───────────────────────┬─────────────────────────────────────┘
                        │ POST /api/chat/sync  (+ history)
┌───────────────────────▼─────────────────────────────────────┐
│  FastAPI  (backend/api/main.py)                             │
│  /api/chat/sync  /api/approve  /api/n8n/callback            │
└───────────────────────┬─────────────────────────────────────┘
                        │
┌───────────────────────▼─────────────────────────────────────┐
│  LangChain AgentExecutor                                    │
│  Model: Claude Sonnet 4.6   Query rewrite: Haiku 4.5        │
│  Memory: ConversationBufferWindowMemory (k=10)              │
│  Max iterations: 15                                         │
└──────┬──────────┬──────────┬──────────┬──────────┬──────────┘
       │          │          │          │          │
   get_claim  get_claimant  flag_siu  score_claim  trigger_fraud
              _history               _fraud        _alert
                    │                                   │
              FAISS + Neo4j                         n8n webhook
              (Graph-RAG)                         → Slack / CRM
```

---

## Quick start

### Prerequisites

- Python 3.11+
- Node 18+
- An Anthropic API key (`sk-ant-...`)
- Neo4j Aura free tier (optional — stubs work without it)

### 1 — Clone and configure

```bash
git clone https://github.com/srini-gai/bfsi-copilot.git
cd bfsi-copilot

cp .env.example .env
# Edit .env — only ANTHROPIC_API_KEY is required to start
```

### 2 — Backend

```bash
# Windows
python -m venv .venv && .venv\Scripts\activate

# macOS / Linux
python -m venv .venv && source .venv/bin/activate

pip install -r backend/requirements.txt

cd backend
uvicorn api.main:app --reload --port 8000
```

API live at `http://localhost:8000` — check `http://localhost:8000/api/health`

### 3 — Frontend

```bash
cd frontend
npm install
npm run dev
```

UI live at `http://localhost:5173`

---

## Environment variables

```env
# Required
ANTHROPIC_API_KEY=sk-ant-...

# Optional — stubs work fine without these
VOYAGE_API_KEY=pa-...
NEO4J_URI=neo4j+s://<id>.databases.neo4j.io
NEO4J_USERNAME=neo4j
NEO4J_PASSWORD=...
DATABASE_URL=sqlite:///./bfsi.db      # or postgresql://...
N8N_WEBHOOK_URL=http://localhost:5678/webhook/fraud-alert
VITE_API_URL=http://localhost:8000

# Dev flags
BFSI_AUTO_APPROVE=1   # set to 0 to test the approval modal
KG_INDEX_DIR=./.kg_index
```

---

## Project structure

```
bfsi-copilot/
├── backend/
│   ├── api/
│   │   └── main.py              FastAPI: sync chat, approvals, n8n callback
│   ├── agent/
│   │   └── langchain_agent.py   LangChain agent + StreamingCallback + Haiku rewriter
│   ├── mcp_servers/
│   │   └── tools.py             8 MCP tools across Claims · Policy · Fraud
│   ├── app/
│   │   ├── models/              SQLAlchemy: ClaimAuditLog, FraudAlert, IngestedDocument
│   │   ├── routers/             audit, documents
│   │   └── services/            audit_service, ingest_service
│   ├── kg_rag.py                FAISS + Neo4j Graph-RAG pipeline
│   ├── config.py                pydantic-settings (.env reader)
│   └── requirements.txt
├── frontend/
│   └── src/
│       ├── App.jsx              Chat UI: tabs, bubbles, tool trace, approval modal
│       ├── AppWrapper.jsx       Nav: Copilot ↔ Documents pages
│       └── pages/
│           └── Documents.jsx    PDF upload + ingestion status
├── n8n/
│   └── fraud_alert_workflow_slack.json   Import this into n8n
├── skills/                      Agent skill docs
├── .env.example
└── README.md
```

---

## MCP tools

| Tool | Type | Description |
|------|------|-------------|
| `get_claim` | Read | Claim status, ICD codes, amounts |
| `get_claimant_history` | Read | Prior claims, repeat-pattern detection |
| `flag_siu` | **Write** | Flag claim for SIU review |
| `search_policy_chunks` | Read | FAISS vector search over policy PDFs |
| `get_policy_entity` | Read | Neo4j entity lookup (ICD codes, clauses) |
| `graph_rag_answer` | Read | One-shot RAG answer with citations |
| `score_claim_fraud` | Read | 0–1 fraud risk score + indicators |
| `trigger_fraud_alert` | **Write** | Fire n8n webhook → Slack + case management |

Write tools call `_request_approval()` — with `BFSI_AUTO_APPROVE=0` the UI shows a modal and waits for the adjuster before executing.

---

## Ingest your own policy documents

```bash
cd backend
python kg_rag.py ingest path/to/gold_plan_policy.pdf
python kg_rag.py ingest path/to/claims_sop.pdf
python kg_rag.py ask "Is whiplash covered in year one?"
```

Or use the Documents UI at `http://localhost:5173/documents`.

---

## n8n fraud alert workflow

1. Download [n8n Desktop](https://n8n.io/get-started/)
2. Go to **Workflows → Import** → select `n8n/fraud_alert_workflow_slack.json`
3. Add a Slack credential named **"Slack account"** (OAuth2)
4. Create `#fraud-critical` and `#fraud-review` channels in your Slack workspace
5. Activate the workflow
6. Set `BFSI_AUTO_APPROVE=0` in `.env` and restart the backend

The flow: `fraud-alert webhook` → route by score → Slack message → `POST /api/n8n/callback` (updates `FraudAlert` table)

---

## Audit trail

Every tool call is logged to `ClaimAuditLog`. Every fraud alert is persisted to `FraudAlert` (including the n8n callback response). Query via:

```
GET /api/audit/{session_id}
GET /api/fraud/alerts
```

---

## Swap the agent framework (30 min)

The tools, API, and UI are framework-agnostic. To swap LangChain for AutoGen, only `backend/agent/langchain_agent.py` changes — replace `build_agent()` with an AutoGen `AssistantAgent` registered with the same 8 tools. Everything else stays identical.

---

## Roadmap

- [ ] Citation card population from real FAISS chunk results
- [ ] Langfuse tracing on `StreamingCallback`
- [ ] Eval harness — 30 golden Q&A pairs per tab
- [ ] Multi-user auth with role-based tool permissions
- [ ] VPS deploy (Hostinger KVM2 + nginx + systemd)

---

## License

MIT
