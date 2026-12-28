from dataclasses import dataclass
import re
import threading
import time
import unicodedata

import numpy as np
from rank_bm25 import BM25Okapi
from sklearn.feature_extraction.text import TfidfVectorizer
from sqlalchemy.orm import Session

from app.models.models import Chunk, Document, SearchLog
from app.schemas.schemas import SearchResponse, SearchResultItem
from app.services.highlighter import extract_highlight_terms, highlight_text
from app.services.summarizer import BaseSummarizer, ExtractiveSummarizer, HitForSummary

_TOKEN_RE = re.compile(r"[0-9A-Za-z가-힣]+")


@dataclass(slots=True)
class IndexedChunk:
    chunk_id: int
    document_id: int
    filename: str
    file_type: str
    page_number: int | None
    section_title: str | None
    chunk_index: int
    char_start: int
    char_end: int
    content: str
    content_hash: str


def tokenize_for_bm25(text: str) -> list[str]:
    """Composite tokenizer: normalized word tokens + character 2-grams for Korean/English recall."""
    normalized = unicodedata.normalize("NFKC", text or "").lower()
    tokens: list[str] = []
    for word in _TOKEN_RE.findall(normalized):
        tokens.append(word)
        if len(word) >= 2:
            for i in range(len(word) - 1):
                tokens.append(word[i : i + 2])
    return tokens


def _min_max_normalize(values: np.ndarray, *, treat_constant_positive_as_raw: bool = False) -> np.ndarray:
    """Safely normalize a 1D score array into [0, 1]."""
    if values.size == 0:
        return values
    v_min = float(np.min(values))
    v_max = float(np.max(values))
    if v_max <= 1e-12:
        return np.zeros_like(values, dtype=np.float64)
    if (v_max - v_min) <= 1e-12:
        if treat_constant_positive_as_raw:
            return np.clip(values, 0.0, 1.0)
        return np.ones_like(values, dtype=np.float64)
    return (values - v_min) / (v_max - v_min)


def _query_coverage(query: str, text: str) -> float:
    """Return how much of the query's vocabulary appears in `text`, from 0 to 1.

    Min-Max scores only rank candidates against each other, so the best one always reaches 1.0.
    Coverage adds the missing absolute signal of whether that best candidate matches at all.
    """
    haystack = unicodedata.normalize("NFKC", text).lower()
    words = _TOKEN_RE.findall(unicodedata.normalize("NFKC", query).lower())
    word_variants = [variants for word in words if (variants := extract_highlight_terms(word))]
    if not word_variants:
        # Only single letters or stopwords were typed, so match them literally.
        word_variants = [[word] for word in words]
    if not word_variants:
        return 0.0

    total = 0.0
    for variants in word_variants:
        if any(variant in haystack for variant in variants):
            total += 1.0
            continue
        # Inflected Korean words ("연락하나요") still share part of their stem with the text.
        stem = min(variants, key=len)
        pairs = [stem[i : i + 2] for i in range(len(stem) - 1)]
        if pairs:
            total += sum(pair in haystack for pair in pairs) / len(pairs)
    return total / len(word_variants)


