import uuid

from sqlalchemy import Column, Enum, ForeignKey, Integer, String
from sqlalchemy.dialects.sqlite import CHAR

from app.models.base import Base, TimestampMixin

TabEnum = Enum("claims", "policy", "fraud", name="tab_enum")


class ChatSession(Base, TimestampMixin):
    __tablename__ = "chat_sessions"

    id = Column(CHAR(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=True)
    tab = Column(TabEnum, nullable=False, default="claims")
