# DocuLens Architecture

이 문서는 **DocuLens**의 모듈 구조, 파서 레지스트리, 엑셀 지표 프로파일링, 하이브리드 검색 및 피드백 리랭킹 수식, 로컬 폴더 동기화 보안 모델을 정리합니다.

![DocuLens Architecture](docs/images/architecture.png)

---

## 1. 확장형 파서 레지스트리 (`app/services/parsers/`)

모든 문서 포맷 파서는 `BaseParser` 전략 인터페이스를 구현하며 `ParserRegistry`에 확장자별로 등록됩니다.

- **`base.py`**: `DocumentParseError`, `ParsedSection`, `ParsedDocument`, `clean_text()`, `decode_text_bytes()`, `assemble_document()` (항상 `raw_text[char_start:char_end] == text` 불변식 보장)
- **`text_parsers.py`**: `PdfParser` (`pypdf` 페이지 단위 오류 격리), `MarkdownParser` (2단계 헤딩 브레드크럼), `TxtParser` (UTF-8 / CP949 / EUC-KR 폴백)
- **`docx_parser.py`**: `doc.element.body`를 XML 읽기 순서대로 순회해 `Heading 1~3` 계층과 표(`컬럼: 값`)를 정확한 섹션에 부착
- **`xlsx_parser.py`**: `openpyxl(data_only=True, read_only=True)` 기반 멀티시트 추출(`시트명 -> section_title`, `시트 순번 -> page_number`, `MAX_XLSX_ROWS` 상한)
- **`registry.py` / `parser.py`**: 신규 포맷 추가 시 API 코드 변경 없이 자동 반영되는 중앙 디스패처

---

## 2. 공통 인제스천 계층 (`app/services/ingestion.py`)

파일 업로드(`api/documents.py`), 초기 샘플 시딩(`services/seeder.py`), 로컬 폴더 증분 동기화(`services/folder_sync.py`)는 모두 아래 공통 헬퍼를 통해 동일한 청킹·메타데이터 계약으로 DB에 저장됩니다.

- `replace_document_chunks(db, doc, parsed)`: 기존 청크를 안전하게 정리하고 경계 보존 청크를 재생성
- `persist_parsed_document(db, parsed, ...)`: `Document` 레코드와 `Chunk` 레코드를 단일 트랜잭션 흐름으로 삽입

---

## 3. 엑셀 자동 지표 프로파일링 (`app/services/excel_analytics.py`)

`GET /api/documents/{id}/analytics` 호출 시 시트별로 다음 정보를 산출합니다.

- 요약 KPI: `total_rows`, `total_columns`, `missing_cells`, `missing_ratio` (%)
- 숫자 컬럼 자동 탐지: `bool` 값을 명시적으로 제외하고 비어 있지 않은 값 중 60% 이상이 수치인 컬럼에 대해 `sum`, `mean`, `median`, `min`, `max` 산출
- 차트 추천 데이터셋: 날짜/기간 패턴 헤더 또는 값 비율(≥ 60%)이면 `line` 추이 차트, 아니면 `bar` 차트 + 비중 분포 `doughnut` 차트를 자동 구성(다수 카테고리는 `"기타"`로 병합)
- 미리보기 테이블: 최대 20행(`preview_limit=20`)

---

## 4. 하이브리드 검색 & 피드백 학습형 리랭킹

### 4.1 BM25 + TF-IDF Min-Max 결합 (`app/services/search_engine.py`)
1. `document_ids` 및 `file_types` 필터를 정규화 이전에 먼저 적용합니다.
2. `BM25Okapi`(NFKC 소문자 단어 + 2-gram)와 `TfidfVectorizer`(`char_wb` 2~4-gram, `sublinear_tf=True`) 점수를 안전한 Min-Max 정규화로 `[0, 1]` 범위로 맞춥니다.
3. 노이즈 게이트: 핵심 단어(조사 제거 어간) 일치 또는 `raw_tfidf >= 0.09`를 만족하는 후보만 통과시켜 난수 질의 오탐을 차단합니다.

### 4.2 별점(1~5점) 피드백 리랭커 (`app/services/feedback_ranker.py`)
- **질의 유사도**: $J(T_q, T_f) = \frac{|T_q \cap T_f|}{|T_q \cup T_f|}$ ($J \ge 0.25$인 과거 피드백만 반영)
- **중심화 평점 신호**: $r = \frac{\text{rating} - 3}{2} \in [-1, +1]$
- **클램핑 보정치**: 청크 단위(`[-0.22, +0.22]`) + 문서 단위(`[-0.08, +0.08]`)를 합산 후 `[-0.25, +0.25]`로 제한해 소수 사용자의 과도한 왜곡을 방지합니다.
- **적응형 추천 `alpha`**: 고평점(`rating >= 4`) 샘플의 BM25 기여 비율을 `PRIOR_STRENGTH=5` 베이지안 스무딩으로 기본값(`0.55`)과 결합하고 `[0.20, 0.85]` 범위로 제한합니다.

---

## 5. 로컬 폴더 재귀 스캔 보안 모델 (`app/services/folder_sync.py`)

퍼블릭 배포 및 로컬 운영 시 임의 파일 열람(LFI)을 원천 차단하기 위해 다층 방어를 적용합니다.

1. **Null 바이트 & `..` 차단**: 경로 정규화 이전에 명시적 `..` 세그먼트와 `\x00`을 거부(`403`).
2. **민감 시스템 경로 차단**: `/etc`, `/root`, `/proc`, `/sys`, `/dev`, `/var/run`, `/boot`, `~/.ssh`, `~/.aws`, `C:\Windows` 등 무조건 거부.
3. **Allowlist Sandbox (`ALLOWED_SCAN_ROOTS`)**: `Path.resolve()` 후 `is_relative_to(allowed_root)`를 만족하는 경로만 허용.
4. **심볼릭 링크 탈출 차단**: `rglob("*")`로 탐색한 모든 파일에 `resolve(strict=True)`를 적용해 감시 폴더와 허용 루트 외부를 가리키는 심볼릭 링크를 건너뛰고 오류 리포트에 기록.
5. **리소스 상한**: `MAX_SCAN_FILES`(기본 200개), `MAX_FILE_SIZE_MB`(기본 15MB)로 과대 스캔을 제한.
6. **증분 동기화**: `source_path` + SHA-256 `content_hash` + `source_mtime` 비교로 신규 추가/수정 재인덱싱/삭제 정리/미변경 스킵을 수행하고 변경 발생 시에만 인덱스를 재구축합니다.

---

## 6. XSS 방어 & 확장 포인트

- **하이라이트 XSS 이중 방어**: 서버(`highlighter.py`)는 raw 텍스트 기준 스팬 병합 후 모든 조각을 `html.escape(..., quote=True)` 처리하며, 클라이언트(`app.js`)는 네이티브 `setHTML` 또는 `DOMParser` allowlist(`#text`, `<mark>`)만 허용합니다.
- **Vector DB / LLM 확장**: `HybridSearchEngine`에 밀집 임베딩 검색기를 RRF로 결합하거나, `BaseSummarizer` ABC를 상속한 OpenAI/Gemini 요약기를 `search_engine.set_summarizer(...)`로 교체할 수 있습니다.
