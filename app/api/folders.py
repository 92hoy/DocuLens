from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.core.config import settings
from app.db.database import get_db
from app.models.models import Document, WatchedFolder
from app.schemas.schemas import (
    FolderDeleteResponse,
    FolderListResponse,
    FolderSyncReport,
    WatchedFolderCreate,
    WatchedFolderRead,
)
from app.services.folder_sync import FolderSecurityError, sync_watched_folder, validate_folder_path
from app.services.search_engine import search_engine

router = APIRouter(prefix="/api/folders", tags=["Folders"])


@router.get(
    "",
    response_model=FolderListResponse,
    summary="연동된 로컬 폴더 목록 및 허용 루트 조회",
)
def list_folders(db: Session = Depends(get_db)) -> FolderListResponse:
    folders = db.query(WatchedFolder).order_by(WatchedFolder.created_at.desc()).all()
    return FolderListResponse(
        folders=[WatchedFolderRead.model_validate(f) for f in folders],
        allowed_roots=[p.as_posix() for p in settings.allowed_scan_root_paths],
        total=len(folders),
    )


@router.post(
    "",
    response_model=FolderSyncReport,
    status_code=status.HTTP_201_CREATED,
    summary="로컬 폴더 등록 및 즉시 재귀 증분 동기화",
    description="ALLOWED_SCAN_ROOTS 내부 경로만 허용하며 상위 경로 이동('..') 및 외부 심볼릭 링크를 차단합니다.",
)
def register_folder(
    payload: WatchedFolderCreate,
    db: Session = Depends(get_db),
) -> FolderSyncReport:
    try:
        resolved = validate_folder_path(payload.folder_path)
    except FolderSecurityError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    canonical = resolved.as_posix()
    existing = db.query(WatchedFolder).filter(WatchedFolder.folder_path == canonical).first()
    if existing is not None:
        return sync_watched_folder(db, existing)

    folder = WatchedFolder(
        folder_path=canonical,
        display_name=(payload.display_name or Path(canonical).name or canonical)[:255],
    )
    db.add(folder)
    db.commit()
    db.refresh(folder)
    return sync_watched_folder(db, folder)


@router.post(
    "/{folder_id}/sync",
    response_model=FolderSyncReport,
    summary="등록된 로컬 폴더 증분 재동기화",
)
def resync_folder(
    folder_id: int,
    db: Session = Depends(get_db),
) -> FolderSyncReport:
    folder = db.query(WatchedFolder).filter(WatchedFolder.id == folder_id).first()
    if folder is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"폴더(ID={folder_id})를 찾을 수 없습니다.",
        )
    try:
        return sync_watched_folder(db, folder)
    except FolderSecurityError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc


@router.delete(
    "/{folder_id}",
    response_model=FolderDeleteResponse,
    summary="로컬 폴더 연동 해제 및 동기화 문서 정리",
)
def delete_folder(
    folder_id: int,
    db: Session = Depends(get_db),
) -> FolderDeleteResponse:
    folder = db.query(WatchedFolder).filter(WatchedFolder.id == folder_id).first()
    if folder is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"폴더(ID={folder_id})를 찾을 수 없습니다.",
        )

    removed_docs = db.query(Document).filter(Document.watched_folder_id == folder.id).count()
    folder_path = folder.folder_path
    db.delete(folder)
    db.commit()

    search_engine.rebuild_from_db(db)
    return FolderDeleteResponse(
        deleted_id=folder_id,
        folder_path=folder_path,
        removed_documents=removed_docs,
        message=f"폴더 연동이 해제되었으며 동기화된 문서 {removed_docs}건이 인덱스에서 제거되었습니다.",
    )
