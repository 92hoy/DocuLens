import hashlib
import logging
from pathlib import Path

from sqlalchemy.orm import Session

from app.models.models import Chunk, Document
from app.services.chunker import chunk_document
from app.services.parser import SUPPORTED_EXTENSIONS, parse_file

logger = logging.getLogger(__name__)


def seed_sample_documents(
    db: Session,
    sample_dir: Path,
    chunk_size: int = 500,
    chunk_overlap: int = 100,
) -> int:
    """Seed sample_docs/ into the database when no documents exist yet."""
    existing_count = db.query(Document).count()
    if existing_count > 0:
        return 0

    if not sample_dir.exists() or not sample_dir.is_dir():
        return 0

    candidates = sorted(
        p for p in sample_dir.iterdir() if p.is_file() and p.suffix.lower() in SUPPORTED_EXTENSIONS
    )
    seeded = 0

    for file_path in candidates:
        try:
            raw_bytes = file_path.read_bytes()
            parsed = parse_file(file_path)
            chunk_payloads = chunk_document(
                parsed, chunk_size=chunk_size, chunk_overlap=chunk_overlap
            )
            content_hash = hashlib.sha256(raw_bytes).hexdigest()

            doc = Document(
                filename=file_path.name,
                stored_path=str(file_path.as_posix()),
                file_type=parsed.file_type,
                file_size=len(raw_bytes),
                content_hash=content_hash,
                page_count=parsed.page_count,
                chunk_count=len(chunk_payloads),
                raw_text=parsed.raw_text,
                is_sample=True,
            )
            db.add(doc)
            db.flush()

            for item in chunk_payloads:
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
            seeded += 1
        except Exception as exc:
            logger.warning("Failed to seed sample document %s: %s", file_path.name, exc)

    if seeded > 0:
        db.commit()
    return seeded
