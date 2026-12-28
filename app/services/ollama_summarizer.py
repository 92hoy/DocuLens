"""Local LLM (Ollama) grounded RAG summarizer with strict citation verification.

Architecture:
    1. Build a bounded context block from top-N retrieved hits (`build_context_block`).
    2. Call Ollama `/api/chat` with `stream=False` and structured JSON schema `format`.
    3. Verify every generated sentence strictly via pure functions:
       - Invalid JSON / ungrounded flag / missing citations / out-of-range citation rank
         are rejected before anything reaches the user.
    4. Fall back seamlessly to `ExtractiveSummarizer` on any verification or transport
       failure, recording the fallback reason inside `SummaryResult.engine`.
"""

from __future__ import annotations

import json
import logging
import re
import threading
import time
from typing import Any
from urllib.parse import urlsplit

import httpx

from app.schemas.schemas import SummaryResult, SummarySentence
from app.services.summarizer import BaseSummarizer, ExtractiveSummarizer, HitForSummary

logger = logging.getLogger(__name__)

SUMMARY_JSON_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "grounded": {"type": "boolean"},
        "sentences": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "text": {"type": "string"},
                    "citations": {"type": "array", "items": {"type": "integer"}},
                },
                "required": ["text", "citations"],
            },
        },
    },
    "required": ["sentences"],
}

SYSTEM_PROMPT = (
    "당신은 사내 문서 기반 지식 검색 비서입니다. "
    "반드시 제공된 근거 [N]에 적혀 있는 사실만으로 한국어로 간결하고 정확하게 답하세요. "
    "모든 문장은 반드시 해당하는 근거 번호를 citations 배열에 정수로 포함해야 합니다. "
    "근거에 없는 내용을 추측하거나 지어내지 마세요. "
    "제공된 근거만으로 질문에 답할 수 없으면 grounded를 false로 두고 sentences는 빈 배열([])로 반환하세요. "
    "문장 텍스트 안에는 [1], [2] 같은 번호 표기를 중복해서 넣지 마세요."
)

_CODE_FENCE_RE = re.compile(r"^```(?:json)?\s*|\s*```$", re.IGNORECASE)
_TRAILING_CITATION_RE = re.compile(r"\s*\[\d+(?:\s*,\s*\d+)*\]\s*([.!?。]?)$")


def _validate_base_url(base_url: str) -> str:
    cleaned = base_url.strip().rstrip("/")
    parsed = urlsplit(cleaned)
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        raise ValueError(
            f"Invalid Ollama base_url ({base_url!r}): must start with http:// or https:// and include a host."
        )
    return cleaned


def build_context_block(
    hits: list[HitForSummary],
    max_hits: int = 5,
    max_context_chars: int = 4000,
) -> tuple[str, list[HitForSummary]]:
    """Select top-N hits and format them within a strict character budget.

    Always includes at least the top-ranked hit (truncated if necessary) so the
    LLM receives actionable evidence even when the budget is tight.
    """
    if not hits or max_hits <= 0:
        return "", []

    budget = max(200, int(max_context_chars))
    selected: list[HitForSummary] = []
    blocks: list[str] = []
    used = 0

    for hit in hits[:max_hits]:
        section = f" · {hit.section_title}" if hit.section_title else ""
        header = f"[{hit.rank}] {hit.filename}{section}\n"
        body = re.sub(r"\s+", " ", hit.content).strip()
        candidate = f"{header}{body}"
        sep_len = 2 if blocks else 0
        remaining = budget - used - sep_len

        if remaining <= len(header) + 20:
            if not blocks:
                allowed_body = max(40, budget - len(header) - 3)
                truncated = body[:allowed_body].rstrip() + "..."
                blocks.append(f"{header}{truncated}")
                selected.append(hit)
            break

        if len(candidate) > remaining:
            allowed_body = max(20, remaining - len(header) - 3)
            truncated = body[:allowed_body].rstrip() + "..."
            blocks.append(f"{header}{truncated}")
            selected.append(hit)
            break

        blocks.append(candidate)
        selected.append(hit)
        used += sep_len + len(candidate)

    return "\n\n".join(blocks), selected


