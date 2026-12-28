from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class DocumentSummary(BaseModel):
    model_config = ConfigDict(
        from_attributes=True,
        json_schema_extra={
            "example": {
                "id": 1,
                "filename": "incident_response_playbook.md",
                "file_type": "md",
                "file_size": 4820,
                "page_count": 1,
                "chunk_count": 8,
                "is_sample": True,
                "created_at": "2026-12-24T04:00:00Z",
            }
        },
    )

    id: int = Field(..., description="문서 고유 ID")
    filename: str = Field(..., description="원본 파일명")
    file_type: str = Field(..., description="파일 포맷 (pdf | md | txt)")
    file_size: int = Field(..., description="파일 크기 (bytes)")
    page_count: int = Field(..., description="페이지 수")
    chunk_count: int = Field(..., description="생성된 청크 수")
    is_sample: bool = Field(..., description="초기 시딩 샘플 문서 여부")
    created_at: datetime = Field(..., description="등록 시각 (UTC)")


class DocumentDetail(DocumentSummary):
    raw_text: str = Field(..., description="파싱된 문서 전체 원문")


class DocumentListResponse(BaseModel):
    documents: list[DocumentSummary] = Field(..., description="등록된 문서 목록")
    total: int = Field(..., description="총 문서 수")


class UploadErrorItem(BaseModel):
    filename: str = Field(..., description="실패한 파일명")
    reason: str = Field(..., description="실패 사유")


class UploadResponse(BaseModel):
    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "uploaded": [
                    {
                        "id": 5,
                        "filename": "release_notes.md",
                        "file_type": "md",
                        "file_size": 1024,
                        "page_count": 1,
                        "chunk_count": 2,
                        "is_sample": False,
                        "created_at": "2026-12-24T04:10:00Z",
                    }
                ],
                "errors": [],
                "total_uploaded": 1,
            }
        }
    )

    uploaded: list[DocumentSummary] = Field(..., description="업로드 및 인덱싱 성공 문서")
    errors: list[UploadErrorItem] = Field(default_factory=list, description="실패 항목 목록")
    total_uploaded: int = Field(..., description="성공한 파일 개수")


class ChunkRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    document_id: int
    chunk_index: int
    page_number: int | None = None
    section_title: str | None = None
    content: str
    char_start: int
    char_end: int
    token_count: int


class ChunkListResponse(BaseModel):
    document_id: int
    filename: str
    total: int
    chunks: list[ChunkRead]


class DeleteResponse(BaseModel):
    deleted_id: int
    filename: str
    message: str


class SearchRequest(BaseModel):
    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "query": "장애 발생 시 대응 절차는?",
                "top_k": 5,
                "document_ids": None,
                "alpha": 0.55,
            }
        }
    )

    query: str = Field(..., min_length=1, max_length=500, description="검색 질의어")
    top_k: int = Field(default=5, ge=1, le=20, description="반환할 최대 결과 수")
    document_ids: list[int] | None = Field(
        default=None,
        description="특정 문서 ID 목록으로 검색 범위 필터링 (None이면 전체 검색)",
    )
    file_types: list[str] | None = Field(
        default=None,
        description="파일 확장자 필터 (예: ['pdf', 'xlsx', 'docx']). None이면 전체 포맷 검색",
    )
    alpha: float = Field(
        default=0.55,
        ge=0.0,
        le=1.0,
        description="하이브리드 결합 가중치 (1.0=BM25 전용, 0.0=TF-IDF 코사인 전용)",
    )
    use_feedback_rerank: bool = Field(
        default=True,
        description="별점 피드백 기반 리랭킹(Boost/Penalty) 적용 여부",
    )


class SummarySentence(BaseModel):
    text: str = Field(..., description="근거 기반 요약 문장")
    citations: list[int] = Field(
        default_factory=list, description="인용된 출처 순위 번호 목록 (예: [1, 2])"
    )


class SummaryResult(BaseModel):
    text: str = Field(..., description="인라인 출처 번호가 포함된 전체 요약 텍스트")
    sentences: list[SummarySentence] = Field(default_factory=list)
    engine: str = Field(..., description="요약 엔진 식별자")


class SearchResultItem(BaseModel):
    rank: int
    chunk_id: int
    document_id: int
    filename: str
    file_type: str
    page_number: int | None = None
    section_title: str | None = None
    chunk_index: int
    char_start: int
    char_end: int
    score: float = Field(..., description="결합 하이브리드 점수 (0~1)")
    score_percent: float = Field(..., description="검색어 포함 정도를 반영한 일치율 (0~100)")
    bm25_score: float = Field(..., description="정규화된 BM25 점수 (0~1)")
    tfidf_score: float = Field(..., description="정규화된 TF-IDF 코사인 점수 (0~1)")
    feedback_boost: float = Field(default=0.0, description="피드백 리랭킹 보정치 (-0.25~+0.25)")
    content: str
    highlighted_html: str = Field(
        ..., description="HTML 이스케이프 및 <mark> 하이라이트가 적용된 안전한 스니펫"
    )
    prev_context: str | None = Field(default=None, description="이전 청크 문맥")
    next_context: str | None = Field(default=None, description="다음 청크 문맥")


