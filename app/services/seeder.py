import hashlib
import logging
from pathlib import Path

from sqlalchemy.orm import Session

from app.models.models import Document
from app.services.ingestion import persist_parsed_document
from app.services.parser import SUPPORTED_EXTENSIONS, parse_file

logger = logging.getLogger(__name__)


def seed_sample_documents(
    db: Session,
    sample_dir: Path,
    chunk_size: int = 500,
    chunk_overlap: int = 100,
) -> int:
    """Seed `sample_docs/` into an empty database using the shared ingestion helper."""
    if db.query(Document).count() > 0:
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
            content_hash = hashlib.sha256(raw_bytes).hexdigest()

            persist_parsed_document(
                db,
                parsed,
                filename=file_path.name,
                stored_path=file_path.as_posix(),
                file_size=len(raw_bytes),
                content_hash=content_hash,
                is_sample=True,
                chunk_size=chunk_size,
                chunk_overlap=chunk_overlap,
            )
            seeded += 1
        except Exception as exc:
            logger.warning("Failed to seed sample document %s: %s", file_path.name, exc)

    if seeded > 0:
        db.commit()
    return seeded
