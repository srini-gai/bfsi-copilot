"""
FastAPI gateway — local dev edition.

No Redis, no Postgres, no Docker.
Sessions are in-memory dicts.
Runs with: uvicorn api.main:app --reload --port 8000

Endpoints:
  POST /api/chat              start turn → returns session_id
  WS   /ws/{session_id}      stream tokens + tool events
  POST /api/approve           adjuster approves/rejects a write
  GET  /api/health            uptime check
"""
from __future__ import annotations

import asyncio
import logging
import os
import sys
import uuid
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import Depends, FastAPI, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from sqlalchemy.orm import Session

# Make backend root importable regardless of working directory
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))          # backend/api
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))  # backend/

from agent.langchain_agent import build_agent, rewrite_query
from mcp_servers.tools import approval_queue, get_all_tools, resolve_approval

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s — %(message)s")
log = logging.getLogger("bfsi.api")


@asynccontextmanager
async def lifespan(app: FastAPI):
    from app.database import create_all
    from app.startup import validate_env
    validate_env()
    create_all()
    log.info("BFSI Copilot API ready")
    yield


app = FastAPI(title="BFSI Copilot API — local dev", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# In-memory session store: session_id → {agent, queue}
_sessions: dict[str, dict] = {}


# ── Request / response models ─────────────────────────────────────

class ChatRequest(BaseModel):
    message: str
    tab: str = "claims"
    session_id: str | None = None
    history: list = []


class ApprovalRequest(BaseModel):
    key: str
    approved: bool


# ── Health ────────────────────────────────────────────────────────

@app.get("/api/health")
async def health():
    from sqlalchemy import text
    from app.database import engine
    from app.models.base import Base
    import importlib

    db_status = "connected"
    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
    except Exception:
        db_status = "error"

    faiss_status = "not_loaded"
    try:
        kg = importlib.import_module("kg_rag")
        if hasattr(kg, "get_store"):
            kg.get_store()
        faiss_status = "loaded"
    except Exception:
        pass

    tables = sorted(Base.metadata.tables.keys())

    return {
        "status": "ok",
        "active_sessions": len(_sessions),
        "db": db_status,
        "faiss_index": faiss_status,
        "tables": tables,
    }


# ── Chat ──────────────────────────────────────────────────────────

@app.post("/api/chat")
async def start_chat(req: ChatRequest):
    """
    Creates (or reuses) a session, kicks off the agent in the background.
    Client connects via WebSocket to receive the stream.
    """
    session_id = req.session_id or str(uuid.uuid4())
    queue: asyncio.Queue = asyncio.Queue()

    # Build a fresh agent with its own streaming queue
    tools = get_all_tools()
    agent = build_agent(tools, queue)

    _sessions[session_id] = {"agent": agent, "queue": queue, "tab": req.tab}

    asyncio.create_task(_run(session_id, req.message, req.tab))
    return {"session_id": session_id}


async def _run(session_id: str, message: str, tab: str) -> None:
    session = _sessions.get(session_id)
    if not session:
        return
    try:
        # Cheap Haiku rewrite (fire-and-forget — result logged, not awaited into prompt)
        rewritten = await rewrite_query(message, tab)
        log.info("Rewrite → %s", rewritten)

        result = await session["agent"].ainvoke({"input": message})
        # Fallback: if streaming callback didn't fire, push the full answer
        output = result.get("output", "")
        if output:
            await session["queue"].put({"type": "token", "data": output})
    except Exception as exc:
        log.exception("Agent error session=%s", session_id)
        await session["queue"].put({"type": "error", "message": str(exc)})
    finally:
        await session["queue"].put({"type": "done"})


# ── Audit helper (used by WS stream) ─────────────────────────────

from app.database import SessionLocal, get_db  # noqa: E402
from app.services import audit_service as _audit_svc  # noqa: E402


def _write_audit(session_id: str, tool_name: str, output: str) -> None:
    """Write a ClaimAuditLog row synchronously. Fast enough for local SQLite."""
    import json as _json
    claim_id = ""
    result: object = output
    try:
        parsed = _json.loads(output) if isinstance(output, str) else output
        if isinstance(parsed, dict):
            claim_id = parsed.get("claim_id", "")
        result = parsed
    except Exception:
        pass
    db = SessionLocal()
    try:
        _audit_svc.log_tool_call(
            db=db,
            session_id=session_id,
            claim_id=claim_id,
            tool_called=tool_name,
            tool_args=None,
            tool_result=result,
        )
    except Exception as exc:
        log.warning("Audit write failed: %s", exc)
    finally:
        db.close()


# ── WebSocket stream ──────────────────────────────────────────────

@app.websocket("/ws/{session_id}")
async def ws_stream(ws: WebSocket, session_id: str):
    await ws.accept()
    session = _sessions.get(session_id)
    if not session:
        await ws.close(code=1008)
        return

    queue: asyncio.Queue = session["queue"]
    _cur_tool: str = "unknown"  # tracks the most recent tool_start name

    # Also forward any pending approval requests to the UI
    async def _forward_approvals():
        while True:
            try:
                item = approval_queue.get_nowait()
                await ws.send_json({"type": "approval_required", **item})
            except asyncio.QueueEmpty:
                break

    try:
        while True:
            await _forward_approvals()
            try:
                event = await asyncio.wait_for(queue.get(), timeout=0.1)
            except asyncio.TimeoutError:
                continue

            await ws.send_json(event)

            # Audit tool calls: pair tool_start name with tool_end output
            if event["type"] == "tool_start":
                _cur_tool = event.get("tool", "unknown")
            elif event["type"] == "tool_end":
                _write_audit(session_id, _cur_tool, event.get("output", ""))

            if event["type"] in ("done", "error"):
                break
    except WebSocketDisconnect:
        log.info("WS disconnect session=%s", session_id)
    finally:
        _sessions.pop(session_id, None)


# ── Synchronous chat (fallback — no WebSocket needed) ────────────

@app.post("/api/chat/sync")
async def chat_sync(req: ChatRequest):
    """Synchronous endpoint — waits for agent to finish, returns full response."""
    queue: asyncio.Queue = asyncio.Queue()
    tools = get_all_tools()
    agent = build_agent(tools, queue)

    rewritten = await rewrite_query(req.message, req.tab)

    # Fast path for policy tab — avoids agent overhead
    if req.tab == "policy":
        from mcp_servers.tools import _graph_rag_answer
        import json
        rag_result = json.loads(_graph_rag_answer(req.message, top_k=5))
        if rag_result.get("answer") and "unavailable" not in rag_result["answer"]:
            return {
                "output": rag_result["answer"],
                "tool_events": [{"type": "tool_start", "tool": "graph_rag_answer", "input": req.message}],
                "rewritten": {"retrieval_query": req.message, "domain": "policy"},
            }
    # Fall through to full agent for other tabs

    # Build context-aware message with conversation history
    history_text = ""
    if req.history and len(req.history) > 1:
        history_text = "\n\nPrevious conversation:\n"
        for h in req.history[:-1]:  # exclude the current message
            role = "Adjuster" if h["role"] == "user" else "Assistant"
            content = h.get("content", "")[:500] if h.get("content") else ""
            if content:
                history_text += f"{role}: {content}\n"

    full_message = req.message
    if history_text:
        full_message = f"{history_text}\nCurrent message: {req.message}"

    result = await agent.ainvoke({"input": full_message})

    tool_events: list[dict] = []
    while not queue.empty():
        try:
            event = queue.get_nowait()
            if event["type"] in ("tool_start", "tool_end"):
                tool_events.append(event)
        except Exception:
            break

    pending_approvals: list[dict] = []
    while not approval_queue.empty():
        try:
            item = approval_queue.get_nowait()
            pending_approvals.append(item)
        except Exception:
            break

    output = result.get("output", "")

    # If output is empty, extract from intermediate steps
    if not output:
        steps = result.get("intermediate_steps", [])
        if steps:
            last_step = steps[-1]
            if isinstance(last_step, tuple) and len(last_step) > 1:
                output = str(last_step[1])

    if not output:
        output = "I retrieved the policy information but could not compose a final answer. Please try asking again."

    # Ensure output is always a string
    if not isinstance(output, str):
        if isinstance(output, list):
            output = "".join(
                item.get("text", "") if isinstance(item, dict)
                else str(item) for item in output
            )
        elif isinstance(output, dict):
            output = output.get("text", str(output))
        else:
            output = str(output)

    return {
        "output": output,
        "tool_events": tool_events,
        "rewritten": rewritten,
        "pending_approvals": pending_approvals,
    }


# ── Execute approved tool ─────────────────────────────────────────

@app.post("/api/execute-approved")
async def execute_approved(req: dict):
    """Execute a previously approved tool action."""
    tool_name = req.get("tool")
    args = req.get("args", {})
    key = req.get("key")

    resolve_approval(key, True)

    from mcp_servers.tools import TOOL_REGISTRY
    fn = TOOL_REGISTRY.get(tool_name)
    if not fn:
        return {"error": f"unknown tool: {tool_name}"}
    try:
        result = await fn(**args) if asyncio.iscoroutinefunction(fn) else fn(**args)
        return {"result": result, "tool": tool_name}
    except Exception as e:
        return {"error": str(e)}


# ── n8n callback ─────────────────────────────────────────────────

@app.post("/api/n8n/callback")
async def n8n_callback(payload: dict, db: Session = Depends(get_db)):
    """n8n posts status back here after processing a fraud alert."""
    log.info("n8n callback received: %s", payload)

    claim_id = payload.get("claim_id", "")
    alert_level = payload.get("alert_level", "")

    if claim_id:
        from app.models.audit import FraudAlert
        alert = db.query(FraudAlert).filter(
            FraudAlert.claim_id == claim_id
        ).order_by(FraudAlert.created_at.desc()).first()

        if alert:
            alert.alert_sent = True
            alert.n8n_response = payload
            db.commit()
            log.info("FraudAlert updated for claim %s", claim_id)

    return {"received": True, "claim_id": claim_id}


# ── Approval ──────────────────────────────────────────────────────

@app.post("/api/approve")
async def handle_approval(req: ApprovalRequest):
    resolve_approval(req.key, req.approved)
    return {"ok": True}


# ── Routers ───────────────────────────────────────────────────────

from app.routers import audit, documents  # noqa: E402
app.include_router(audit.router)
app.include_router(documents.router)
