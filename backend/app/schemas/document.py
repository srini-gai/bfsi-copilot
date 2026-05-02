from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class DocumentCreate(BaseModel):
    filename: str
    source_type: str


class DocumentRead(BaseModel):
    model_config = ConfigDict(from_attributes=True, populate_by_name=True)

    id: int
    filename: str
    source_type: str
    ingested_at: datetime | None = Field(None, validation_alias="created_at")
    chunk_count: int
    status: str


class DocumentStatusUpdate(BaseModel):
    status: str
    chunk_count: int = 0
