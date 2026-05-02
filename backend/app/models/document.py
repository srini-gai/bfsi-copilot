from sqlalchemy import Column, Enum, Integer, String
from sqlalchemy.dialects.sqlite import CHAR

from app.models.base import Base, TimestampMixin

SourceTypeEnum = Enum("policy", "sop", "circular", "icd", name="source_type_enum")
StatusEnum = Enum("pending", "processing", "complete", "failed", name="status_enum")


class IngestedDocument(Base, TimestampMixin):
    __tablename__ = "ingested_documents"

    id = Column(Integer, primary_key=True, index=True)
    filename = Column(String(512), nullable=False)
    source_type = Column(SourceTypeEnum, nullable=False)
    chunk_count = Column(Integer, default=0, nullable=False)
    status = Column(StatusEnum, default="pending", nullable=False)
