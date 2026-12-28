import json
import threading
import time

import httpx
import pytest

from app.core.config import Settings
from app.schemas.schemas import SummaryResult, SummarySentence
from app.services.ollama_summarizer import (
    OllamaSummarizer,
    build_context_block,
    build_verified_summary,
    parse_llm_summary_payload,
    verify_and_filter_sentences,
)
from app.services.search_engine import search_engine
from app.services.summarizer import BaseSummarizer, ExtractiveSummarizer, HitForSummary, build_summarizer


def _sample_hits(count: int = 3) -> list[HitForSummary]:
    return [
        HitForSummary(
            rank=i + 1,
            filename=f"doc_{i + 1}.md",
            section_title=f"섹션 {i + 1}",
            content=(
                f"장애 등급 P0 발생 시 {i + 5}분 이내에 상황실을 개설하고 온콜 엔지니어에게 전파합니다. "
                "모든 조치는 포스트모템 문서에 타임라인과 재발 방지 대책으로 기록합니다."
            ),
            score=round(0.95 - i * 0.12, 2),
        )
        for i in range(count)
    ]


def _make_mock_client(handler) -> httpx.Client:
    return httpx.Client(transport=httpx.MockTransport(handler))


def test_build_context_block_enforces_hit_and_char_limits():
    hits = _sample_hits(4)
    context, selected = build_context_block(hits, max_hits=2, max_context_chars=2000)
    assert [h.rank for h in selected] == [1, 2]
    assert "[1] doc_1.md" in context
    assert "[2] doc_2.md" in context
    assert "[3]" not in context

    long_hit = [
        HitForSummary(
            rank=1,
            filename="huge.md",
            section_title="Long",
            content="가나다라마바사아자차카타파하 " * 80,
            score=0.9,
        )
    ]
    tight_context, tight_selected = build_context_block(long_hit, max_hits=5, max_context_chars=250)
    assert len(tight_selected) == 1
    assert tight_context.endswith("...")
    assert len(tight_context) <= 260


def test_parse_llm_summary_payload_handles_raw_fenced_and_invalid_json():
    raw = json.dumps({"grounded": True, "sentences": [{"text": "답변", "citations": [1]}]})
    assert parse_llm_summary_payload(raw)["sentences"][0]["citations"] == [1]

    fenced = f"```json\n{raw}\n```"
    assert parse_llm_summary_payload(fenced)["grounded"] is True

    assert parse_llm_summary_payload("not json at all") is None
    assert parse_llm_summary_payload('{"wrong_key": []}') is None
    assert parse_llm_summary_payload('["list", "not", "dict"]') is None
    assert parse_llm_summary_payload("") is None


def test_verify_and_filter_sentences_strict_anti_hallucination():
    payload = {
        "sentences": [
            {"text": "정상 문장입니다 [1, 2].", "citations": [1, 2, 1]},
            {"text": "범위 초과 인용 문장", "citations": [1, 99]},
            {"text": "인용 없는 문장", "citations": []},
            {"text": "불리언 인용 문장", "citations": [True]},
            {"text": "문자열 인용 문장", "citations": ["1"]},
            {"text": "   ", "citations": [1]},
            {"text": "유효한 두 번째 문장입니다.", "citations": [2]},
        ]
    }
    verified = verify_and_filter_sentences(payload, valid_ranks={1, 2})
    assert len(verified) == 2
    assert verified[0].text == "정상 문장입니다."
    assert verified[0].citations == [1, 2]
    assert verified[1].text == "유효한 두 번째 문장입니다."
    assert verified[1].citations == [2]


def test_build_verified_summary_failure_reasons():
    res, reason = build_verified_summary("broken{json", {1, 2}, "qwen2.5:3b")
    assert res is None and reason == "invalid_json"

    res, reason = build_verified_summary(
        json.dumps({"grounded": False, "sentences": []}), {1, 2}, "qwen2.5:3b"
    )
    assert res is None and reason == "ungrounded"

    res, reason = build_verified_summary(
        json.dumps({"grounded": True, "sentences": [{"text": "근거 없음", "citations": [9]}]}),
        {1, 2},
        "qwen2.5:3b",
    )
    assert res is None and reason == "no_valid_citations"


def test_ollama_summarizer_valid_response_and_request_contract():
    captured: dict = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured["path"] = request.url.path
        captured["body"] = json.loads(request.content.decode("utf-8"))
        return httpx.Response(
            200,
            json={
                "message": {
                    "content": json.dumps(
                        {
                            "grounded": True,
                            "sentences": [
                                {"text": "P0 장애는 5분 내 상황실을 개설합니다.", "citations": [1]},
                                {"text": "모든 조치는 포스트모템 문서에 기록합니다.", "citations": [1, 2]},
                            ],
                        }
                    )
                }
            },
        )

    client = _make_mock_client(handler)
    summarizer = OllamaSummarizer(base_url="http://localhost:11434", model="qwen2.5:3b", client=client)
    result = summarizer.summarize("장애 대응 절차", _sample_hits(2))

    assert captured["path"] == "/api/chat"
    assert captured["body"]["stream"] is False
    assert captured["body"]["model"] == "qwen2.5:3b"
    assert "format" in captured["body"]
    assert captured["body"]["format"]["type"] == "object"

    assert result.engine == "ollama:qwen2.5:3b"
    assert len(result.sentences) == 2
    assert result.sentences[0].citations == [1]
    assert result.sentences[1].citations == [1, 2]
    assert "[1]" in result.text and "[1, 2]" in result.text