class HybridSearchEngine:
    """Thread-safe in-memory hybrid index combining BM25Okapi and TF-IDF char_wb cosine similarity."""

    def __init__(self, summarizer: BaseSummarizer | None = None) -> None:
        self._lock = threading.RLock()
        self._chunks: list[IndexedChunk] = []
        self._bm25: BM25Okapi | None = None
        self._tfidf_vectorizer: TfidfVectorizer | None = None
        self._tfidf_matrix = None
        self._summarizer: BaseSummarizer = summarizer or ExtractiveSummarizer()

    def set_summarizer(self, summarizer: BaseSummarizer) -> None:
        with self._lock:
            self._summarizer = summarizer

    @property
    def summarizer(self) -> BaseSummarizer:
        with self._lock:
            return self._summarizer

    @property
    def chunk_count(self) -> int:
        with self._lock:
            return len(self._chunks)

    def rebuild_from_db(self, db: Session) -> int:
        """Reload all chunks from the database and rebuild both BM25 and TF-IDF indexes."""
        rows = (
            db.query(Chunk, Document.filename, Document.file_type, Document.content_hash)
            .join(Document, Chunk.document_id == Document.id)
            .order_by(Chunk.document_id.asc(), Chunk.chunk_index.asc())
            .all()
        )

        indexed: list[IndexedChunk] = [
            IndexedChunk(
                chunk_id=chunk.id,
                document_id=chunk.document_id,
                filename=filename,
                file_type=file_type,
                page_number=chunk.page_number,
                section_title=chunk.section_title,
                chunk_index=chunk.chunk_index,
                char_start=chunk.char_start,
                char_end=chunk.char_end,
                content=chunk.content,
                content_hash=content_hash,
            )
            for chunk, filename, file_type, content_hash in rows
        ]

        if not indexed:
            with self._lock:
                self._chunks = []
                self._bm25 = None
                self._tfidf_vectorizer = None
                self._tfidf_matrix = None
            return 0

        corpus_texts = [
            f"{item.section_title or ''} {item.filename} {item.content}".strip()
            for item in indexed
        ]
        tokenized_corpus = [tokenize_for_bm25(text) or ["_empty"] for text in corpus_texts]
        bm25 = BM25Okapi(tokenized_corpus)

        vectorizer = TfidfVectorizer(
            analyzer="char_wb",
            ngram_range=(2, 4),
            sublinear_tf=True,
            lowercase=True,
        )
        tfidf_matrix = vectorizer.fit_transform(corpus_texts)

        with self._lock:
            self._chunks = indexed
            self._bm25 = bm25
            self._tfidf_vectorizer = vectorizer
            self._tfidf_matrix = tfidf_matrix

        return len(indexed)

    def _fetch_adjacent_context(
        self, db: Session, document_id: int, chunk_index: int
    ) -> tuple[str | None, str | None]:
        neighbors = (
            db.query(Chunk.chunk_index, Chunk.content)
            .filter(
                Chunk.document_id == document_id,
                Chunk.chunk_index.in_([chunk_index - 1, chunk_index + 1]),
            )
            .all()
        )
        prev_ctx = None
        next_ctx = None
        for idx, content in neighbors:
            if idx == chunk_index - 1:
                prev_ctx = content
            elif idx == chunk_index + 1:
                next_ctx = content
        return prev_ctx, next_ctx

    def search(
        self,
        db: Session,
        query: str,
        top_k: int = 5,
        document_ids: list[int] | None = None,
        file_types: list[str] | None = None,
        alpha: float = 0.55,
        use_feedback_rerank: bool = True,
        log_search: bool = True,
    ) -> SearchResponse:
        """Run hybrid search, fuse normalized scores, highlight matches, and summarize."""
        started = time.perf_counter()
        cleaned_query = query.strip()

        with self._lock:
            chunks = list(self._chunks)
            bm25 = self._bm25
            vectorizer = self._tfidf_vectorizer
            tfidf_matrix = self._tfidf_matrix
            summarizer = self._summarizer

        if not cleaned_query or not chunks or bm25 is None or vectorizer is None or tfidf_matrix is None:
            latency_ms = round((time.perf_counter() - started) * 1000, 2)
            summary = summarizer.summarize(cleaned_query, [])
            if log_search and cleaned_query:
                self._record_log(db, cleaned_query, top_k, alpha, 0, latency_ms)
            return SearchResponse(
                query=cleaned_query,
                total_hits=0,
                latency_ms=latency_ms,
                alpha=alpha,
                top_k=top_k,
                summary=summary,
                results=[],
            )

        allowed_ids = set(document_ids) if document_ids is not None else None
        allowed_types = (
            {ft.strip().lower().lstrip(".") for ft in file_types if ft and ft.strip()}
            if file_types is not None
            else None
        )

        candidate_indices = [
            i
            for i, item in enumerate(chunks)
            if (allowed_ids is None or item.document_id in allowed_ids)
            and (allowed_types is None or item.file_type.lower() in allowed_types)
        ]

        if not candidate_indices:
            latency_ms = round((time.perf_counter() - started) * 1000, 2)
            summary = summarizer.summarize(cleaned_query, [])
            if log_search:
                self._record_log(db, cleaned_query, top_k, alpha, 0, latency_ms)
            return SearchResponse(
                query=cleaned_query,
                total_hits=0,
                latency_ms=latency_ms,
                alpha=alpha,
                top_k=top_k,
                summary=summary,
                results=[],
            )

        query_tokens = tokenize_for_bm25(cleaned_query)
        raw_bm25_all = np.asarray(bm25.get_scores(query_tokens), dtype=np.float64)
        raw_bm25_all = np.maximum(raw_bm25_all, 0.0)

        q_vec = vectorizer.transform([cleaned_query])
        raw_tfidf_all = (tfidf_matrix @ q_vec.T).toarray().ravel().astype(np.float64)
        raw_tfidf_all = np.maximum(raw_tfidf_all, 0.0)

        cand_arr = np.asarray(candidate_indices, dtype=np.int64)
        cand_bm25 = raw_bm25_all[cand_arr]
        cand_tfidf = raw_tfidf_all[cand_arr]

        norm_bm25 = _min_max_normalize(cand_bm25, treat_constant_positive_as_raw=False)
        norm_tfidf = _min_max_normalize(cand_tfidf, treat_constant_positive_as_raw=True)
        combined = alpha * norm_bm25 + (1.0 - alpha) * norm_tfidf

        from app.services.feedback_ranker import MAX_TOTAL_ADJUSTMENT, feedback_ranker

        q_word_tokens = set(extract_highlight_terms(cleaned_query)) or {
            t for t in _TOKEN_RE.findall(unicodedata.normalize("NFKC", cleaned_query).lower()) if len(t) >= 2
        }

        chunk_adj: dict[int, float] = {}
        doc_adj: dict[int, float] = {}
        if use_feedback_rerank:
            cand_chunk_ids = {chunks[i].chunk_id for i in candidate_indices}
            cand_doc_ids = {chunks[i].document_id for i in candidate_indices}
            chunk_adj, doc_adj = feedback_ranker.compute_adjustments(
                db=db,
                query=cleaned_query,
                candidate_chunk_ids=cand_chunk_ids,
                candidate_doc_ids=cand_doc_ids,
            )

        scored_candidates: list[tuple[float, float, float, float, float, float, int]] = []
        for local_pos, global_idx in enumerate(candidate_indices):
            r_bm25 = float(cand_bm25[local_pos])
            r_tfidf = float(cand_tfidf[local_pos])
            c_meta = chunks[global_idx]
            chunk_lower = (
                f"{c_meta.section_title or ''} {c_meta.filename} {c_meta.content}"
            ).lower()
            has_exact_word = any(wt in chunk_lower for wt in q_word_tokens)
            if not has_exact_word and r_tfidf < 0.09:
                continue
            if r_bm25 <= 0.0 and r_tfidf < 0.04:
                continue

            raw_boost = chunk_adj.get(c_meta.chunk_id, 0.0) + doc_adj.get(c_meta.document_id, 0.0)
            boost = max(-MAX_TOTAL_ADJUSTMENT, min(MAX_TOTAL_ADJUSTMENT, raw_boost))
            final_score = max(0.0, min(1.0, float(combined[local_pos]) + boost))

            scored_candidates.append(
                (
                    final_score,
                    r_tfidf,
                    r_bm25,
                    float(norm_bm25[local_pos]),
                    float(norm_tfidf[local_pos]),
                    boost,
                    global_idx,
                )
            )

        scored_candidates.sort(key=lambda item: (item[0], item[1], item[2]), reverse=True)

        # The same file can be registered twice (sample + synced folder); show each passage once.
        top_items: list[tuple[float, float, float, float, float, float, int]] = []
        seen_passages: set[tuple[str, int]] = set()
        for candidate in scored_candidates:
            c_meta = chunks[candidate[-1]]
            passage = (c_meta.content_hash, c_meta.chunk_index)
            if passage in seen_passages:
                continue
            seen_passages.add(passage)
            top_items.append(candidate)
            if len(top_items) >= top_k:
                break

        # Scale the displayed percentage by the best match so weak result sets look weak.
        # One shared factor keeps percentages in the same order as the ranking.
        match_strength = max(
            (
                _query_coverage(
                    cleaned_query,
                    f"{chunks[i].section_title or ''} {chunks[i].filename} {chunks[i].content}",
                )
                for *_, i in top_items
            ),
            default=0.0,
        )

        results: list[SearchResultItem] = []
        summary_hits: list[HitForSummary] = []

        for rank, (comb_score, _, _, n_bm25, n_tfidf, boost, global_idx) in enumerate(top_items, start=1):
            c = chunks[global_idx]
            prev_ctx, next_ctx = self._fetch_adjacent_context(db, c.document_id, c.chunk_index)
            score_rounded = round(comb_score, 4)

            results.append(
                SearchResultItem(
                    rank=rank,
                    chunk_id=c.chunk_id,
                    document_id=c.document_id,
                    filename=c.filename,
                    file_type=c.file_type,
                    page_number=c.page_number,
                    section_title=c.section_title,
                    chunk_index=c.chunk_index,
                    char_start=c.char_start,
                    char_end=c.char_end,
                    score=score_rounded,
                    score_percent=round(score_rounded * match_strength * 100, 1),
                    bm25_score=round(n_bm25, 4),
                    tfidf_score=round(n_tfidf, 4),
                    feedback_boost=round(boost, 4),
                    content=c.content,
                    highlighted_html=highlight_text(c.content, cleaned_query),
                    prev_context=prev_ctx,
                    next_context=next_ctx,
                )
            )
            summary_hits.append(
                HitForSummary(
                    rank=rank,
                    filename=c.filename,
                    section_title=c.section_title,
                    content=c.content,
                    score=score_rounded,
                )
            )

        # Summarization (including local LLM HTTP calls) runs strictly outside self._lock
        # so index reads, chunk_count checks, and document rebuilds never block.
        summary = summarizer.summarize(cleaned_query, summary_hits)
        latency_ms = round((time.perf_counter() - started) * 1000, 2)

        if log_search:
            self._record_log(db, cleaned_query, top_k, alpha, len(results), latency_ms)

        return SearchResponse(
            query=cleaned_query,
            total_hits=len(results),
            latency_ms=latency_ms,
            alpha=alpha,
            top_k=top_k,
            summary=summary,
            results=results,
        )

    def _record_log(
        self,
        db: Session,
        query: str,
        top_k: int,
        alpha: float,
        result_count: int,
        latency_ms: float,
    ) -> None:
        log = SearchLog(
            query=query[:500],
            top_k=top_k,
            alpha=alpha,
            result_count=result_count,
            latency_ms=latency_ms,
        )
        db.add(log)
        db.commit()


search_engine = HybridSearchEngine()
