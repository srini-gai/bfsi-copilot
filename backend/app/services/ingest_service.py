"""
Background ingestion task.

Tries to call kg_rag.ingest_document(); if kg_rag is not present or fails
the document is marked 'failed' so the router can still function without
the knowledge graph installed.
"""
from __future__ import annotations

import logging
import os
from pathlib import Path

log = logging.getLogger("bfsi.ingest_service")


def ingest_background(doc_id: int, filepath: str) -> None:
    from app.database import SessionLocal
    from app.services.document_service import update_document_status

    db = SessionLocal()
    try:
        update_document_status(db, doc_id, "processing", 0)

        text = _read_file(filepath)
        filename = Path(filepath).name
        chunk_count = _ingest(text, filename)

        update_document_status(db, doc_id, "complete", chunk_count)
        log.info("Ingestion complete: doc_id=%d chunks=%d", doc_id, chunk_count)
    except Exception as exc:
        log.warning("Ingestion failed for doc_id=%d: %s", doc_id, exc)
        try:
            update_document_status(db, doc_id, "failed", 0)
        except Exception:
            pass
    finally:
        db.close()
        _cleanup(filepath)


def _read_file(filepath: str) -> str:
    path = Path(filepath)
    if path.suffix.lower() == ".pdf":
        try:
            from pypdf import PdfReader
            reader = PdfReader(str(path))
            return "\n".join(page.extract_text() or "" for page in reader.pages)
        except Exception as exc:
            raise RuntimeError(f"PDF read failed: {exc}") from exc
    return path.read_text(encoding="utf-8", errors="replace")


def _ingest(text: str, filename: str) -> int:
    try:
        import sys
        # kg_rag.py lives in backend/ root
        import importlib
        kg_rag = importlib.import_module("kg_rag")
        result = kg_rag.ingest_document(text, source=filename)
        return getattr(result, "chunk_count", len(text) // 500)
    except ModuleNotFoundError:
        raise RuntimeError("kg_rag module not found — place kg_rag.py in backend/")
    except AttributeError:
        # kg_rag present but ingest_document not implemented yet
        raise RuntimeError("kg_rag.ingest_document() not implemented")


def _cleanup(filepath: str) -> None:
    try:
        Path(filepath).unlink(missing_ok=True)
    except Exception as exc:
        log.warning("Could not clean up temp file %s: %s", filepath, exc)
