"""Shared document persistence and chunk replacement helpers used across ingestion entrypoints.

Centralizing chunk creation here keeps upload (`api/documents.py`), initial sample seeding
(`services/seeder.py`), and incremental folder sync (`services/folder_sync.py`) aligned on the
exact same chunking parameters and metadata contract.
"""

from difflib import SequenceMatcher

from sqlalchemy.orm import Session

from app.core.config import settings
from app.models.models import Chunk, Document, SearchFeedback
from app.services.chunker import chunk_document
from app.services.parsers.base import ParsedDocument

# Minimum text similarity for a rating to follow its passage into the edited document.
_FEEDBACK_MATCH_THRESHOLD = 0.6


def _move_feedback(
    db: Session, document_id: int, old_chunks: list[Chunk], new_chunks: list[Chunk]
) -> None:
    """Re-attach ratings to the edited version of their passage.

    Ratings of passages that were removed or rewritten are left on the old chunk and
    therefore deleted with it, because they no longer describe any existing text.
    """
    rated_ids = {
        row.chunk_id
        for row in db.query(SearchFeedback.chunk_id)
        .filter(SearchFeedback.document_id == document_id)
        .distinct()
    }

    for old in old_chunks:
        if old.id not in rated_ids:
            continue
        best = next((new for new in new_chunks if new.content == old.content), None)
        if best is None:
            scored = [
                (SequenceMatcher(None, old.content, new.content, autojunk=False).ratio(), new)
                for new in new_chunks
            ]
            ratio, candidate = max(scored, key=lambda pair: pair[0], default=(0.0, None))
            best = candidate if ratio >= _FEEDBACK_MATCH_THRESHOLD else None
        if best is not None:
            db.query(SearchFeedback).filter(SearchFeedback.chunk_id == old.id).update(
                {SearchFeedback.chunk_id: best.id}, synchronize_session=False
            )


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
    old_chunks = db.query(Chunk).filter(Chunk.document_id == doc.id).all()

    payloads = chunk_document(
        parsed,
        chunk_size=chunk_size if chunk_size is not None else settings.CHUNK_SIZE,
        chunk_overlap=chunk_overlap if chunk_overlap is not None else settings.CHUNK_OVERLAP,
    )
    new_chunks = [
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
        for item in payloads
    ]
    db.add_all(new_chunks)
    if old_chunks:
        db.flush()
        _move_feedback(db, doc.id, old_chunks, new_chunks)
        for chunk in old_chunks:
            db.delete(chunk)
        db.flush()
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