class SearchResponse(BaseModel):
    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "query": "장애 발생 시 대응 절차는?",
                "total_hits": 2,
                "latency_ms": 4.2,
                "alpha": 0.55,
                "top_k": 5,
                "summary": {
                    "text": "P0/P1 장애 감지 후 5분 이내에 온콜 엔지니어가 상황실을 개설합니다 [1].",
                    "sentences": [
                        {
                            "text": "P0/P1 장애 감지 후 5분 이내에 온콜 엔지니어가 상황실을 개설합니다.",
                            "citations": [1],
                        }
                    ],
                    "engine": "extractive-hybrid-v1",
                },
                "results": [],
            }
        }
    )

    query: str
    total_hits: int
    latency_ms: float
    alpha: float
    top_k: int
    summary: SummaryResult
    results: list[SearchResultItem]


class SearchHistoryItem(BaseModel):
    query: str
    result_count: int
    created_at: datetime


class StatsResponse(BaseModel):
    total_documents: int
    total_chunks: int
    total_searches: int
    file_type_counts: dict[str, int]
    recent_searches: list[SearchHistoryItem]


class HealthResponse(BaseModel):
    status: str = "ok"
    documents: int
    chunks: int
    summary_engine: str = Field(default="extractive-hybrid-v1", description="현재 활성화된 요약 엔진")
    llm_provider: str = Field(default="extractive", description="요약 제공자 (extractive | ollama)")
    ollama_status: str = Field(
        default="disabled", description="Ollama 연결 상태 (ok | unreachable | disabled)"
    )


class RuntimeSettingsResponse(BaseModel):
    app_name: str
    app_version: str
    llm_provider: str
    summary_engine: str
    ollama_base_url: str
    ollama_model: str
    ollama_timeout_seconds: float
    ollama_status: str
    llm_max_hits: int
    llm_max_context_chars: int
    default_top_k: int
    default_alpha: float
    chunk_size: int
    chunk_overlap: int
    max_file_size_mb: int
    max_xlsx_rows: int
    allowed_scan_roots: list[str]


class SummarizerConfigUpdate(BaseModel):
    provider: Literal["extractive", "ollama"]
    ollama_base_url: str | None = Field(default=None, max_length=255)
    ollama_model: str | None = Field(default=None, min_length=1, max_length=120)
    timeout_seconds: float | None = Field(default=None, ge=1.0, le=120.0)


class NumericColumnStats(BaseModel):
    column: str
    count: int
    missing: int
    sum: float
    mean: float
    median: float
    min: float
    max: float


class ChartDataset(BaseModel):
    title: str
    chart_type: str = Field(..., description="bar | line | doughnut")
    label_column: str
    value_column: str
    labels: list[str]
    values: list[float]


class SheetAnalytics(BaseModel):
    sheet_name: str
    sheet_index: int
    total_rows: int
    total_columns: int
    missing_cells: int
    missing_ratio: float
    truncated: bool = False
    columns: list[str]
    numeric_stats: list[NumericColumnStats]
    charts: list[ChartDataset]
    preview_rows: list[list[str | int | float | None]]


class ExcelAnalyticsResponse(BaseModel):
    document_id: int
    filename: str
    total_sheets: int
    sheets: list[SheetAnalytics]


class FeedbackCreate(BaseModel):
    query: str = Field(..., min_length=1, max_length=500, description="평가 대상 검색 질의어")
    document_id: int = Field(..., ge=1, description="문서 ID")
    chunk_id: int = Field(..., ge=1, description="청크 ID")
    rating: int = Field(..., ge=1, le=5, description="관련도 별점 (1~5점)")
    bm25_score: float = Field(default=0.0, ge=0.0, le=1.0)
    tfidf_score: float = Field(default=0.0, ge=0.0, le=1.0)


class FeedbackRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    query: str
    document_id: int
    chunk_id: int
    rating: int
    bm25_score: float
    tfidf_score: float
    created_at: datetime
    recommended_alpha: float
    total_feedbacks: int


class FeedbackStatsResponse(BaseModel):
    total_feedbacks: int
    average_rating: float
    high_rating_count: int
    low_rating_count: int
    recommended_alpha: float
    default_alpha: float


class WatchedFolderCreate(BaseModel):
    folder_path: str = Field(..., min_length=1, max_length=1024, description="허용 루트 내부의 로컬 폴더 경로")
    display_name: str | None = Field(default=None, max_length=255, description="선택적 표시 이름")


class WatchedFolderRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    folder_path: str
    display_name: str
    last_synced_at: datetime | None = None
    last_added: int = 0
    last_updated: int = 0
    last_removed: int = 0
    file_count: int = 0
    created_at: datetime


class FolderSyncReport(BaseModel):
    folder_id: int
    folder_path: str
    added: int = 0
    updated: int = 0
    removed: int = 0
    skipped: int = 0
    errors: list[str] = Field(default_factory=list)
    synced_at: datetime


class FolderListResponse(BaseModel):
    folders: list[WatchedFolderRead]
    allowed_roots: list[str]
    total: int


class FolderDeleteResponse(BaseModel):
    deleted_id: int
    folder_path: str
    removed_documents: int
    message: str
