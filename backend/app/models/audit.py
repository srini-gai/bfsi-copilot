from sqlalchemy import Boolean, Column, Float, ForeignKey, Integer, String
from sqlalchemy.dialects.sqlite import CHAR, JSON

from app.models.base import Base, TimestampMixin


class ClaimAuditLog(Base, TimestampMixin):
    __tablename__ = "claim_audit_logs"

    id = Column(Integer, primary_key=True, index=True)
    session_id = Column(CHAR(36), ForeignKey("chat_sessions.id", ondelete="SET NULL"), nullable=True)
    claim_id = Column(String(64), nullable=False, index=True)
    tool_called = Column(String(64), nullable=False)
    tool_args = Column(JSON, nullable=True)
    tool_result = Column(JSON, nullable=True)
    approved = Column(Boolean, nullable=True)


class FraudAlert(Base, TimestampMixin):
    __tablename__ = "fraud_alerts"

    id = Column(Integer, primary_key=True, index=True)
    session_id = Column(CHAR(36), ForeignKey("chat_sessions.id", ondelete="SET NULL"), nullable=True)
    claim_id = Column(String(64), nullable=False, index=True)
    fraud_score = Column(Float, nullable=False)
    risk_level = Column(String(16), nullable=False)
    indicators = Column(JSON, nullable=True)
    alert_sent = Column(Boolean, default=False, nullable=False)
    n8n_response = Column(JSON, nullable=True)
    adjuster_approved = Column(Boolean, default=False, nullable=False)
