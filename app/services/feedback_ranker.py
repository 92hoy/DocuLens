"""Feedback-driven reranking and adaptive hybrid weight (`alpha`) learner.

Scoring & safety invariants:
1. Query Similarity:
   Tokens are extracted via `extract_highlight_terms` (NFKC normalized, Korean particle stripped).
   For each historical feedback record with token set T_f and current query token set T_q:
       J(T_q, T_f) = |T_q ∩ T_f| / |T_q ∪ T_f|
   Only feedback with J >= SIMILARITY_THRESHOLD (0.25) contributes to reranking.

2. Centered Rating Signal:
       r = (rating - 3) / 2.0    # 5 -> +1.0, 4 -> +0.5, 3 -> 0.0, 2 -> -0.5, 1 -> -1.0

3. Bounded Boost / Penalty (prevents runaway distortion from repeated ratings):
   - Chunk-level adjustment: mean(J * r) * 0.22, clamped to [-0.22, +0.22]
   - Document-level adjustment: mean(J * r) * 0.08, clamped to [-0.08, +0.08]
   - Total adjustment = clamp(chunk_adj + doc_adj, -0.25, +0.25)

4. Adaptive Alpha Learning (Bayesian smoothed over high-rated feedback):
   Using records with rating >= 4 weighted by w_i = (rating_i - 3) / 2.0:
       empirical_alpha = Σ(w_i * bm25_i) / (Σ(w_i * (bm25_i + tfidf_i)) + ε)
       shrinkage = n / (n + PRIOR_STRENGTH)    # PRIOR_STRENGTH = 5
       recommended_alpha = clamp((1 - shrinkage) * default_alpha + shrinkage * empirical_alpha, 0.20, 0.85)
"""

from sqlalchemy.orm import Session

from app.core.config import settings
from app.models.models import SearchFeedback
from app.schemas.schemas import FeedbackStatsResponse
from app.services.highlighter import extract_highlight_terms

SIMILARITY_THRESHOLD = 0.25
CHUNK_BOOST_SCALE = 0.22
DOC_BOOST_SCALE = 0.08
MAX_TOTAL_ADJUSTMENT = 0.25
PRIOR_STRENGTH = 5.0
ALPHA_MIN = 0.20
ALPHA_MAX = 0.85


def serialize_query_tokens(query: str) -> str:
    """Serialize normalized unique query tokens for fast Jaccard matching."""
    terms = sorted(set(extract_highlight_terms(query)))
    return " ".join(terms)


def _token_set(raw_tokens: str, fallback_query: str = "") -> set[str]:
    if raw_tokens:
        return {t for t in raw_tokens.split() if t}
    return set(extract_highlight_terms(fallback_query))


def _jaccard(a: set[str], b: set[str]) -> float:
    if not a or not b:
        return 0.0
    inter = len(a & b)
    if inter == 0:
        return 0.0
    return inter / len(a | b)


def _clamp(value: float, low: float, high: float) -> float:
    return max(low, min(high, value))


