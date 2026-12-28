import hashlib
from pathlib import Path
import re
import uuid

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile, status
from sqlalchemy.orm import Session

from app.core.config import settings
from app.db.database import get_db
from app.models.models import Chunk, Document
from app.schemas.schemas import (
    ChunkListResponse,
    ChunkRead,
    DeleteResponse,
    DocumentDetail,
    DocumentListResponse,
    DocumentSummary,
    ExcelAnalyticsResponse,
    UploadErrorItem,
    UploadResponse,
)
from app.services.excel_analytics import profile_xlsx_file
from app.services.ingestion import persist_parsed_document
from app.services.parser import SUPPORTED_EXTENSIONS, DocumentParseError, parse_bytes
from app.services.search_engine import search_engine

router = APIRouter(prefix="/api/documents", tags=["Documents"])

_SAFE_NAME_RE = re.compile(r"[^0-9A-Za-z가-힣._-]+")


def _sanitize_filename(original_name: str | None) -> str:
    base = Path(original_name or "document.txt").name.strip()
    if not base:
        return "document.txt"
    return _SAFE_NAME_RE.sub("_", base)[:180]


@router.post(
    "/upload",
    response_model=UploadResponse,
    status_code=status.HTTP_201_CREATED,
    summary="문서 멀티파일 업로드 및 즉시 인덱싱",
    description="지원 포맷(PDF·DOCX·XLSX·MD·TXT)을 한 번에 업로드하여 파싱·청킹·하이브리드 인덱스 재구축까지 즉시 수행합니다.",
)
async def upload_documents(
    files: list[UploadFile] = File(..., description="업로드할 문서 파일 목록"),
    db: Session = Depends(get_db),
) -> UploadResponse:
    if not files:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="업로드할 파일을 1개 이상 선택해 주세요.",
        )

    settings.upload_path.mkdir(parents=True, exist_ok=True)
    uploaded: list[DocumentSummary] = []
    errors: list[UploadErrorItem] = []
    duplicates = 0

    try:
        for upload in files:
            display_name = Path(upload.filename or "unnamed").name
            ext = Path(display_name).suffix.lower()

            if ext not in SUPPORTED_EXTENSIONS:
                allowed = ", ".join(sorted(e.lstrip(".").upper() for e in SUPPORTED_EXTENSIONS))
                errors.append(
                    UploadErrorItem(
                        filename=display_name,
                        reason=f"지원하지 않는 확장자입니다 ({ext or '없음'}). {allowed}만 허용됩니다.",
                    )
                )
                continue

            content = await upload.read()
            if not content:
                errors.append(UploadErrorItem(filename=display_name, reason="빈 파일입니다."))
                continue

            if len(content) > settings.max_upload_bytes:
                errors.append(
                    UploadErrorItem(
                        filename=display_name,
                        reason=f"파일 크기가 제한({settings.MAX_UPLOAD_SIZE_MB}MB)을 초과했습니다.",
                    )
                )
                continue

            # Folder-synced copies are ignored here: they disappear when the folder is disconnected.
            content_hash = hashlib.sha256(content).hexdigest()
            duplicate = (
                db.query(Document.filename)
                .filter(
                    Document.content_hash == content_hash,
                    Document.watched_folder_id.is_(None),
                )
                .first()
            )
            if duplicate is not None:
                duplicates += 1
                errors.append(
                    UploadErrorItem(
                        filename=display_name,
                        reason=f"이미 등록된 문서와 내용이 같습니다 ({duplicate.filename}).",
                    )
                )
                continue

            try:
                parsed = parse_bytes(content, display_name)
            except DocumentParseError as exc:
                errors.append(UploadErrorItem(filename=display_name, reason=str(exc)))
                continue

            safe_name = _sanitize_filename(display_name)
            stored_name = f"{uuid.uuid4().hex}_{safe_name}"
            dest_path = settings.upload_path / stored_name
            dest_path.write_bytes(content)

            doc, chunk_count = persist_parsed_document(
                db,
                parsed,
                filename=display_name,
                stored_path=dest_path.as_posix(),
                file_size=len(content),
                content_hash=content_hash,
                is_sample=False,
            )
            if chunk_count == 0:
                db.rollback()
                dest_path.unlink(missing_ok=True)
                errors.append(
                    UploadErrorItem(filename=display_name, reason="추출된 청크가 없습니다.")
                )
                continue

            db.commit()
            db.refresh(doc)
            uploaded.append(DocumentSummary.model_validate(doc))
    finally:
        # Files committed before an unexpected failure must still become searchable.
        if uploaded:
            search_engine.rebuild_from_db(db)

    if errors and not uploaded:
        detail_msg = "; ".join(f"{item.filename}: {item.reason}" for item in errors)
        only_duplicates = duplicates == len(errors)
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT if only_duplicates else status.HTTP_400_BAD_REQUEST,
            detail=detail_msg,
        )

    return UploadResponse(
        uploaded=uploaded,
        errors=errors,
        total_uploaded=len(uploaded),
    )


