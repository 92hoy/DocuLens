"""Secure recursive local folder scanner and incremental SHA-256 document synchronizer.

Security invariants:
1. Null bytes and explicit `..` traversal components are rejected before filesystem calls.
2. Known sensitive system directories (`/etc`, `/root`, `/proc`, `/sys`, `/dev`, `~/.ssh`,
   `~/.aws`, `C:\\Windows`, etc.) are unconditionally denied.
3. Target folder and every recursively discovered file are resolved with `Path.resolve()`
   and verified to reside strictly inside configured `ALLOWED_SCAN_ROOTS` so symlinks cannot
   escape the allowlist sandbox.
4. Scan counts and per-file sizes are bounded by `MAX_SCAN_FILES` and `MAX_FILE_SIZE_MB`.
"""

from datetime import datetime, timezone
import hashlib
from pathlib import Path
import re

from sqlalchemy.orm import Session

from app.core.config import settings
from app.models.models import Chunk, Document, WatchedFolder
from app.schemas.schemas import FolderSyncReport
from app.services.chunker import chunk_document
from app.services.parser import SUPPORTED_EXTENSIONS, DocumentParseError, parse_bytes
from app.services.search_engine import search_engine

_FORBIDDEN_POSIX_PREFIXES = (
    "/etc",
    "/root",
    "/proc",
    "/sys",
    "/dev",
    "/var/run",
    "/boot",
)
_FORBIDDEN_WINDOWS_RE = re.compile(r"^[a-zA-Z]:\\(?:windows|system32|program files)", re.IGNORECASE)
_FORBIDDEN_HOME_PARTS = {".ssh", ".aws", ".gnupg", ".kube"}


class FolderSecurityError(PermissionError):
    """Raised when a requested folder path violates allowlist or traversal rules."""


def _is_forbidden_system_path(raw: str, resolved: Path) -> bool:
    if _FORBIDDEN_WINDOWS_RE.match(raw.strip()):
        return True
    norm_posix = resolved.as_posix().lower()
    for prefix in _FORBIDDEN_POSIX_PREFIXES:
        if norm_posix == prefix or norm_posix.startswith(prefix + "/"):
            return True
    if any(part.lower() in _FORBIDDEN_HOME_PARTS for part in resolved.parts):
        return True
    return False


def validate_folder_path(raw_path: str) -> Path:
    """Validate and resolve a user-supplied folder path against `ALLOWED_SCAN_ROOTS`.

    Raises:
        FolderSecurityError: For traversal, sensitive system paths, or paths outside allowlist.
        ValueError: When the resolved path does not exist or is not a directory.
    """
    if not raw_path or "\x00" in raw_path:
        raise FolderSecurityError("유효하지 않은 폴더 경로입니다.")

    # Reject explicit parent-directory traversal segments before resolution.
    normalized_sep = raw_path.replace("\\", "/")
    if ".." in normalized_sep.split("/"):
        raise FolderSecurityError("보안상 상위 경로 이동('..')이 포함된 경로는 허용되지 않습니다.")

    if _FORBIDDEN_WINDOWS_RE.match(raw_path.strip()):
        raise FolderSecurityError("보안상 시스템 디렉터리 접근이 차단되었습니다.")

    candidate = Path(raw_path).expanduser().resolve()
    if _is_forbidden_system_path(raw_path, candidate):
        raise FolderSecurityError("보안상 민감한 시스템 디렉터리 접근이 차단되었습니다.")

    allowed_roots = settings.allowed_scan_root_paths
    if not allowed_roots:
        raise FolderSecurityError("ALLOWED_SCAN_ROOTS가 비어 있어 로컬 폴더 스캔이 비활성화되어 있습니다.")

    if not any(candidate == root or candidate.is_relative_to(root) for root in allowed_roots):
        raise FolderSecurityError(
            "허용된 루트 디렉터리(ALLOWED_SCAN_ROOTS) 외부 경로에는 접근할 수 없습니다."
        )

    if not candidate.exists() or not candidate.is_dir():
        raise ValueError(f"지정한 경로가 존재하지 않거나 디렉터리가 아닙니다: {raw_path}")

    return candidate


