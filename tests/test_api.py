from pathlib import Path

from app.core.config import settings

SAMPLE_DIR = Path(__file__).resolve().parent.parent / "sample_docs"


def test_root_and_swagger_docs(isolated_env):
    client = isolated_env["client"]

    root_res = client.get("/")
    assert root_res.status_code == 200
    assert "DocuLens" in root_res.text

    docs_res = client.get("/docs")
    assert docs_res.status_code == 200
    assert "swagger" in docs_res.text.lower()


def test_seeded_documents_and_stats(isolated_env):
    client = isolated_env["client"]

    docs_res = client.get("/api/documents")
    assert docs_res.status_code == 200
    payload = docs_res.json()
    assert payload["total"] == 6
    filenames = {d["filename"] for d in payload["documents"]}
    assert "onboarding_guide.md" in filenames
    assert "incident_response_playbook.md" in filenames
    assert "security_deployment_policy.md" in filenames
    assert "platform_sla_handbook.pdf" in filenames
    assert "product_release_spec.docx" in filenames
    assert "q4_service_metrics.xlsx" in filenames

    stats_res = client.get("/api/stats")
    assert stats_res.status_code == 200
    stats = stats_res.json()
    assert stats["total_documents"] == 6
    assert stats["total_chunks"] > 0
    assert stats["file_type_counts"].get("md") == 3
    assert stats["file_type_counts"].get("pdf") == 1
    assert stats["file_type_counts"].get("docx") == 1
    assert stats["file_type_counts"].get("xlsx") == 1


def test_search_endpoint_returns_summary_highlights_and_context(isolated_env):
    client = isolated_env["client"]

    res = client.post(
        "/api/search",
        json={"query": "장애 발생 시 대응 절차는?", "top_k": 5, "alpha": 0.55},
    )
    assert res.status_code == 200
    data = res.json()
    assert data["total_hits"] >= 1
    assert data["summary"]["text"]
    assert "[1]" in data["summary"]["text"]
    first = data["results"][0]
    assert first["filename"] == "incident_response_playbook.md"
    assert "<mark>" in first["highlighted_html"]
    assert first["prev_context"] is not None or first["next_context"] is not None

    # Confirm search history logged in /api/stats
    stats = client.get("/api/stats").json()
    assert stats["total_searches"] >= 1
    assert stats["recent_searches"][0]["query"] == "장애 발생 시 대응 절차는?"


def test_upload_detail_chunks_search_and_delete_lifecycle(isolated_env):
    client = isolated_env["client"]
    pdf_bytes = (SAMPLE_DIR / "platform_sla_handbook.pdf").read_bytes()
    pdf_bytes += b"\n% edited copy"  # Differs from the seeded sample, so it is not a duplicate.

    files = [
        (
            "files",
            (
                "custom_notes.txt",
                "퀀텀로켓 배포 매뉴얼입니다. 발사 전 연료 압력 95bar를 점검하세요.".encode("utf-8"),
                "text/plain",
            ),
        ),
        (
            "files",
            (
                "custom_guide.md",
                "# 아키텍처 가이드\n\n하이브리드 검색은 BM25와 TF-IDF를 결합합니다.".encode("utf-8"),
                "text/markdown",
            ),
        ),
        ("files", ("uploaded_copy.pdf", pdf_bytes, "application/pdf")),
    ]

    upload_res = client.post("/api/documents/upload", files=files)
    assert upload_res.status_code == 201
    uploaded = upload_res.json()
    assert uploaded["total_uploaded"] == 3

    txt_doc = next(d for d in uploaded["uploaded"] if d["filename"] == "custom_notes.txt")
    doc_id = txt_doc["id"]

    # Detail and chunks endpoints
    detail_res = client.get(f"/api/documents/{doc_id}")
    assert detail_res.status_code == 200
    assert "퀀텀로켓" in detail_res.json()["raw_text"]

    chunks_res = client.get(f"/api/documents/{doc_id}/chunks")
    assert chunks_res.status_code == 200
    assert chunks_res.json()["total"] >= 1

    # Search hits newly indexed document immediately
    search_res = client.post("/api/search", json={"query": "퀀텀로켓 연료 압력"})
    assert search_res.status_code == 200
    assert search_res.json()["total_hits"] >= 1
    assert search_res.json()["results"][0]["document_id"] == doc_id

    # Delete removes doc and refreshes search index immediately
    del_res = client.delete(f"/api/documents/{doc_id}")
    assert del_res.status_code == 200
    assert client.get(f"/api/documents/{doc_id}").status_code == 404

    after_search = client.post("/api/search", json={"query": "퀀텀로켓 연료 압력"})
    assert after_search.status_code == 200
    assert all(r["document_id"] != doc_id for r in after_search.json()["results"])


def test_upload_rejects_invalid_and_oversized_files(isolated_env, monkeypatch):
    client = isolated_env["client"]

    bad_ext = client.post(
        "/api/documents/upload",
        files=[("files", ("malware.exe", b"MZ...", "application/octet-stream"))],
    )
    assert bad_ext.status_code == 400

    monkeypatch.setattr(settings, "MAX_UPLOAD_SIZE_MB", 1)
    oversized = b"A" * (1024 * 1024 + 50)
    big_res = client.post(
        "/api/documents/upload",
        files=[("files", ("huge.txt", oversized, "text/plain"))],
    )
    assert big_res.status_code == 400


def test_delete_missing_document_returns_404(isolated_env):
    client = isolated_env["client"]
    assert client.delete("/api/documents/99999").status_code == 404
    assert client.get("/api/documents/99999").status_code == 404
    assert client.get("/api/documents/99999/chunks").status_code == 404
