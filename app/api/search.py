from urllib.parse import urlsplit

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.core.config import settings
from app.db.database import get_db
from app.models.models import Chunk, Document, SearchLog
from app.schemas.schemas import (
    HealthResponse,
    RuntimeSettingsResponse,
    SearchHistoryItem,
    SearchRequest,
    SearchResponse,
    StatsResponse,
    SummarizerConfigUpdate,
)
from app.services.search_engine import search_engine
from app.services.summarizer import ExtractiveSummarizer

router = APIRouter(prefix="/api")

_LOOPBACK_HOSTS = {"localhost", "127.0.0.1", "::1"}


def _build_runtime_settings() -> RuntimeSettingsResponse:
    from app.services.ollama_summarizer import OllamaSummarizer

    active = search_engine.summarizer
    if isinstance(active, OllamaSummarizer):
        llm_provider = "ollama"
        ollama_base_url = active.base_url
        ollama_model = active.model
        ollama_timeout = active.timeout_seconds
        ollama_status = active.check_health()
    else:
        llm_provider = "extractive"
        ollama_base_url = settings.OLLAMA_BASE_URL.strip().rstrip("/")
        ollama_model = settings.OLLAMA_MODEL
        ollama_timeout = settings.OLLAMA_TIMEOUT_SECONDS
        ollama_status = "disabled"

    raw_roots = [r.strip() for r in settings.ALLOWED_SCAN_ROOTS.split(",") if r.strip()]
    return RuntimeSettingsResponse(
        app_name=settings.APP_NAME,
        app_version=settings.APP_VERSION,
        llm_provider=llm_provider,
        summary_engine=active.engine_name,
        ollama_base_url=ollama_base_url,
        ollama_model=ollama_model,
        ollama_timeout_seconds=ollama_timeout,
        ollama_status=ollama_status,
        llm_max_hits=settings.LLM_MAX_HITS,
        llm_max_context_chars=settings.LLM_MAX_CONTEXT_CHARS,
        default_top_k=settings.DEFAULT_TOP_K,
        default_alpha=settings.DEFAULT_ALPHA,
        chunk_size=settings.CHUNK_SIZE,
        chunk_overlap=settings.CHUNK_OVERLAP,
        max_file_size_mb=settings.MAX_FILE_SIZE_MB,
        max_xlsx_rows=settings.MAX_XLSX_ROWS,
        allowed_scan_roots=raw_roots,
    )


def _validate_runtime_ollama_url(raw_url: str) -> str:
    cleaned = raw_url.strip().rstrip("/")
    parsed = urlsplit(cleaned)
    host = (parsed.hostname or "").lower()
    if parsed.scheme not in {"http", "https"} or not host:
        raise HTTPException(
            status_code=400,
            detail="올바른 HTTP/HTTPS Ollama 서버 주소를 입력해 주세요. (예: http://localhost:11434)",
        )
    configured_host = (urlsplit(settings.OLLAMA_BASE_URL.strip()).hostname or "").lower()
    if host not in _LOOPBACK_HOSTS and host != configured_host:
        raise HTTPException(
            status_code=400,
            detail="보안을 위해 로컬(localhost/127.0.0.1) 또는 서버에 사전 허용된 Ollama 호스트만 설정할 수 있습니다.",
        )
    return cleaned


@router.post(
    "/search",
    response_model=SearchResponse,
    tags=["Search"],
    summary="하이브리드 지식 검색 & 출처 하이라이트",
    description=(
        "BM25(공백+2-gram 복합 토크나이저)와 TF-IDF char_wb(2~4-gram) 코사인 유사도를 "
        "Min-Max 정규화 후 가중 결합(`alpha * bm25 + (1 - alpha) * tfidf`)하여 "
        "근거 요약, `<mark>` 하이라이트 스니펫, 전후 문맥을 반환합니다."
    ),
)
def hybrid_search(
    payload: SearchRequest,
    db: Session = Depends(get_db),
) -> SearchResponse:
    return search_engine.search(
        db=db,
        query=payload.query,
        top_k=payload.top_k,
        document_ids=payload.document_ids,
        file_types=payload.file_types,
        alpha=payload.alpha,
        use_feedback_rerank=payload.use_feedback_rerank,
    )


