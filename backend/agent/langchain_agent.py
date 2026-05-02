"""
LangChain agent — Claude Sonnet 4.6 as the BFSI orchestrator.

Key decisions for local dev:
- ConversationBufferWindowMemory (k=10) — no Redis needed
- StreamingCallback feeds an asyncio.Queue that FastAPI reads
- Haiku 4.5 rewrites queries cheaply before retrieval
- MAX_ITERATIONS=15 caps runaway loops
"""
from __future__ import annotations

import asyncio
import logging
import os
from typing import Any

from langchain.agents import AgentExecutor, create_tool_calling_agent
from langchain.memory import ConversationBufferWindowMemory
from langchain_anthropic import ChatAnthropic
from langchain_core.callbacks import AsyncCallbackHandler
from langchain_core.messages import SystemMessage
from langchain_core.prompts import ChatPromptTemplate, MessagesPlaceholder
from langchain_core.tools import StructuredTool

from config import settings

log = logging.getLogger("bfsi.agent")

SONNET = "claude-sonnet-4-6"
HAIKU  = "claude-haiku-4-5-20251001"

SYSTEM = """You are a BFSI AI copilot assisting insurance claim adjusters,
policy analysts, and fraud investigators.

Rules:
- Ground every factual claim in retrieved evidence. Cite sources as [1], [2].
- Never conclude liability or fraud unilaterally — you flag, humans decide.
- PII must never be echoed unnecessarily.
- Write tools (flag_siu, trigger_fraud_alert) require explicit adjuster approval.
- If context is insufficient, say so. Never hallucinate policy terms.

Available tabs: Claims Investigation · Policy Q&A · Fraud Detection
Use the right tools for the active tab. Think step by step."""


# ── Streaming callback ────────────────────────────────────────────

class StreamingCallback(AsyncCallbackHandler):
    def __init__(self, queue: asyncio.Queue) -> None:
        self.queue = queue

    async def on_llm_new_token(self, token: str, **kw) -> None:
        await self.queue.put({"type": "token", "data": token})

    async def on_tool_start(self, serialized: dict, input_str: str, **kw) -> None:
        await self.queue.put({
            "type": "tool_start",
            "tool": serialized.get("name", "tool"),
            "input": input_str[:120],
        })

    async def on_tool_end(self, output: str, **kw) -> None:
        await self.queue.put({"type": "tool_end", "output": output[:160]})

    async def on_agent_finish(self, finish: Any, **kw) -> None:
        await self.queue.put({"type": "done"})


# ── Agent builder ─────────────────────────────────────────────────

def build_agent(
    tools: list[StructuredTool],
    queue: asyncio.Queue,
) -> AgentExecutor:

    llm = ChatAnthropic(
        model=SONNET,
        anthropic_api_key=settings.anthropic_api_key,
        streaming=True,
        max_tokens=2048,
    )

    prompt = ChatPromptTemplate.from_messages([
        SystemMessage(content=SYSTEM),
        MessagesPlaceholder(variable_name="chat_history"),
        ("human", "{input}"),
        MessagesPlaceholder(variable_name="agent_scratchpad"),
    ])

    memory = ConversationBufferWindowMemory(
        memory_key="chat_history",
        return_messages=True,
        k=10,
        input_key="input",
        output_key="output",
    )

    return AgentExecutor(
        agent=create_tool_calling_agent(llm, tools, prompt),
        tools=tools,
        memory=memory,
        verbose=True,
        max_iterations=15,
        handle_parsing_errors=True,
        return_intermediate_steps=True,
        callbacks=[StreamingCallback(queue)],
    )


# ── Haiku query rewriter ──────────────────────────────────────────

async def rewrite_query(question: str, tab: str) -> dict:
    """Cheap Haiku pass to extract domain + clean retrieval string."""
    from anthropic import AsyncAnthropic
    client = AsyncAnthropic(api_key=settings.anthropic_api_key)
    try:
        resp = await client.messages.create(
            model=HAIKU,
            max_tokens=200,
            tools=[{
                "name": "structured_query",
                "description": "Return a clean retrieval query and domain.",
                "input_schema": {
                    "type": "object",
                    "properties": {
                        "retrieval_query": {"type": "string"},
                        "domain": {
                            "type": "string",
                            "enum": ["claims", "policy", "fraud", "general"],
                        },
                    },
                    "required": ["retrieval_query", "domain"],
                },
            }],
            tool_choice={"type": "tool", "name": "structured_query"},
            messages=[{
                "role": "user",
                "content": f"Tab: {tab}\nQuestion: {question}",
            }],
        )
        tool = next(b for b in resp.content if b.type == "tool_use")
        return tool.input
    except Exception:
        return {"retrieval_query": question, "domain": tab}