class FeedbackRanker:
    """Computes bounded reranking adjustments and adaptive alpha recommendations from DB feedback."""

    def compute_adjustments(
        self,
        db: Session,
        query: str,
        candidate_chunk_ids: set[int],
        candidate_doc_ids: set[int],
    ) -> tuple[dict[int, float], dict[int, float]]:
        """Return `(chunk_adjustments, doc_adjustments)` maps derived from similar-query ratings."""
        q_tokens = set(extract_highlight_terms(query))
        if not q_tokens or not candidate_chunk_ids:
            return {}, {}

        rows = (
            db.query(
                SearchFeedback.query,
                SearchFeedback.query_tokens,
                SearchFeedback.document_id,
                SearchFeedback.chunk_id,
                SearchFeedback.rating,
            )
            .filter(SearchFeedback.document_id.in_(candidate_doc_ids))
            .all()
        )
        if not rows:
            return {}, {}

        chunk_weighted_sum: dict[int, float] = {}
        chunk_weight_total: dict[int, float] = {}
        doc_weighted_sum: dict[int, float] = {}
        doc_weight_total: dict[int, float] = {}

        for fb_query, fb_tokens_raw, doc_id, chunk_id, rating in rows:
            fb_tokens = _token_set(fb_tokens_raw, fb_query)
            sim = _jaccard(q_tokens, fb_tokens)
            if sim < SIMILARITY_THRESHOLD:
                continue

            signal = (rating - 3) / 2.0
            if signal == 0.0:
                continue

            doc_weighted_sum[doc_id] = doc_weighted_sum.get(doc_id, 0.0) + (sim * signal)
            doc_weight_total[doc_id] = doc_weight_total.get(doc_id, 0.0) + sim

            if chunk_id in candidate_chunk_ids:
                chunk_weighted_sum[chunk_id] = chunk_weighted_sum.get(chunk_id, 0.0) + (sim * signal)
                chunk_weight_total[chunk_id] = chunk_weight_total.get(chunk_id, 0.0) + sim

        chunk_adjustments: dict[int, float] = {}
        for cid in candidate_chunk_ids:
            if chunk_weight_total.get(cid, 0.0) > 0:
                c_mean = chunk_weighted_sum[cid] / chunk_weight_total[cid]
                chunk_adjustments[cid] = _clamp(
                    c_mean * CHUNK_BOOST_SCALE, -CHUNK_BOOST_SCALE, CHUNK_BOOST_SCALE
                )

        doc_adjustments: dict[int, float] = {}
        for did, w_total in doc_weight_total.items():
            if w_total > 0:
                d_mean = doc_weighted_sum[did] / w_total
                doc_adjustments[did] = _clamp(
                    d_mean * DOC_BOOST_SCALE, -DOC_BOOST_SCALE, DOC_BOOST_SCALE
                )

        return chunk_adjustments, doc_adjustments

    def compute_stats(self, db: Session) -> FeedbackStatsResponse:
        """Compute aggregate rating counts and Bayesian-smoothed recommended alpha weight."""
        rows = db.query(
            SearchFeedback.rating,
            SearchFeedback.bm25_score,
            SearchFeedback.tfidf_score,
        ).all()

        default_alpha = settings.DEFAULT_ALPHA
        total = len(rows)
        if total == 0:
            return FeedbackStatsResponse(
                total_feedbacks=0,
                average_rating=0.0,
                high_rating_count=0,
                low_rating_count=0,
                recommended_alpha=default_alpha,
                default_alpha=default_alpha,
            )

        avg_rating = round(sum(r[0] for r in rows) / total, 2)
        high_rows = [r for r in rows if r[0] >= 4]
        low_count = sum(1 for r in rows if r[0] <= 2)

        bm25_weighted = 0.0
        total_weighted = 0.0
        for rating, b_score, t_score in high_rows:
            w = (rating - 3) / 2.0
            bm25_weighted += w * max(0.0, float(b_score))
            total_weighted += w * (max(0.0, float(b_score)) + max(0.0, float(t_score)))

        if total_weighted > 1e-6 and high_rows:
            empirical_alpha = bm25_weighted / total_weighted
            shrinkage = len(high_rows) / (len(high_rows) + PRIOR_STRENGTH)
            recommended = (1.0 - shrinkage) * default_alpha + shrinkage * empirical_alpha
            recommended = round(_clamp(recommended, ALPHA_MIN, ALPHA_MAX), 2)
        else:
            recommended = default_alpha

        return FeedbackStatsResponse(
            total_feedbacks=total,
            average_rating=avg_rating,
            high_rating_count=len(high_rows),
            low_rating_count=low_count,
            recommended_alpha=recommended,
            default_alpha=default_alpha,
        )


feedback_ranker = FeedbackRanker()