@router.get(
    "/stats",
    response_model=StatsResponse,
    tags=["System"],
    summary="지식 베이스 통계 및 최근 검색어 조회",
)
def get_stats(db: Session = Depends(get_db)) -> StatsResponse:
    total_documents = db.query(func.count(Document.id)).scalar() or 0
    total_chunks = db.query(func.count(Chunk.id)).scalar() or 0
    total_searches = db.query(func.count(SearchLog.id)).scalar() or 0

    type_rows = (
        db.query(Document.file_type, func.count(Document.id))
        .group_by(Document.file_type)
        .all()
    )
    file_type_counts = {str(ft): int(cnt) for ft, cnt in type_rows}

    recent_rows = (
        db.query(SearchLog)
        .order_by(SearchLog.created_at.desc(), SearchLog.id.desc())
        .limit(20)
        .all()
    )
    # Deduplicate recent queries while keeping newest first (max 8 chips).
    seen: set[str] = set()
    recent_searches: list[SearchHistoryItem] = []
    for row in recent_rows:
        key = row.query.strip().lower()
        if key in seen:
            continue
        seen.add(key)
        recent_searches.append(
            SearchHistoryItem(
                query=row.query,
                result_count=row.result_count,
                created_at=row.created_at,
            )
        )
        if len(recent_searches) >= 8:
            break

    return StatsResponse(
        total_documents=total_documents,
        total_chunks=total_chunks,
        total_searches=total_searches,
        file_type_counts=file_type_counts,
        recent_searches=recent_searches,
    )


@router.get(
    "/health",
    response_model=HealthResponse,
    tags=["System"],
    summary="서비스 헬스 체크",
)
def health_check(db: Session = Depends(get_db)) -> HealthResponse:
    from app.services.ollama_summarizer import OllamaSummarizer

    doc_count = db.query(func.count(Document.id)).scalar() or 0
    chunk_count = db.query(func.count(Chunk.id)).scalar() or 0
    active_summarizer = search_engine.summarizer

    if isinstance(active_summarizer, OllamaSummarizer):
        llm_provider = "ollama"
        ollama_status = active_summarizer.check_health()
    else:
        llm_provider = "extractive"
        ollama_status = "disabled"

    return HealthResponse(
        status="ok",
        documents=doc_count,
        chunks=chunk_count,
        summary_engine=active_summarizer.engine_name,
        llm_provider=llm_provider,
        ollama_status=ollama_status,
    )


@router.get(
    "/settings",
    response_model=RuntimeSettingsResponse,
    tags=["System"],
    summary="현재 요약 엔진 및 시스템 보안·검색 설정 조회",
)
def get_runtime_settings() -> RuntimeSettingsResponse:
    return _build_runtime_settings()


@router.post(
    "/settings/summarizer",
    response_model=RuntimeSettingsResponse,
    tags=["System"],
    summary="요약 엔진 실시간 전환 (추출 요약 ↔ 로컬 LLM · Ollama)",
    description=(
        "서버 재시작 없이 추출 요약과 로컬 Ollama LLM 요약을 전환합니다. "
        "SSRF 방지를 위해 Ollama 주소는 localhost/127.0.0.1 또는 서버 설정 호스트만 허용합니다."
    ),
)
def update_summarizer_settings(payload: SummarizerConfigUpdate) -> RuntimeSettingsResponse:
    if payload.provider == "extractive":
        search_engine.set_summarizer(ExtractiveSummarizer())
        return _build_runtime_settings()

    from app.services.ollama_summarizer import OllamaSummarizer

    base_url = _validate_runtime_ollama_url(payload.ollama_base_url or settings.OLLAMA_BASE_URL)
    model = (payload.ollama_model or settings.OLLAMA_MODEL).strip() or settings.OLLAMA_MODEL
    timeout_s = payload.timeout_seconds if payload.timeout_seconds is not None else settings.OLLAMA_TIMEOUT_SECONDS

    new_summarizer = OllamaSummarizer(
        base_url=base_url,
        model=model,
        timeout_seconds=timeout_s,
        health_timeout_seconds=settings.OLLAMA_HEALTH_TIMEOUT_SECONDS,
        max_hits=settings.LLM_MAX_HITS,
        max_context_chars=settings.LLM_MAX_CONTEXT_CHARS,
        fallback=ExtractiveSummarizer(),
    )
    # Force an immediate lightweight probe so the UI sees live reachability.
    new_summarizer.check_health(force=True)
    search_engine.set_summarizer(new_summarizer)
    return _build_runtime_settings()
