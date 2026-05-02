from __future__ import annotations

import logging
from typing import Any

from sqlalchemy.orm import Session

from app.models.audit import ClaimAuditLog, FraudAlert

log = logging.getLogger("bfsi.audit_service")


def log_tool_call(
    db: Session,
    session_id: str | None,
    claim_id: str,
    tool_called: str,
    tool_args: dict[str, Any] | None,
    tool_result: Any | None,
) -> ClaimAuditLog:
    entry = ClaimAuditLog(
        session_id=session_id,
        claim_id=claim_id,
        tool_called=tool_called,
        tool_args=tool_args,
        tool_result=tool_result,
    )
    db.add(entry)
    db.commit()
    db.refresh(entry)
    log.info("Audit: %s claim=%s session=%s", tool_called, claim_id, session_id)
    return entry


def log_fraud_alert(
    db: Session,
    session_id: str | None,
    claim_id: str,
    fraud_score: float,
    risk_level: str,
    indicators: list[Any] | None,
) -> FraudAlert:
    alert = FraudAlert(
        session_id=session_id,
        claim_id=claim_id,
        fraud_score=fraud_score,
        risk_level=risk_level,
        indicators=indicators,
        alert_sent=False,
        adjuster_approved=False,
    )
    db.add(alert)
    db.commit()
    db.refresh(alert)
    log.info("FraudAlert logged: claim=%s score=%.3f", claim_id, fraud_score)
    return alert


def update_fraud_alert_sent(
    db: Session,
    alert_id: int,
    n8n_response: dict[str, Any],
) -> FraudAlert | None:
    alert = db.query(FraudAlert).filter(FraudAlert.id == alert_id).first()
    if not alert:
        return None
    alert.alert_sent = True
    alert.n8n_response = n8n_response
    db.commit()
    db.refresh(alert)
    return alert


def get_session_audit_trail(db: Session, session_id: str) -> list[ClaimAuditLog]:
    return (
        db.query(ClaimAuditLog)
        .filter(ClaimAuditLog.session_id == session_id)
        .order_by(ClaimAuditLog.id)
        .all()
    )


def get_fraud_alerts(db: Session, session_id: str) -> list[FraudAlert]:
    return (
        db.query(FraudAlert)
        .filter(FraudAlert.session_id == session_id)
        .order_by(FraudAlert.id)
        .all()
    )
