from app.models.models import Chunk, Document
from app.schemas.schemas import SummaryResult, SummarySentence
from app.services.highlighter import highlight_text
from app.services.search_engine import HybridSearchEngine
from app.services.summarizer import BaseSummarizer, ExtractiveSummarizer, HitForSummary


def test_highlighter_neutralizes_xss_payloads():
    raw = '<script>alert("xss")</script> 장애 대응 <img src=x onerror=alert(1)> 절차'
    highlighted = highlight_text(raw, '장애 <script>alert(1)</script>')

    assert "<script>" not in highlighted
    assert "<img" not in highlighted
    assert "&lt;" in highlighted and "&gt;" in highlighted
    assert "&lt;img src=x onerror=" in highlighted
    assert "<mark>장애</mark>" in highlighted
    # Ensure only <mark> and </mark> HTML tags appear in output.
    stripped = highlighted.replace("<mark>", "").replace("</mark>", "")
    assert "<" not in stripped and ">" not in stripped
    assert "&lt;script&gt;" in stripped


def test_highlighter_korean_particle_stripping():
    text = "장애 발생 시 5분 이내에 온콜 엔지니어가 상황실을 개설합니다."
    result = highlight_text(text, "장애가 발생하면 절차는?")
    assert "<mark>장애</mark>" in result
    assert "<mark>발생</mark>" in result


def test_hybrid_search_korean_and_english(seeded_db):
    engine = HybridSearchEngine()
    count = engine.rebuild_from_db(seeded_db)
    assert count > 0

    ko_res = engine.search(seeded_db, "장애 발생 시 대응 절차는?", top_k=5, alpha=0.55)
    assert ko_res.total_hits > 0
    assert ko_res.results[0].filename == "incident_response_playbook.md"
    assert "<mark>" in ko_res.results[0].highlighted_html
    assert "[1]" in ko_res.summary.text
    assert ko_res.summary.engine == "extractive-hybrid-v1"

    en_res = engine.search(seeded_db, "API rate limit and SLA targets", top_k=5, alpha=0.55)
    assert en_res.total_hits > 0
    assert en_res.results[0].filename == "platform_sla_handbook.pdf"
    assert en_res.results[0].page_number in {1, 2, 3}
    assert "<mark>" in en_res.results[0].highlighted_html


def test_hybrid_search_alpha_sensitivity_and_filters(seeded_db):
    engine = HybridSearchEngine()
    engine.rebuild_from_db(seeded_db)

    bm25_only = engine.search(seeded_db, "카나리 배포 보안 체크리스트", top_k=3, alpha=1.0)
    tfidf_only = engine.search(seeded_db, "카나리 배포 보안 체크리스트", top_k=3, alpha=0.0)

    assert bm25_only.total_hits > 0
    assert tfidf_only.total_hits > 0
    assert bm25_only.alpha == 1.0
    assert tfidf_only.alpha == 0.0

    # Filter strictly to onboarding_guide.md
    onboarding_doc = (
        seeded_db.query(Document).filter(Document.filename == "onboarding_guide.md").first()
    )
    assert onboarding_doc is not None
    filtered = engine.search(
        seeded_db,
        "장애 대응",
        top_k=5,
        document_ids=[onboarding_doc.id],
    )
    assert all(r.document_id == onboarding_doc.id for r in filtered.results)

    # Empty filter list returns 0 results cleanly.
    empty_filter = engine.search(seeded_db, "장애 대응", document_ids=[])
    assert empty_filter.total_hits == 0


def test_gibberish_query_returns_empty(seeded_db):
    engine = HybridSearchEngine()
    engine.rebuild_from_db(seeded_db)
    res = engine.search(seeded_db, "zxqvbnm123456789qwert")
    assert res.total_hits == 0
    assert res.results == []


def test_xss_document_content_stays_escaped_in_search(db_session):
    doc = Document(
        filename="xss_test.txt",
        stored_path="data/uploads/xss_test.txt",
        file_type="txt",
        file_size=100,
        content_hash="a" * 64,
        page_count=1,
        chunk_count=1,
        raw_text='보안 테스트 <script>alert("boom")</script> 키워드 확인',
        is_sample=False,
    )
    db_session.add(doc)
    db_session.flush()
    db_session.add(
        Chunk(
            document_id=doc.id,
            chunk_index=0,
            page_number=1,
            section_title="본문",
            content=doc.raw_text,
            char_start=0,
            char_end=len(doc.raw_text),
            token_count=5,
        )
    )
    db_session.commit()

    engine = HybridSearchEngine()
    engine.rebuild_from_db(db_session)
    res = engine.search(db_session, "보안 테스트")
    assert res.total_hits == 1
    html_out = res.results[0].highlighted_html
    assert "<script>" not in html_out
    assert "&lt;script&gt;" in html_out
    assert "<mark>보안</mark>" in html_out


def test_base_summarizer_extensibility():
    class CustomLLMSummarizer(BaseSummarizer):
        engine_name = "custom-llm-mock"

        def summarize(self, query: str, hits: list[HitForSummary]) -> SummaryResult:
            return SummaryResult(
                text=f"Custom answer for {query} [1]",
                sentences=[SummarySentence(text=f"Custom answer for {query}", citations=[1])],
                engine=self.engine_name,
            )

    custom = CustomLLMSummarizer()
    res = custom.summarize(
        "test",
        [HitForSummary(rank=1, filename="a.md", section_title="s", content="body", score=0.9)],
    )
    assert res.engine == "custom-llm-mock"
    assert "[1]" in res.text

    # Ensure ExtractiveSummarizer implements the same contract.
    extractive = ExtractiveSummarizer()
    assert isinstance(extractive, BaseSummarizer)
