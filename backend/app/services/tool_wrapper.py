"""
Wraps tool calls to write ClaimAuditLog rows after execution.

Does NOT modify any tool function signatures — call the original function
unchanged, then log the result. Wire this in routers when tools are invoked
directly (Phase 3). The agent path in langchain_agent.py logs separately.
"""
from __future__ import annotations

import json
import logging
from typing import Any, Callable

from sqlalchemy.orm import Session

from app.services import audit_service

log = logging.getLogger("bfsi.tool_wrapper")


async def wrap_tool_call(
    tool_func: Callable,
    session_id: str | None,
    db: Session,
    claim_id: str = "",
    **kwargs: Any,
) -> Any:
    """
    Call tool_func(**kwargs), write an audit row, return the original result.

    tool_func may be sync or async (coroutine function).
    """
    import asyncio

    if asyncio.iscoroutinefunction(tool_func):
        result = await tool_func(**kwargs)
    else:
        result = tool_func(**kwargs)

    tool_args = {k: v for k, v in kwargs.items()}
    tool_result = result if not isinstance(result, str) else _try_parse_json(result)

    audit_service.log_tool_call(
        db=db,
        session_id=session_id,
        claim_id=claim_id or kwargs.get("claim_id", ""),
        tool_called=tool_func.__name__,
        tool_args=tool_args,
        tool_result=tool_result,
    )

    return result


def _try_parse_json(s: str) -> Any:
    try:
        return json.loads(s)
    except (json.JSONDecodeError, TypeError):
        return s
