from app.models.models import Chunk, Document, SearchFeedback
from app.services.feedback_ranker import FeedbackRanker, MAX_TOTAL_ADJUSTMENT
from app.services.search_engine import HybridSearchEngine


def test_feedback_boost_and_penalty_reranking(seeded_db):
    engine = HybridSearchEngine()
    engine.rebuild_from_db(seeded_db)

    query = "장애 발생 시 대응 절차는?"
    baseline = engine.search(seeded_db, query, top_k=5, use_feedback_rerank=False, log_search=False)
    assert baseline.total_hits >= 3

    target_up = baseline.results[2]
    target_down = baseline.results[0]

    # Submit repeated 5-star boost for rank #3 and 1-star penalty for rank #1
    for _ in range(3):
        seeded_db.add(
            SearchFeedback(
                query=query,
                query_tokens="장애 발생 대응 절차",
                document_id=target_up.document_id,
                chunk_id=target_up.chunk_id,
                rating=5,
                bm25_score=0.9,
                tfidf_score=0.2,
            )
        )
        seeded_db.add(
            SearchFeedback(
                query=query,
                query_tokens="장애 발생 대응 절차",
                document_id=target_down.document_id,
                chunk_id=target_down.chunk_id,
                rating=1,
                bm25_score=0.5,
                tfidf_score=0.5,
            )
        )
    seeded_db.commit()

    reranked = engine.search(seeded_db, query, top_k=5, use_feedback_rerank=True, log_search=False)
    by_chunk = {r.chunk_id: r for r in reranked.results}

    assert target_up.chunk_id in by_chunk
    assert by_chunk[target_up.chunk_id].feedback_boost > 0
    assert abs(by_chunk[target_up.chunk_id].feedback_boost) <= MAX_TOTAL_ADJUSTMENT
    if target_down.chunk_id in by_chunk:
        assert by_chunk[target_down.chunk_id].feedback_boost < 0
        assert by_chunk[target_up.chunk_id].rank < by_chunk[target_down.chunk_id].rank

    # Bypass flag disables reranking cleanly
    bypassed = engine.search(seeded_db, query, top_k=5, use_feedback_rerank=False, log_search=False)
    assert all(r.feedback_boost == 0.0 for r in bypassed.results)


def test_adaptive_alpha_learning_converges(db_session):
    doc = Document(
        filename="a.txt",
        stored_path="data/uploads/a.txt",
        file_type="txt",
        file_size=10,
        content_hash="b" * 64,
        page_count=1,
        chunk_count=1,
        raw_text="hello world",
        is_sample=False,
    )
    db_session.add(doc)
    db_session.flush()
    chunk = Chunk(
        document_id=doc.id,
        chunk_index=0,
        page_number=1,
        section_title="본문",
        content="hello world",
        char_start=0,
        char_end=11,
        token_count=2,
    )
    db_session.add(chunk)
    db_session.flush()

    ranker = FeedbackRanker()
    initial = ranker.compute_stats(db_session)
    assert initial.total_feedbacks == 0
    assert initial.recommended_alpha == initial.default_alpha

    # High-rated BM25-dominant feedback pulls recommended_alpha upward
    for _ in range(10):
        db_session.add(
            SearchFeedback(
                query="hello",
                query_tokens="hello",
                document_id=doc.id,
                chunk_id=chunk.id,
                rating=5,
                bm25_score=0.95,
                tfidf_score=0.10,
            )
        )
    db_session.commit()

    learned = ranker.compute_stats(db_session)
    assert learned.total_feedbacks == 10
    assert learned.average_rating == 5.0
    assert learned.high_rating_count == 10
    assert learned.recommended_alpha > learned.default_alpha
    assert 0.20 <= learned.recommended_alpha <= 0.85


def test_feedback_api_validation_and_persistence(isolated_env):
    client = isolated_env["client"]
    search_res = client.post("/api/search", json={"query": "장애 발생 시 대응 절차는?"})
    assert search_res.status_code == 200
    first = search_res.json()["results"][0]

    # Submit valid 5-star rating
    fb_res = client.post(
        "/api/feedback",
        json={
            "query": "장애 발생 시 대응 절차는?",
            "document_id": first["document_id"],
            "chunk_id": first["chunk_id"],
            "rating": 5,
            "bm25_score": first["bm25_score"],
            "tfidf_score": first["tfidf_score"],
        },
    )
    assert fb_res.status_code == 201
    assert fb_res.json()["total_feedbacks"] == 1

    stats_res = client.get("/api/feedback/stats")
    assert stats_res.status_code == 200
    assert stats_res.json()["total_feedbacks"] == 1
    assert stats_res.json()["average_rating"] == 5.0

    # Invalid rating (6) rejected by Pydantic validation
    bad_rating = client.post(
        "/api/feedback",
        json={
            "query": "장애",
            "document_id": first["document_id"],
            "chunk_id": first["chunk_id"],
            "rating": 6,
        },
    )
    assert bad_rating.status_code == 422

    # Missing chunk returns 404
    missing_chunk = client.post(
        "/api/feedback",
        json={
            "query": "장애",
            "document_id": first["document_id"],
            "chunk_id": 999999,
            "rating": 4,
        },
    )
    assert missing_chunk.status_code == 404