def test_ollama_summarizer_partial_invalid_citation_keeps_valid_sentence():
    def handler(_: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={
                "message": {
                    "content": json.dumps(
                        {
                            "grounded": True,
                            "sentences": [
                                {"text": "검증 통과 문장입니다.", "citations": [1]},
                                {"text": "존재하지 않는 출처 문장입니다.", "citations": [5]},
                            ],
                        }
                    )
                }
            },
        )

    summarizer = OllamaSummarizer(client=_make_mock_client(handler))
    result = summarizer.summarize("장애 대응", _sample_hits(2))
    assert result.engine == "ollama:qwen2.5:3b"
    assert len(result.sentences) == 1
    assert result.sentences[0].text == "검증 통과 문장입니다."


@pytest.mark.parametrize(
    "scenario,expected_reason",
    [
        ("all_invalid_citations", "no_valid_citations"),
        ("broken_json", "invalid_json"),
        ("ungrounded", "ungrounded"),
        ("timeout", "timeout"),
        ("connect_error", "unreachable"),
        ("http_500", "http_500"),
    ],
)
def test_ollama_summarizer_fallbacks_to_extractive(scenario: str, expected_reason: str):
    def handler(request: httpx.Request) -> httpx.Response:
        if scenario == "timeout":
            raise httpx.ReadTimeout("read timed out", request=request)
        if scenario == "connect_error":
            raise httpx.ConnectError("connection refused", request=request)
        if scenario == "http_500":
            return httpx.Response(500, text="internal error")
        if scenario == "broken_json":
            return httpx.Response(200, json={"message": {"content": "{not valid json"}})
        if scenario == "ungrounded":
            return httpx.Response(
                200,
                json={"message": {"content": json.dumps({"grounded": False, "sentences": []})}},
            )
        return httpx.Response(
            200,
            json={
                "message": {
                    "content": json.dumps(
                        {"grounded": True, "sentences": [{"text": "할루시네이션", "citations": [99]}]}
                    )
                }
            },
        )

    summarizer = OllamaSummarizer(model="qwen2.5:3b", client=_make_mock_client(handler))
    result = summarizer.summarize("장애 대응 절차", _sample_hits(2))

    assert result.engine == f"extractive-fallback(ollama:qwen2.5:3b:{expected_reason})"
    assert len(result.sentences) >= 1
    assert result.text


def test_ollama_empty_hits_skips_network_call():
    called = {"count": 0}

    def handler(_: httpx.Request) -> httpx.Response:
        called["count"] += 1
        return httpx.Response(200, json={})

    summarizer = OllamaSummarizer(client=_make_mock_client(handler))
    result = summarizer.summarize("없는 질문", [])
    assert called["count"] == 0
    assert result.sentences == []
    assert result.engine == "ollama:qwen2.5:3b"


def test_config_validates_ollama_base_url_and_provider_factory():
    with pytest.raises(ValueError):
        OllamaSummarizer(base_url="ftp://localhost:11434")
    with pytest.raises(ValueError):
        OllamaSummarizer(base_url="not-a-url")

    default_settings = Settings(_env_file=None)
    assert default_settings.llm_provider_normalized == "extractive"
    assert isinstance(build_summarizer(default_settings), ExtractiveSummarizer)

    ollama_settings = Settings(_env_file=None, LLM_PROVIDER="OLLAMA", OLLAMA_MODEL="qwen2.5:7b")
    built = build_summarizer(ollama_settings)
    assert isinstance(built, OllamaSummarizer)
    assert built.engine_name == "ollama:qwen2.5:7b"

    unknown_settings = Settings(_env_file=None, LLM_PROVIDER="unknown-provider")
    assert unknown_settings.llm_provider_normalized == "extractive"


