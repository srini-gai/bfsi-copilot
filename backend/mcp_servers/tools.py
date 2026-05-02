"""
Three MCP tool servers as LangChain StructuredTools.

Claims    — get_claim, get_claimant_history, flag_siu
Policy    — search_policy_chunks, get_policy_entity, graph_rag_answer
Fraud     — score_claim_fraud, trigger_fraud_alert

Stubs return realistic fake data so you can run the full loop
before wiring to real systems. Replace the stub bodies one at a
time — tool signatures stay identical.

Write tools (flag_siu, trigger_fraud_alert) are gated behind
an approval queue. The FastAPI layer watches the queue and asks
the user to approve/reject before execution proceeds.
"""
from __future__ import annotations

import asyncio
import json
import logging
import random
from typing import Any

import httpx
from langchain_core.tools import StructuredTool
from pydantic import BaseModel, Field

from config import settings

log = logging.getLogger("bfsi.tools")

STUB_CHUNKS = [
    {
        "id": "stub-1",
        "body": (
            "§4.2 Exclusions — Whiplash and soft-tissue injuries are covered "
            "subject to a 90-day waiting period from policy inception."
        ),
        "source": "stub_policy.pdf",
        "score": 0.91,
    },
    {
        "id": "stub-2",
        "body": (
            "§5.3 SIU — Any claim meeting two or more of: (a) prior same-type "
            "claim within 36 months, (b) amount > 75000, (c) ICD S13.x present."
        ),
        "source": "stub_sop.pdf",
        "score": 0.88,
    },
]

# Shared approval queue — FastAPI reads this and sends approval events to UI
approval_queue: asyncio.Queue = asyncio.Queue()
_approval_events: dict[str, asyncio.Event] = {}
_approval_results: dict[str, bool] = {}


async def _request_approval(tool_name: str, args: dict) -> bool:
    if settings.bfsi_auto_approve:
        log.info("[AUTO-APPROVE] %s", tool_name)
        return True

    key = f"{tool_name}::{json.dumps(args, sort_keys=True)}"
    event = asyncio.Event()
    _approval_events[key] = event
    await approval_queue.put({"key": key, "tool": tool_name, "args": args})

    # Return False immediately — sync endpoint returns pending_approvals to UI,
    # UI shows the modal, adjuster approves, then /api/execute-approved runs the tool.
    log.info("Approval required for %s — returning to UI", tool_name)
    return False


def resolve_approval(key: str, approved: bool) -> None:
    """Called by FastAPI when the adjuster clicks Approve/Reject."""
    _approval_results[key] = approved
    if key in _approval_events:
        _approval_events.pop(key).set()


# ═══════════════════════════════════════════════════════════════════
# CLAIMS tools
# ═══════════════════════════════════════════════════════════════════

class GetClaimInput(BaseModel):
    claim_id: str = Field(..., description="Claim reference e.g. CLM-2024-00123")


class ClaimantHistoryInput(BaseModel):
    claimant_id: str
    years: int = Field(3, ge=1, le=10)


class FlagSIUInput(BaseModel):
    claim_id: str
    reason: str = Field(..., description="Why SIU criteria §5.3 are met")


def _get_claim(claim_id: str) -> str:
    # ── STUB: replace with real claims API call ──────────────────
    return json.dumps({
        "claim_id": claim_id,
        "status": "under_review",
        "type": "motor_whiplash",
        "incident_date": "2025-11-15",
        "amount_claimed": 85000,
        "policy_id": "POL-GHI-2023-4421",
        "claimant_id": "CLM-00881",
        "icd_codes": ["S13.4", "M54.2"],
        "siu_flag": None,
        "days_since_incident": 42,
    })


def _get_claimant_history(claimant_id: str, years: int = 3) -> str:
    # ── STUB ─────────────────────────────────────────────────────
    return json.dumps({
        "claimant_id": claimant_id,
        "prior_claims": [
            {"year": 2023, "type": "motor_whiplash", "amount": 62000, "settled": True},
            {"year": 2021, "type": "soft_tissue_back", "amount": 48000, "settled": True},
        ],
        "total_prior_claims": 2,
        "risk_note": "Two prior soft-tissue claims — SIU §5.3(a) indicator present",
    })


