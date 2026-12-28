from fastapi import APIRouter, Depends
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.db.database import get_db
from app.models.models import Chunk, Document, SearchLog
from app.schemas.schemas import (
    HealthResponse,
    SearchHistoryItem,
    SearchRequest,
    SearchResponse,
    StatsResponse,
)
from app.services.search_engine import search_engine

router = APIRouter(prefix="/api")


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
