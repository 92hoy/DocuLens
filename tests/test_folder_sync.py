from pathlib import Path

import pytest

from app.core.config import settings
from app.services.folder_sync import FolderSecurityError, validate_folder_path


def test_folder_security_blocks_traversal_and_system_paths(tmp_path: Path, monkeypatch):
    allowed = tmp_path / "allowed"
    allowed.mkdir()
    monkeypatch.setattr(settings, "ALLOWED_SCAN_ROOTS", str(allowed))

    with pytest.raises(FolderSecurityError):
        validate_folder_path(f"{allowed}/../secret")

    with pytest.raises(FolderSecurityError):
        validate_folder_path("/etc")

    with pytest.raises(FolderSecurityError):
        validate_folder_path("/root/.ssh")

    outside = tmp_path / "outside"
    outside.mkdir()
    with pytest.raises(FolderSecurityError):
        validate_folder_path(str(outside))

    # Valid path inside allowed root passes
    nested = allowed / "docs"
    nested.mkdir()
    assert validate_folder_path(str(nested)) == nested.resolve()


def test_recursive_incremental_sync_and_symlink_blocking(isolated_env, tmp_path: Path, monkeypatch):
    client = isolated_env["client"]
    allowed_root = tmp_path / "sync_root"
    sub_dir = allowed_root / "team" / "2026"
    sub_dir.mkdir(parents=True)

    outside_file = tmp_path / "secret_outside.txt"
    outside_file.write_text("XYZZY_OUTSIDE_SYMLINK_LEAK_991", encoding="utf-8")

    monkeypatch.setattr(settings, "ALLOWED_SCAN_ROOTS", str(allowed_root))

    f1 = allowed_root / "alpha.txt"
    f2 = sub_dir / "nested_guide.md"
    f1.write_text("알파 동기화 테스트 문서입니다.", encoding="utf-8")
    f2.write_text("# 중첩 가이드\n\n재귀 폴더 스캔 오메가중첩토큰99 정상 작동합니다.", encoding="utf-8")

    # Symlink escaping allowed root must be blocked and NOT indexed
    escape_link = allowed_root / "escape.txt"
    try:
        escape_link.symlink_to(outside_file)
    except OSError:
        escape_link = None

    # 1. Initial register + sync
    reg_res = client.post("/api/folders", json={"folder_path": str(allowed_root)})
    assert reg_res.status_code == 201
    report = reg_res.json()
    folder_id = report["folder_id"]
    assert report["added"] == 2
    assert report["updated"] == 0
    assert report["removed"] == 0
    if escape_link is not None:
        assert any("심볼릭 링크" in err for err in report["errors"])

    # Secret outside file must never appear in search or documents
    docs_after = client.get("/api/documents").json()["documents"]
    assert all(d["filename"] not in {"escape.txt", "secret_outside.txt"} for d in docs_after)
    leak_res = client.post("/api/search", json={"query": "XYZZY_OUTSIDE_SYMLINK_LEAK_991"})
    assert leak_res.json()["total_hits"] == 0

    # Nested doc IS searchable
    hit_res = client.post("/api/search", json={"query": "오메가중첩토큰99"})
    assert hit_res.json()["total_hits"] == 1
    assert hit_res.json()["results"][0]["filename"] == "nested_guide.md"

    # 2. Re-sync unchanged -> skipped=2
    skip_res = client.post(f"/api/folders/{folder_id}/sync")
    assert skip_res.status_code == 200
    assert skip_res.json()["skipped"] == 2
    assert skip_res.json()["added"] == 0

    # 3. Modify f1, remove f2, add f3 -> updated=1, removed=1, added=1
    f1.write_text("알파 문서가 업데이트되어 크립토키워드 포함.", encoding="utf-8")
    f2.unlink()
    f3 = sub_dir / "new_note.txt"
    f3.write_text("신규 추가된 노트 파일입니다.", encoding="utf-8")

    inc_res = client.post(f"/api/folders/{folder_id}/sync")
    assert inc_res.status_code == 200
    inc = inc_res.json()
    assert inc["added"] == 1
    assert inc["updated"] == 1
    assert inc["removed"] == 1

    assert client.post("/api/search", json={"query": "크립토키워드"}).json()["total_hits"] >= 1
    removed_search = client.post("/api/search", json={"query": "오메가중첩토큰99"}).json()
    assert removed_search["total_hits"] == 0
    docs_now = client.get("/api/documents").json()["documents"]
    assert all(d["filename"] != "nested_guide.md" for d in docs_now)

    # 4. Path traversal via API returns 403
    bad_api = client.post("/api/folders", json={"folder_path": f"{allowed_root}/../etc"})
    assert bad_api.status_code == 403

    # 5. Delete folder removes all synced docs from search
    del_res = client.delete(f"/api/folders/{folder_id}")
    assert del_res.status_code == 200
    assert del_res.json()["removed_documents"] == 2
    assert client.post("/api/search", json={"query": "크립토키워드"}).json()["total_hits"] == 0


def test_folder_scan_file_limit_guardrail(isolated_env, tmp_path: Path, monkeypatch):
    client = isolated_env["client"]
    root = tmp_path / "limited"
    root.mkdir()
    for i in range(5):
        (root / f"doc_{i}.txt").write_text(f"문서 번호 {i}", encoding="utf-8")

    monkeypatch.setattr(settings, "ALLOWED_SCAN_ROOTS", str(root))
    monkeypatch.setattr(settings, "MAX_SCAN_FILES", 2)

    res = client.post("/api/folders", json={"folder_path": str(root)})
    assert res.status_code == 201
    report = res.json()
    assert report["added"] == 2
    assert any("최대 스캔 파일 수" in err for err in report["errors"])
