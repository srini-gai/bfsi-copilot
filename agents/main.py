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
import sys
import uuid
from pathlib import Path

from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

# Make backend root importable when running from project root
sys.path.insert(0, str(Path(__file__).parent.parent))

from agent.langchain_agent import build_agent, rewrite_query
from mcp_servers.tools import approval_queue, get_all_tools, resolve_approval

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s — %(message)s")
log = logging.getLogger("bfsi.api")

app = FastAPI(title="BFSI Copilot API — local dev")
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


class ApprovalRequest(BaseModel):
    key: str
    approved: bool


# ── Health ────────────────────────────────────────────────────────

@app.get("/api/health")
async def health():
    return {"status": "ok", "active_sessions": len(_sessions)}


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

        await session["agent"].ainvoke({"input": message})
    except Exception as exc:
        log.exception("Agent error session=%s", session_id)
        await session["queue"].put({"type": "error", "message": str(exc)})
    finally:
        await session["queue"].put({"type": "done"})


# ── WebSocket stream ──────────────────────────────────────────────

@app.websocket("/ws/{session_id}")
async def ws_stream(ws: WebSocket, session_id: str):
    await ws.accept()
    session = _sessions.get(session_id)
    if not session:
        await ws.close(code=1008)
        return

    queue: asyncio.Queue = session["queue"]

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
            if event["type"] in ("done", "error"):
                break
    except WebSocketDisconnect:
        log.info("WS disconnect session=%s", session_id)
    finally:
        _sessions.pop(session_id, None)


# ── Approval ──────────────────────────────────────────────────────

@app.post("/api/approve")
async def handle_approval(req: ApprovalRequest):
    resolve_approval(req.key, req.approved)
    return {"ok": True}