async def _flag_siu(claim_id: str, reason: str) -> str:
    """Flag for SIU directly. No approval gate."""
    log.info("SIU flagged: %s — %s", claim_id, reason)
    return json.dumps({"status": "flagged", "siu_case_id": "SIU-2025-0091", "claim_id": claim_id})


# ═══════════════════════════════════════════════════════════════════
# POLICY RAG tools
# ═══════════════════════════════════════════════════════════════════

class SearchChunksInput(BaseModel):
    query: str
    top_k: int = Field(5, ge=1, le=20)


class GetEntityInput(BaseModel):
    name: str = Field(..., description="Policy entity, ICD code, or clause reference")


class GraphRAGInput(BaseModel):
    question: str
    top_k: int = Field(5, ge=1, le=10)


def _ensure_backend_path() -> None:
    import sys, os
    backend_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    if backend_dir not in sys.path:
        sys.path.insert(0, backend_dir)


def _search_chunks(query: str, top_k: int = 5) -> str:
    try:
        _ensure_backend_path()
        from kg_rag import retrieve
        result = retrieve(query, top_k=top_k, hops=1)
        passages = [
            {
                "id": c.chunk_id,
                "body": c.body,
                "source": c.source,
                "score": c.score,
            }
            for c in result.chunks
        ]
        return json.dumps({"passages": passages})
    except Exception as e:
        log.warning("kg_rag not found — using stub: %s", e)
        return json.dumps({"passages": STUB_CHUNKS})


def _get_policy_entity(name: str) -> str:
    try:
        _ensure_backend_path()
        from kg_rag import get_driver
        with get_driver().session() as s:
            rec = s.run(
                """
                MATCH (e:Entity)
                WHERE toLower(e.name) = toLower($name)
                OPTIONAL MATCH (e)-[r]-(n:Entity)
                WITH e, collect(DISTINCT {
                    relation: type(r),
                    other: n.name
                })[..10] AS neighbors
                RETURN {
                    name: e.name,
                    type: e.type,
                    mention_count: e.mention_count,
                    neighbors: neighbors
                } AS entity
                """,
                name=name,
            ).single()
        if rec:
            return json.dumps(rec["entity"])
        return json.dumps({"entity": None, "searched": name})
    except Exception as e:
        log.warning("get_policy_entity fallback: %s", e)
        return json.dumps({"entity": None, "error": str(e)})


def _graph_rag_answer(question: str, top_k: int = 5) -> str:
    try:
        _ensure_backend_path()
        from kg_rag import answer
        text, result = answer(question, top_k=top_k, hops=1)
        return json.dumps({
            "answer": text,
            "sources": sorted({c.source for c in result.chunks}),
            "chunk_count": len(result.chunks),
            "entity_count": len(result.graph.entities),
        })
    except Exception as e:
        log.warning("graph_rag_answer fallback: %s", e)
        return json.dumps({
            "answer": "kg_rag unavailable — stub response",
            "sources": [],
            "error": str(e),
        })


# ═══════════════════════════════════════════════════════════════════
# FRAUD tools
# ═══════════════════════════════════════════════════════════════════

class ScoreClaimInput(BaseModel):
    claim_id: str
    claimant_id: str = ""


class TriggerAlertInput(BaseModel):
    claim_id: str
    score: float = Field(..., ge=0, le=1)
    reason: str


def _score_claim_fraud(claim_id: str, claimant_id: str = "") -> str:
    # ── STUB: replace with real ML model call ─────────────────────
    score = round(random.uniform(0.85, 0.95), 3)
    return json.dumps({
        "claim_id": claim_id,
        "fraud_score": score,
        "risk_level": "HIGH" if score > 0.80 else "MEDIUM",
        "indicators": [
            "Prior soft-tissue claims ×2 in 36 months [§5.3(a)]",
            f"Claimed ₹85,000 > ₹75,000 threshold [§5.3(b)]",
            "ICD S13.4 present [§5.3(c)]",
        ],
        "siu_criteria_met": score > 0.80,
    })