@router.get(
    "",
    response_model=DocumentListResponse,
    summary="등록된 문서 목록 조회",
)
def list_documents(db: Session = Depends(get_db)) -> DocumentListResponse:
    docs = db.query(Document).order_by(Document.created_at.desc(), Document.id.desc()).all()
    summaries = [DocumentSummary.model_validate(d) for d in docs]
    return DocumentListResponse(documents=summaries, total=len(summaries))


@router.get(
    "/{document_id}",
    response_model=DocumentDetail,
    summary="단일 문서 상세 및 원문 조회",
)
def get_document(document_id: int, db: Session = Depends(get_db)) -> DocumentDetail:
    doc = db.query(Document).filter(Document.id == document_id).first()
    if doc is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"문서(ID={document_id})를 찾을 수 없습니다.",
        )
    return DocumentDetail.model_validate(doc)


@router.get(
    "/{document_id}/chunks",
    response_model=ChunkListResponse,
    summary="문서의 청크 분할 목록 조회",
)
def get_document_chunks(document_id: int, db: Session = Depends(get_db)) -> ChunkListResponse:
    doc = db.query(Document).filter(Document.id == document_id).first()
    if doc is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"문서(ID={document_id})를 찾을 수 없습니다.",
        )
    chunks = (
        db.query(Chunk)
        .filter(Chunk.document_id == document_id)
        .order_by(Chunk.chunk_index.asc())
        .all()
    )
    return ChunkListResponse(
        document_id=doc.id,
        filename=doc.filename,
        total=len(chunks),
        chunks=[ChunkRead.model_validate(c) for c in chunks],
    )


@router.delete(
    "/{document_id}",
    response_model=DeleteResponse,
    summary="문서 삭제 및 인덱스 즉시 갱신",
    description="문서와 연관된 모든 청크를 삭제하고 검색 인덱스를 즉시 재구축합니다. 업로드 디렉터리 내부 파일만 물리 삭제합니다.",
)
def delete_document(document_id: int, db: Session = Depends(get_db)) -> DeleteResponse:
    doc = db.query(Document).filter(Document.id == document_id).first()
    if doc is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"문서(ID={document_id})를 찾을 수 없습니다.",
        )

    filename = doc.filename
    stored_path = Path(doc.stored_path)

    db.delete(doc)
    db.commit()

    # Only delete physical files strictly inside the configured upload directory.
    try:
        upload_root = settings.upload_path.resolve()
        candidate = stored_path.resolve()
        if candidate.is_file() and candidate.is_relative_to(upload_root):
            candidate.unlink(missing_ok=True)
    except OSError:
        pass

    search_engine.rebuild_from_db(db)

    return DeleteResponse(
        deleted_id=document_id,
        filename=filename,
        message=f"'{filename}' 문서와 연관 청크가 삭제되었으며 인덱스가 갱신되었습니다.",
    )


@router.get(
    "/{document_id}/analytics",
    response_model=ExcelAnalyticsResponse,
    summary="엑셀(.xlsx) 자동 지표 프로파일링 및 차트 데이터 조회",
    description="시트별 요약 KPI, 숫자 컬럼 기초 통계(합계/평균/중앙값/최소/최대), Chart.js 추천 데이터셋, 상위 20행 미리보기를 반환합니다.",
)
def get_document_analytics(
    document_id: int,
    db: Session = Depends(get_db),
) -> ExcelAnalyticsResponse:
    doc = db.query(Document).filter(Document.id == document_id).first()
    if doc is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"문서(ID={document_id})를 찾을 수 없습니다.",
        )
    if doc.file_type.lower() != "xlsx":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"엑셀(.xlsx) 문서만 지표 분석을 지원합니다 (현재 형식: {doc.file_type.upper()}).",
        )
    try:
        return profile_xlsx_file(
            file_path=Path(doc.stored_path),
            document_id=doc.id,
            filename=doc.filename,
            max_rows=settings.MAX_XLSX_ROWS,
            preview_limit=20,
        )
    except DocumentParseError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