def _discover_safe_files(folder_root: Path) -> tuple[list[Path], list[str]]:
    """Recursively enumerate supported files inside `folder_root`, blocking symlink escapes."""
    allowed_roots = settings.allowed_scan_root_paths
    discovered: list[Path] = []
    errors: list[str] = []

    for entry in sorted(folder_root.rglob("*")):
        if entry.suffix.lower() not in SUPPORTED_EXTENSIONS:
            continue

        # Block symlinks pointing outside the watched folder or allowed roots.
        try:
            resolved = entry.resolve(strict=True)
        except OSError as exc:
            errors.append(f"{entry.name}: 경로를 확인할 수 없습니다 ({exc})")
            continue

        if not resolved.is_file():
            continue

        if not resolved.is_relative_to(folder_root) or not any(
            resolved.is_relative_to(root) for root in allowed_roots
        ):
            errors.append(f"{entry.name}: 허용 루트 외부를 가리키는 심볼릭 링크가 차단되었습니다.")
            continue

        if _is_forbidden_system_path(str(resolved), resolved):
            errors.append(f"{entry.name}: 시스템 경로 참조가 차단되었습니다.")
            continue

        if len(discovered) >= settings.MAX_SCAN_FILES:
            errors.append(f"최대 스캔 파일 수({settings.MAX_SCAN_FILES}개)에 도달하여 나머지는 건너뜁니다.")
            break

        discovered.append(resolved)

    return discovered, errors


def _write_chunks_for_document(db: Session, doc: Document, parsed) -> int:
    """Chunk a ParsedDocument and attach Chunk rows to the given Document."""
    payloads = chunk_document(
        parsed,
        chunk_size=settings.CHUNK_SIZE,
        chunk_overlap=settings.CHUNK_OVERLAP,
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


def sync_watched_folder(db: Session, folder: WatchedFolder) -> FolderSyncReport:
    """Perform recursive incremental sync (add/update/remove/skip) using SHA-256 content hashes."""
    folder_root = validate_folder_path(folder.folder_path)
    files, errors = _discover_safe_files(folder_root)

    existing_docs = (
        db.query(Document)
        .filter(Document.watched_folder_id == folder.id)
        .all()
    )
    existing_by_source: dict[str, Document] = {
        doc.source_path: doc for doc in existing_docs if doc.source_path
    }

    seen_sources: set[str] = set()
    added = 0
    updated = 0
    removed = 0
    skipped = 0

    for file_path in files:
        source_key = file_path.as_posix()
        seen_sources.add(source_key)

        try:
            stat = file_path.stat()
            if stat.st_size == 0:
                errors.append(f"{file_path.name}: 빈 파일은 건너뜁니다.")
                continue
            if stat.st_size > settings.max_file_bytes:
                errors.append(
                    f"{file_path.name}: 파일 크기 제한({settings.MAX_FILE_SIZE_MB}MB) 초과로 건너뜁니다."
                )
                continue

            raw_bytes = file_path.read_bytes()
            content_hash = hashlib.sha256(raw_bytes).hexdigest()
            existing = existing_by_source.get(source_key)

            if existing is not None and existing.content_hash == content_hash:
                # Refresh mtime metadata if touched without content changes.
                existing.source_mtime = stat.st_mtime
                skipped += 1
                continue

            parsed = parse_bytes(raw_bytes, file_path.name)

            if existing is None:
                doc = Document(
                    filename=file_path.name,
                    stored_path=source_key,
                    file_type=parsed.file_type,
                    file_size=stat.st_size,
                    content_hash=content_hash,
                    watched_folder_id=folder.id,
                    source_path=source_key,
                    source_mtime=stat.st_mtime,
                    page_count=parsed.page_count,
                    chunk_count=0,
                    raw_text=parsed.raw_text,
                    is_sample=False,
                )
                db.add(doc)
                db.flush()
                count = _write_chunks_for_document(db, doc, parsed)
                if count == 0:
                    db.delete(doc)
                    errors.append(f"{file_path.name}: 추출된 청크가 없습니다.")
                    continue
                added += 1
            else:
                db.query(Chunk).filter(Chunk.document_id == existing.id).delete()
                existing.filename = file_path.name
                existing.file_type = parsed.file_type
                existing.file_size = stat.st_size
                existing.content_hash = content_hash
                existing.source_mtime = stat.st_mtime
                existing.page_count = parsed.page_count
                existing.raw_text = parsed.raw_text
                _write_chunks_for_document(db, existing, parsed)
                updated += 1
        except (DocumentParseError, OSError) as exc:
            errors.append(f"{file_path.name}: {exc}")

    # Remove documents whose underlying file disappeared or became blocked.
    for source_key, doc in existing_by_source.items():
        if source_key not in seen_sources:
            db.delete(doc)
            removed += 1

    now = datetime.now(timezone.utc)
    folder.last_synced_at = now
    folder.last_added = added
    folder.last_updated = updated
    folder.last_removed = removed
    folder.file_count = added + updated + skipped
    db.commit()

    if added > 0 or updated > 0 or removed > 0:
        search_engine.rebuild_from_db(db)

    return FolderSyncReport(
        folder_id=folder.id,
        folder_path=folder.folder_path,
        added=added,
        updated=updated,
        removed=removed,
        skipped=skipped,
        errors=errors,
        synced_at=now,
    )
