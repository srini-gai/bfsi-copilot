from __future__ import annotations

import logging
import uuid
from pathlib import Path

from fastapi import APIRouter, BackgroundTasks, Depends, File, Form, HTTPException, UploadFile
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.document import IngestedDocument
from app.schemas.document import DocumentRead, DocumentStatusUpdate
from app.services import document_service
from app.services.ingest_service import ingest_background

log = logging.getLogger("bfsi.router.documents")

router = APIRouter(tags=["documents"])

_UPLOAD_DIR = Path(".tmp_uploads")
_ALLOWED_SUFFIXES = {".pdf", ".txt"}


def _ensure_upload_dir() -> None:
    _UPLOAD_DIR.mkdir(parents=True, exist_ok=True)


@router.get("/api/documents", response_model=list[DocumentRead])
def list_documents(db: Session = Depends(get_db)):
    return document_service.list_documents(db)


@router.post("/api/documents/ingest", response_model=DocumentRead, status_code=202)
async def ingest_document(
    background_tasks: BackgroundTasks,
    file: UploadFile = File(...),
    source_type: str = Form("policy"),
    db: Session = Depends(get_db),
):
    suffix = Path(file.filename or "").suffix.lower()
    if suffix not in _ALLOWED_SUFFIXES:
        raise HTTPException(status_code=400, detail="Only .pdf and .txt files are supported")

    _ensure_upload_dir()
    dest = _UPLOAD_DIR / f"{uuid.uuid4().hex}{suffix}"
    content = await file.read()
    dest.write_bytes(content)

    doc = document_service.create_document(db, file.filename or dest.name, source_type)
    background_tasks.add_task(ingest_background, doc.id, str(dest))
    log.info("Ingestion queued: doc_id=%d file=%s", doc.id, file.filename)

    return DocumentRead.model_validate(doc)


@router.get("/api/documents/{doc_id}/status", response_model=DocumentStatusUpdate)
def get_document_status(doc_id: int, db: Session = Depends(get_db)):
    doc = db.query(IngestedDocument).filter(IngestedDocument.id == doc_id).first()
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found")
    return DocumentStatusUpdate(status=doc.status, chunk_count=doc.chunk_count)


@router.delete("/api/documents/{doc_id}", status_code=204)
def delete_document(doc_id: int, db: Session = Depends(get_db)):
    # Note: this removes the DB row only; FAISS index is NOT cleared.
    deleted = document_service.delete_document(db, doc_id)
    if not deleted:
        raise HTTPException(status_code=404, detail="Document not found")