def test_search_runs_summarizer_outside_index_lock(isolated_env):
    entered_summarizer = threading.Event()
    allow_finish = threading.Event()
    lock_check_done = threading.Event()
    observed_count: dict[str, int] = {}

    class BlockingSummarizer(BaseSummarizer):
        engine_name = "blocking-test"

        def summarize(self, query: str, hits: list[HitForSummary]) -> SummaryResult:
            entered_summarizer.set()
            # Wait briefly for concurrent reader to acquire the engine lock.
            allow_finish.wait(timeout=2.0)
            return SummaryResult(
                text="ok [1]",
                sentences=[SummarySentence(text="ok", citations=[1])] if hits else [],
                engine=self.engine_name,
            )

    original = search_engine.summarizer
    search_engine.set_summarizer(BlockingSummarizer())
    db = isolated_env["session_factory"]()
    search_thread_err: list[Exception] = []

    def run_search():
        try:
            search_engine.search(db=db, query="장애", log_search=False)
        except Exception as exc:  # pragma: no cover
            search_thread_err.append(exc)

    try:
        t = threading.Thread(target=run_search)
        t.start()
        assert entered_summarizer.wait(timeout=2.0)

        # If search() still held self._lock while summarizing, this reader would deadlock.
        def read_chunk_count():
            observed_count["n"] = search_engine.chunk_count
            lock_check_done.set()

        reader = threading.Thread(target=read_chunk_count)
        reader.start()
        assert lock_check_done.wait(timeout=1.5), "chunk_count blocked while summarizer ran"
        assert observed_count["n"] > 0

        allow_finish.set()
        reader.join(timeout=2.0)
        t.join(timeout=2.0)
        assert not search_thread_err
    finally:
        allow_finish.set()
        search_engine.set_summarizer(original)
        db.close()


def test_health_endpoint_reports_extractive_and_ollama_states(isolated_env):
    client = isolated_env["client"]
    original = search_engine.summarizer

    try:
        # Default extractive mode: no network calls, disabled status.
        search_engine.set_summarizer(ExtractiveSummarizer())
        resp = client.get("/api/health")
        assert resp.status_code == 200
        body = resp.json()
        assert body["status"] == "ok"
        assert body["llm_provider"] == "extractive"
        assert body["summary_engine"] == "extractive-hybrid-v1"
        assert body["ollama_status"] == "disabled"

        # Ollama reachable
        ok_client = _make_mock_client(lambda _: httpx.Response(200, json={"models": []}))
        search_engine.set_summarizer(
            OllamaSummarizer(model="qwen2.5:3b", client=ok_client, health_cache_ttl=0.0)
        )
        resp_ok = client.get("/api/health")
        assert resp_ok.status_code == 200
        body_ok = resp_ok.json()
        assert body_ok["llm_provider"] == "ollama"
        assert body_ok["summary_engine"] == "ollama:qwen2.5:3b"
        assert body_ok["ollama_status"] == "ok"

        # Ollama unreachable
        def down_handler(req: httpx.Request) -> httpx.Response:
            raise httpx.ConnectError("down", request=req)

        search_engine.set_summarizer(
            OllamaSummarizer(
                model="qwen2.5:3b",
                client=_make_mock_client(down_handler),
                health_cache_ttl=0.0,
            )
        )
        resp_down = client.get("/api/health")
        assert resp_down.status_code == 200
        body_down = resp_down.json()
        assert body_down["llm_provider"] == "ollama"
        assert body_down["ollama_status"] == "unreachable"
    finally:
        search_engine.set_summarizer(original)


def test_runtime_settings_api_and_ssrf_guard(isolated_env):
    client = isolated_env["client"]
    original = search_engine.summarizer

    try:
        search_engine.set_summarizer(ExtractiveSummarizer())
        res = client.get("/api/settings")
        assert res.status_code == 200
        data = res.json()
        assert data["llm_provider"] == "extractive"
        assert data["summary_engine"] == "extractive-hybrid-v1"
        assert data["ollama_status"] == "disabled"
        assert isinstance(data["allowed_scan_roots"], list)

        # SSRF protection: reject external arbitrary hosts
        bad = client.post(
            "/api/settings/summarizer",
            json={
                "provider": "ollama",
                "ollama_base_url": "http://169.254.169.254:11434",
                "ollama_model": "qwen2.5:3b",
            },
        )
        assert bad.status_code == 400

        # Switch to localhost Ollama (unreachable in CI, handled gracefully)
        sw = client.post(
            "/api/settings/summarizer",
            json={
                "provider": "ollama",
                "ollama_base_url": "http://127.0.0.1:11434",
                "ollama_model": "qwen2.5:3b",
                "timeout_seconds": 15,
            },
        )
        assert sw.status_code == 200
        sw_data = sw.json()
        assert sw_data["llm_provider"] == "ollama"
        assert sw_data["summary_engine"] == "ollama:qwen2.5:3b"
        assert sw_data["ollama_timeout_seconds"] == 15.0
        assert sw_data["ollama_status"] in {"ok", "unreachable"}

        # Switch cleanly back to extractive
        back = client.post("/api/settings/summarizer", json={"provider": "extractive"})
        assert back.status_code == 200
        assert back.json()["llm_provider"] == "extractive"
        assert back.json()["ollama_status"] == "disabled"
    finally:
        search_engine.set_summarizer(original)