def parse_llm_summary_payload(raw_content: str) -> dict[str, Any] | None:
    """Safely parse raw LLM JSON content, stripping optional Markdown code fences."""
    if not isinstance(raw_content, str):
        return None
    cleaned = raw_content.strip()
    if not cleaned:
        return None
    if cleaned.startswith("```"):
        cleaned = _CODE_FENCE_RE.sub("", cleaned).strip()

    try:
        parsed = json.loads(cleaned)
    except (json.JSONDecodeError, TypeError):
        return None

    if not isinstance(parsed, dict):
        return None
    if not isinstance(parsed.get("sentences"), list):
        return None
    return parsed


def _strip_trailing_citation_marker(text: str) -> str:
    """Remove redundant trailing [1] / [1, 2] markers because the UI renders citation chips."""
    prev = None
    cur = text.strip()
    while prev != cur:
        prev = cur
        cur = _TRAILING_CITATION_RE.sub(r"\1", cur).strip()
    return cur


def verify_and_filter_sentences(
    payload: dict[str, Any],
    valid_ranks: set[int],
) -> list[SummarySentence]:
    """Keep only sentences whose citations are all valid integers within `valid_ranks`.

    Strict anti-hallucination rules:
      - Blank text -> drop sentence.
      - Missing, empty, or non-list citations -> drop sentence.
      - Boolean values in citations (since bool subclasses int in Python) -> drop sentence.
      - ANY citation outside `valid_ranks` -> drop the entire sentence.
      - Deduplicate repeated citation numbers while preserving order.
    """
    raw_sentences = payload.get("sentences")
    if not isinstance(raw_sentences, list) or not valid_ranks:
        return []

    verified: list[SummarySentence] = []
    for item in raw_sentences:
        if not isinstance(item, dict):
            continue
        raw_text = item.get("text")
        raw_citations = item.get("citations")
        if not isinstance(raw_text, str) or not isinstance(raw_citations, list):
            continue

        text = _strip_trailing_citation_marker(re.sub(r"\s+", " ", raw_text))
        if not text or not raw_citations:
            continue

        deduped: list[int] = []
        valid_entry = True
        for cite in raw_citations:
            if isinstance(cite, bool) or not isinstance(cite, int):
                valid_entry = False
                break
            if cite not in valid_ranks:
                valid_entry = False
                break
            if cite not in deduped:
                deduped.append(cite)

        if not valid_entry or not deduped:
            continue

        verified.append(SummarySentence(text=text, citations=deduped))

    return verified


def build_verified_summary(
    raw_content: str,
    valid_ranks: set[int],
    model_name: str,
) -> tuple[SummaryResult | None, str | None]:
    """Parse and strictly verify an LLM JSON payload into a `SummaryResult`.

    Returns:
        `(summary_result, None)` on success, or `(None, failure_reason)` when
        fallback to extractive summarization should occur.
    """
    payload = parse_llm_summary_payload(raw_content)
    if payload is None:
        return None, "invalid_json"

    if payload.get("grounded") is False:
        return None, "ungrounded"

    verified = verify_and_filter_sentences(payload, valid_ranks)
    if not verified:
        return None, "no_valid_citations"

    summary_text = " ".join(
        f"{s.text} [{', '.join(str(c) for c in s.citations)}]" for s in verified
    )
    return (
        SummaryResult(
            text=summary_text,
            sentences=verified,
            engine=f"ollama:{model_name}",
        ),
        None,
    )


