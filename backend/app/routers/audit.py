from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.audit import FraudAlert
from app.schemas.audit import ClaimAuditLogRead, FraudAlertRead
from app.services import audit_service

router = APIRouter(tags=["audit"])


@router.get("/api/audit/{session_id}", response_model=list[ClaimAuditLogRead])
def get_audit_trail(session_id: str, db: Session = Depends(get_db)):
    return audit_service.get_session_audit_trail(db, session_id)


@router.get("/api/fraud/alerts", response_model=list[FraudAlertRead])
def get_all_fraud_alerts(db: Session = Depends(get_db)):
    return (
        db.query(FraudAlert)
        .order_by(FraudAlert.id.desc())
        .limit(50)
        .all()
    )
