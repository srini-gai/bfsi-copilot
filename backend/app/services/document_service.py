from __future__ import annotations

import logging

from sqlalchemy.orm import Session

from app.models.document import IngestedDocument

log = logging.getLogger("bfsi.document_service")


def create_document(db: Session, filename: str, source_type: str) -> IngestedDocument:
    doc = IngestedDocument(filename=filename, source_type=source_type, status="pending", chunk_count=0)
    db.add(doc)
    db.commit()
    db.refresh(doc)
    log.info("Document created: id=%d filename=%s", doc.id, filename)
    return doc


def update_document_status(
    db: Session,
    doc_id: int,
    status: str,
    chunk_count: int = 0,
) -> IngestedDocument | None:
    doc = db.query(IngestedDocument).filter(IngestedDocument.id == doc_id).first()
    if not doc:
        return None
    doc.status = status
    doc.chunk_count = chunk_count
    db.commit()
    db.refresh(doc)
    return doc


def list_documents(db: Session) -> list[IngestedDocument]:
    return db.query(IngestedDocument).order_by(IngestedDocument.id.desc()).all()


def delete_document(db: Session, doc_id: int) -> bool:
    doc = db.query(IngestedDocument).filter(IngestedDocument.id == doc_id).first()
    if not doc:
        return False
    db.delete(doc)
    db.commit()
    log.info("Document deleted: id=%d", doc_id)
    return True
