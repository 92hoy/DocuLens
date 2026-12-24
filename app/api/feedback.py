from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.db.database import get_db
from app.models.models import Chunk, Document, SearchFeedback
from app.schemas.schemas import FeedbackCreate, FeedbackRead, FeedbackStatsResponse
from app.services.feedback_ranker import feedback_ranker, serialize_query_tokens

router = APIRouter(prefix="/api/feedback", tags=["Feedback"])


@router.post(
    "",
    response_model=FeedbackRead,
    status_code=status.HTTP_201_CREATED,
    summary="검색 결과 별점(1~5점) 피드백 저장 및 가중치 학습",
    description="유사 검색어에서 고평점(4~5점) 청크/문서는 순위 가산점을, 저평점(1~2점) 결과는 감점을 받으며 추천 alpha가 자동 보정됩니다.",
)
def submit_feedback(
    payload: FeedbackCreate,
    db: Session = Depends(get_db),
) -> FeedbackRead:
    doc = db.query(Document.id).filter(Document.id == payload.document_id).first()
    if doc is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"문서(ID={payload.document_id})를 찾을 수 없습니다.",
        )

    chunk = (
        db.query(Chunk.id)
        .filter(Chunk.id == payload.chunk_id, Chunk.document_id == payload.document_id)
        .first()
    )
    if chunk is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"청크(ID={payload.chunk_id})를 해당 문서에서 찾을 수 없습니다.",
        )

    record = SearchFeedback(
        query=payload.query.strip()[:500],
        query_tokens=serialize_query_tokens(payload.query),
        document_id=payload.document_id,
        chunk_id=payload.chunk_id,
        rating=payload.rating,
        bm25_score=payload.bm25_score,
        tfidf_score=payload.tfidf_score,
    )
    db.add(record)
    db.commit()
    db.refresh(record)

    stats = feedback_ranker.compute_stats(db)
    return FeedbackRead(
        id=record.id,
        query=record.query,
        document_id=record.document_id,
        chunk_id=record.chunk_id,
        rating=record.rating,
        bm25_score=record.bm25_score,
        tfidf_score=record.tfidf_score,
        created_at=record.created_at,
        recommended_alpha=stats.recommended_alpha,
        total_feedbacks=stats.total_feedbacks,
    )


@router.get(
    "/stats",
    response_model=FeedbackStatsResponse,
    summary="누적 피드백 통계 및 학습된 추천 alpha 조회",
)
def get_feedback_stats(db: Session = Depends(get_db)) -> FeedbackStatsResponse:
    return feedback_ranker.compute_stats(db)