class OllamaSummarizer(BaseSummarizer):
    """Grounded RAG summarizer backed by a local Ollama `/api/chat` endpoint.

    Automatically falls back to `ExtractiveSummarizer` whenever Ollama is
    unreachable, times out, returns invalid JSON, or fails citation verification.
    """

    def __init__(
        self,
        base_url: str = "http://localhost:11434",
        model: str = "qwen2.5:3b",
        timeout_seconds: float = 30.0,
        health_timeout_seconds: float = 1.5,
        max_hits: int = 5,
        max_context_chars: int = 4000,
        health_cache_ttl: float = 15.0,
        fallback: BaseSummarizer | None = None,
        client: httpx.Client | None = None,
    ) -> None:
        self.base_url = _validate_base_url(base_url)
        self.model = model.strip() or "qwen2.5:3b"
        self.engine_name = f"ollama:{self.model}"
        self.timeout_seconds = max(0.5, float(timeout_seconds))
        self.health_timeout_seconds = max(0.2, float(health_timeout_seconds))
        self.max_hits = max(1, int(max_hits))
        self.max_context_chars = max(200, int(max_context_chars))
        self.health_cache_ttl = max(0.0, float(health_cache_ttl))
        self._fallback: BaseSummarizer = fallback or ExtractiveSummarizer()
        self._client = client

        self._health_lock = threading.Lock()
        self._cached_health: tuple[float, str] | None = None

    def _fallback_result(
        self, query: str, hits: list[HitForSummary], reason: str
    ) -> SummaryResult:
        base = self._fallback.summarize(query, hits)
        return SummaryResult(
            text=base.text,
            sentences=base.sentences,
            engine=f"extractive-fallback(ollama:{self.model}:{reason})",
        )

    def _request_post(self, url: str, payload: dict[str, Any]) -> httpx.Response:
        if self._client is not None:
            return self._client.post(url, json=payload, timeout=self.timeout_seconds)
        with httpx.Client(timeout=self.timeout_seconds) as client:
            return client.post(url, json=payload)

    def _request_get(self, url: str) -> httpx.Response:
        if self._client is not None:
            return self._client.get(url, timeout=self.health_timeout_seconds)
        with httpx.Client(timeout=self.health_timeout_seconds) as client:
            return client.get(url)

    def check_health(self, force: bool = False) -> str:
        """Probe Ollama `/api/tags` with a short timeout and TTL cache."""
        now = time.monotonic()
        if not force and self.health_cache_ttl > 0:
            with self._health_lock:
                if self._cached_health is not None:
                    cached_at, status = self._cached_health
                    if (now - cached_at) < self.health_cache_ttl:
                        return status

        status = "unreachable"
        try:
            resp = self._request_get(f"{self.base_url}/api/tags")
            if resp.status_code == 200:
                status = "ok"
        except httpx.HTTPError:
            status = "unreachable"
        except Exception:
            status = "unreachable"

        with self._health_lock:
            self._cached_health = (now, status)
        return status

    def summarize(self, query: str, hits: list[HitForSummary]) -> SummaryResult:
        if not hits:
            return SummaryResult(
                text="입력한 질문과 일치하는 근거 문서를 찾지 못했습니다. 다른 키워드로 검색하거나 가중치(alpha)를 조정해 보세요.",
                sentences=[],
                engine=self.engine_name,
            )

        context_block, selected_hits = build_context_block(
            hits,
            max_hits=self.max_hits,
            max_context_chars=self.max_context_chars,
        )
        valid_ranks = {h.rank for h in selected_hits}

        user_prompt = (
            f"질문: {query.strip()}\n\n"
            f"근거 문서:\n{context_block}\n\n"
            "위 근거만 사용해 JSON 스키마에 맞춰 한국어로 요약하세요."
        )
        request_payload: dict[str, Any] = {
            "model": self.model,
            "stream": False,
            "format": SUMMARY_JSON_SCHEMA,
            "options": {"temperature": 0.1},
            "messages": [
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": user_prompt},
            ],
        }

        try:
            response = self._request_post(f"{self.base_url}/api/chat", request_payload)
        except httpx.TimeoutException:
            logger.warning("Ollama summarize timed out for model=%s", self.model)
            return self._fallback_result(query, hits, "timeout")
        except httpx.HTTPError as exc:
            logger.warning("Ollama summarize unreachable for model=%s: %s", self.model, exc)
            return self._fallback_result(query, hits, "unreachable")

        if response.status_code != 200:
            logger.warning("Ollama returned HTTP %s for model=%s", response.status_code, self.model)
            return self._fallback_result(query, hits, f"http_{response.status_code}")

        try:
            envelope = response.json()
            raw_content = envelope["message"]["content"]
        except (ValueError, KeyError, TypeError):
            logger.warning("Ollama returned unexpected response envelope for model=%s", self.model)
            return self._fallback_result(query, hits, "invalid_response")

        verified_summary, failure_reason = build_verified_summary(
            raw_content=raw_content,
            valid_ranks=valid_ranks,
            model_name=self.model,
        )
        if verified_summary is None:
            reason = failure_reason or "no_valid_citations"
            logger.info("Ollama output rejected (%s); falling back to extractive.", reason)
            return self._fallback_result(query, hits, reason)

        return verified_summary