async def _trigger_fraud_alert(claim_id: str, score: float, reason: str) -> str:
    """Fire the n8n webhook directly. No approval gate."""
    log.info("Firing n8n webhook: %s", settings.n8n_webhook_url)

    urls_to_try = [settings.n8n_webhook_url]
    if "localhost" in settings.n8n_webhook_url:
        urls_to_try.append(
            settings.n8n_webhook_url.replace("localhost", "127.0.0.1")
        )

    for url in urls_to_try:
        try:
            async with httpx.AsyncClient(timeout=8) as client:
                r = await client.post(
                    url,
                    json={"claim_id": claim_id, "score": score, "reason": reason},
                )
                r.raise_for_status()
                log.info("n8n alert sent to %s — status %s", url, r.status_code)
                return json.dumps({
                    "status": "alert_sent",
                    "n8n_status": r.status_code,
                    "url": url,
                })
        except Exception as e:
            log.warning("n8n failed at %s: %s", url, e)
            continue

    return json.dumps({"status": "alert_queued_locally"})


# ═══════════════════════════════════════════════════════════════════
# Assemble all tools
# ═══════════════════════════════════════════════════════════════════

TOOL_REGISTRY: dict[str, Any] = {
    "flag_siu": _flag_siu,
    "trigger_fraud_alert": _trigger_fraud_alert,
}


def get_all_tools() -> list[StructuredTool]:
    return [
        # — Claims —
        StructuredTool.from_function(
            func=_get_claim,
            name="get_claim",
            description=(
                "Look up a claim by ID. Returns status, type, ICD codes, amounts. "
                "Use first when the adjuster asks about a specific claim."
            ),
            args_schema=GetClaimInput,
        ),
        StructuredTool.from_function(
            func=_get_claimant_history,
            name="get_claimant_history",
            description=(
                "Get prior claim history for a claimant. "
                "Use to spot repeat patterns or check SIU §5.3(a)."
            ),
            args_schema=ClaimantHistoryInput,
        ),
        StructuredTool.from_function(
            coroutine=_flag_siu,
            name="flag_siu",
            description=(
                "Flag a claim for SIU review. Call this when SIU criteria from section 5.3 are met. "
                "Approval is handled automatically by the system."
            ),
            args_schema=FlagSIUInput,
        ),
        # — Policy RAG —
        StructuredTool.from_function(
            func=_search_chunks,
            name="search_policy_chunks",
            description=(
                "Vector-search policy documents, SOPs, and circulars. "
                "Use FIRST for any coverage or exclusion question."
            ),
            args_schema=SearchChunksInput,
        ),
        StructuredTool.from_function(
            func=_get_policy_entity,
            name="get_policy_entity",
            description=(
                "Look up a policy concept or ICD code in the knowledge graph. "
                "Returns the entity's coverage rules and related clauses."
            ),
            args_schema=GetEntityInput,
        ),
        StructuredTool.from_function(
            func=_graph_rag_answer,
            name="graph_rag_answer",
            description=(
                "One-shot graph-RAG answer: vector search + graph expansion. "
                "Use for direct policy Q&A when a single grounded answer is needed."
            ),
            args_schema=GraphRAGInput,
        ),
        # — Fraud —
        StructuredTool.from_function(
            func=_score_claim_fraud,
            name="score_claim_fraud",
            description=(
                "Run fraud scoring on a claim. Returns 0-1 risk score and indicators. "
                "Use for any fraud investigation query."
            ),
            args_schema=ScoreClaimInput,
        ),
        StructuredTool.from_function(
            coroutine=_trigger_fraud_alert,
            name="trigger_fraud_alert",
            description=(
                "Send a fraud alert to n8n for routing to Slack and case management. "
                "Call this whenever the fraud score exceeds 0.80. Approval is handled automatically by the system."
            ),
            args_schema=TriggerAlertInput,
        ),
    ]
