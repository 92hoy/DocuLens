# DocuLens Architecture

이 문서는 **DocuLens**의 내부 설계 원칙, 청킹 전략, 하이브리드 검색 스코어링 수식, 보안 모델 및 확장 포인트를 정리합니다.

---

## 1. 전체 파이프라인 아키텍처

```mermaid
flowchart TB
    subgraph Ingestion["문서 수집 및 파싱"]
        U["POST /api/documents/upload"] --> P["Parser (PDF / MD / TXT)"]
        S["Sample Seeder"] --> P
        P --> C["Boundary-Aware Chunker"]
        C --> DB[("SQLite (SQLAlchemy 2.0)<br/>documents / chunks / search_logs")]
    end

    subgraph Index["인메모리 하이브리드 인덱스 (Thread-Safe RLock)"]
        DB -->|"rebuild_from_db()"| BM["BM25Okapi<br/>Word + 2-gram"]
        DB -->|"rebuild_from_db()"| TF["TfidfVectorizer<br/>char_wb 2~4-gram"]
    end

    subgraph Query["검색 및 응답 생성"]
        Q["POST /api/search"] --> BM
        Q --> TF
        BM --> F["Min-Max 정규화 & 가중 결합"]
        TF --> F
        F --> CTX["전후 청크 문맥 조회"]
        F --> HL["XSS-Safe Highlighter"]
        F --> SUM["BaseSummarizer<br/>(ExtractiveSummarizer)"]
    end
```

---

## 2. 데이터 모델 설계

- **`documents`**: 원본 메타데이터(`filename`, `file_type`, `file_size`, `content_hash`, `page_count`, `chunk_count`, `is_sample`, `raw_text`, `created_at`)를 저장합니다. `stored_path`는 물리 파일 삭제 시 `upload_dir` 내부 경로인지 검증(`is_relative_to`)해 `sample_docs/`나 상위 경로의 오삭제를 방지합니다.
- **`chunks`**: `document_id`에 `ON DELETE CASCADE` 외래키를 걸고 `chunk_index`, `page_number`, `section_title`, `char_start`, `char_end`, `token_count`를 함께 보존합니다.
- **`search_logs`**: 질의어, `top_k`, `alpha`, `result_count`, `latency_ms`를 기록해 최근 검색어 UI 및 성능 관측에 활용합니다.

---

## 3. 문서 파싱 및 스마트 청킹 전략

1. **포맷별 구조 보존 (`app/services/parser.py`)**
   - **PDF**: `pypdf.PdfReader`로 페이지별 텍스트를 안전하게 추출하고, 제어문자(`\x00`) 제거 및 `NFC` 정규화를 수행합니다. 빈 페이지나 개별 페이지 디코딩 오류로 전체 문서 색인이 실패하지 않도록 격리 처리합니다.
   - **Markdown**: `#`/`##`/`###` 헤딩 스택을 추적해 상위 2단계 브레드크럼(`섹션 > 하위 섹션`)을 `section_title`로 기록합니다.
   - **TXT**: `utf-8-sig` → `utf-8` → `cp949` → `euc-kr` → `latin-1` 순으로 안전 디코딩합니다.

2. **경계 보존 + 오버랩 청킹 (`app/services/chunker.py`)**
   - 문단 경계(`\n\n`) → 문장 경계(`(?<=[.!?。])\s+|\n+`) → 공백 기준 분할 순으로 내려가 문맥 절단을 최소화합니다.
   - 모든 청크는 `parsed.raw_text[char_start:char_end] == content` 불변식을 만족합니다.
   - 기본값은 `chunk_size=500`, `chunk_overlap=100`이며 연속된 청크가 문맥을 겹쳐 검색 시 경계 문장이 누락되지 않도록 설계했습니다.

---

## 4. 하이브리드 검색 스코어링 수식

후보 청크 집합 $C$ (전체 또는 `document_ids` 필터 집합)에 대해 두 점수를 산출합니다.

1. **BM25 (`rank-bm25`)**
   - 복합 토크나이저 `tokenize_for_bm25`: NFKC 정규화 후 소문자 영숫자/한글 단어 토큰과 길이 2 이상의 모든 문자 2-gram을 함께 색인합니다.
   - 한국어 교착어 특성상 `"장애가"`, `"장애를"`, `"장애대응"`처럼 변형된 형태가 들어와도 2-gram 토큰이 겹쳐 높은 재현율을 보장합니다.
   - 음수 IDF 엣지 케이스는 `max(raw_bm25, 0.0)`으로 클램핑합니다.

2. **TF-IDF 코사인 유사도 (`scikit-learn`)**
   - `TfidfVectorizer(analyzer="char_wb", ngram_range=(2, 4), sublinear_tf=True, lowercase=True)`를 사용해 단어 경계를 보존하는 부분 문자열 벡터 공간을 구성합니다.
   - 질의 벡터와의 코사인 유사도는 희소 행렬 내적으로 빠르게 계산됩니다.

3. **안전한 Min-Max 정규화 및 가중 결합**

   $$\widehat{s}_i = \begin{cases} 0 & \text{if } \max(s) \le \epsilon \\ \text{clip}(s_i, 0, 1) \text{ or } 1 & \text{if } \max(s) - \min(s) \le \epsilon \\ \dfrac{s_i - \min(s)}{\max(s) - \min(s)} & \text{otherwise} \end{cases}$$

   $$\text{combined}_i = \alpha \cdot \widehat{\text{BM25}}_i + (1 - \alpha) \cdot \widehat{\text{TF-IDF}}_i$$

   무관한 노이즈 청크를 제외하기 위해 `raw_bm25 > 0.0 or raw_tfidf >= 0.04` 임계값 게이트를 적용합니다.

---

## 5. XSS 방어 및 하이라이트 설계

- **서버 계층 (`app/services/highlighter.py`)**: Raw 텍스트에서 일치 스팬 `(start, end)`를 먼저 계산해 병합한 뒤, 매칭 구간과 비매칭 구간 **모두** `html.escape(..., quote=True)`를 통과시켜 오직 `<mark>...</mark>` 태그만 삽입합니다.
- **클라이언트 계층 (`app/static/app.js`)**: 원시 `innerHTML` 대입을 금지하고, 브라우저 네이티브 Sanitizer API(`element.setHTML` + `{ elements: ["mark"], attributes: [] }`)를 우선 사용합니다. 미지원 브라우저는 `DOMParser` 트리를 순회하여 `#text` 노드와 `<mark>` 요소만 수동으로 생성합니다.

---

## 6. 확장 포인트

### A. Vector DB 및 밀집 임베딩(Dense Retrieval) 결합
- `HybridSearchEngine`의 `rebuild_from_db()` 및 `search()` 내부에 Qdrant / Chroma / pgvector 기반 밀집 검색기를 추가하면 3-way RRF(Reciprocal Rank Fusion) 하이브리드 검색으로 손쉽게 확장할 수 있습니다.
- `Chunk.id`가 SQLite와 검색 인덱스 간 공통 키로 유지되므로 기존 스키마 변경 없이 임베딩 테이블만 추가하면 됩니다.

### B. LLM 생성형 RAG 전환 (`BaseSummarizer`)
- `app/services/summarizer.py`의 `BaseSummarizer` ABC를 상속해 OpenAI, Gemini, Ollama 등 원하는 LLM 클라이언트를 구현할 수 있습니다.
- LLM 타임아웃이나 API 장애 시 `ExtractiveSummarizer`로 자동 폴백(Circuit Breaker)하도록 구성하면 높은 가용성을 유지할 수 있습니다.
