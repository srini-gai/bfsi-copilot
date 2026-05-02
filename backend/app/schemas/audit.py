from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict


class ClaimAuditLogCreate(BaseModel):
    session_id: str | None = None
    claim_id: str
    tool_called: str
    tool_args: dict[str, Any] | None = None
    tool_result: Any | None = None
    approved: bool | None = None


class ClaimAuditLogRead(ClaimAuditLogCreate):
    model_config = ConfigDict(from_attributes=True)

    id: int
    created_at: datetime | None = None


class FraudAlertCreate(BaseModel):
    session_id: str | None = None
    claim_id: str
    fraud_score: float
    risk_level: str
    indicators: list[Any] | None = None
    alert_sent: bool = False
    n8n_response: dict[str, Any] | None = None
    adjuster_approved: bool = False


class FraudAlertRead(FraudAlertCreate):
    model_config = ConfigDict(from_attributes=True)

    id: int
    created_at: datetime | None = None
