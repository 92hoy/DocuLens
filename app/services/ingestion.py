"""Shared document persistence and chunk replacement helpers used across ingestion entrypoints.

Centralizing chunk creation here keeps upload (`api/documents.py`), initial sample seeding
(`services/seeder.py`), and incremental folder sync (`services/folder_sync.py`) aligned on the
exact same chunking parameters and metadata contract.
"""

from sqlalchemy.orm import Session

from app.core.config import settings
from app.models.models import Chunk, Document
from app.services.chunker import chunk_document
from app.services.parsers.base import ParsedDocument


def replace_document_chunks(
    db: Session,
    doc: Document,
    parsed: ParsedDocument,
    *,
    chunk_size: int | None = None,
    chunk_overlap: int | None = None,
) -> int:
    """Replace all Chunk rows for `doc` from `parsed` and update `doc.chunk_count`.

    Callers should flush or commit the transaction after this helper returns.
    """
    db.query(Chunk).filter(Chunk.document_id == doc.id).delete()

    payloads = chunk_document(
        parsed,
        chunk_size=chunk_size if chunk_size is not None else settings.CHUNK_SIZE,
        chunk_overlap=chunk_overlap if chunk_overlap is not None else settings.CHUNK_OVERLAP,
    )
    for item in payloads:
        db.add(
            Chunk(
                document_id=doc.id,
                chunk_index=item.chunk_index,
                page_number=item.page_number,
                section_title=item.section_title,
                content=item.content,
                char_start=item.char_start,
                char_end=item.char_end,
                token_count=item.token_count,
            )
        )
    doc.chunk_count = len(payloads)
    return len(payloads)


def persist_parsed_document(
    db: Session,
    parsed: ParsedDocument,
    *,
    filename: str,
    stored_path: str,
    file_size: int,
    content_hash: str,
    is_sample: bool = False,
    watched_folder_id: int | None = None,
    source_path: str | None = None,
    source_mtime: float | None = None,
    chunk_size: int | None = None,
    chunk_overlap: int | None = None,
) -> tuple[Document, int]:
    """Insert a new Document row and its boundary-aware Chunk rows inside the current session."""
    doc = Document(
        filename=filename,
        stored_path=stored_path,
        file_type=parsed.file_type,
        file_size=file_size,
        content_hash=content_hash,
        watched_folder_id=watched_folder_id,
        source_path=source_path,
        source_mtime=source_mtime,
        page_count=parsed.page_count,
        chunk_count=0,
        raw_text=parsed.raw_text,
        is_sample=is_sample,
    )
    db.add(doc)
    db.flush()

    count = replace_document_chunks(
        db,
        doc,
        parsed,
        chunk_size=chunk_size,
        chunk_overlap=chunk_overlap,
    )
    return doc, count
