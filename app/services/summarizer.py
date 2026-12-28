from abc import ABC, abstractmethod
from dataclasses import dataclass
import re

from app.schemas.schemas import SummaryResult, SummarySentence
from app.services.highlighter import extract_highlight_terms

_SENTENCE_SPLIT_RE = re.compile(r"(?<=[.!?。])\s+|\n+")


@dataclass(slots=True)
class HitForSummary:
    rank: int
    filename: str
    section_title: str | None
    content: str
    score: float


class BaseSummarizer(ABC):
    """Abstract interface allowing plug-and-play swap from extractive to LLM RAG summarizers.

    Example OpenAI / Gemini extension:
        class OpenAISummarizer(BaseSummarizer):
            engine_name = "openai-gpt-4o-mini"
            def summarize(self, query: str, hits: list[HitForSummary]) -> SummaryResult:
                ...
    """

    engine_name: str = "base"

    @abstractmethod
    def summarize(self, query: str, hits: list[HitForSummary]) -> SummaryResult:
        """Produce a grounded summary with inline [rank] citations from retrieved hits."""


class ExtractiveSummarizer(BaseSummarizer):
    """Zero-dependency local extractive summarizer with inline [N] source citations."""

    engine_name: str = "extractive-hybrid-v1"

    def __init__(self, max_sentences: int = 3) -> None:
        self.max_sentences = max_sentences

    def summarize(self, query: str, hits: list[HitForSummary]) -> SummaryResult:
        if not hits:
            return SummaryResult(
                text="입력한 질문과 일치하는 근거 문서를 찾지 못했습니다. 다른 키워드로 검색하거나 가중치(alpha)를 조정해 보세요.",
                sentences=[],
                engine=self.engine_name,
            )

        terms = extract_highlight_terms(query)
        candidates: list[tuple[float, int, str]] = []

        for hit in hits[:4]:
            raw_sentences = _SENTENCE_SPLIT_RE.split(hit.content)
            for idx, sent in enumerate(raw_sentences):
                cleaned = re.sub(r"^[\-\*\u2022>\s]+", "", sent).strip()
                cleaned = re.sub(r"\s+", " ", cleaned)
                if len(cleaned) < 16:
                    continue
                if len(cleaned) > 220:
                    cleaned = cleaned[:217].rstrip() + "..."

                lower_sent = cleaned.lower()
                matched_terms = sum(1 for t in terms if t in lower_sent)
                overlap_ratio = (matched_terms / len(terms)) if terms else 0.0
                position_boost = 0.08 if idx == 0 else 0.0
                score = (overlap_ratio * 0.65) + (hit.score * 0.30) + position_boost
                candidates.append((score, hit.rank, cleaned))

        if not candidates:
            top = hits[0]
            fallback_text = re.sub(r"\s+", " ", top.content).strip()[:200]
            if len(top.content.strip()) > 200:
                fallback_text += "..."
            return SummaryResult(
                text=f"{fallback_text} [{top.rank}]",
                sentences=[SummarySentence(text=fallback_text, citations=[top.rank])],
                engine=self.engine_name,
            )

        candidates.sort(key=lambda item: item[0], reverse=True)

        selected: list[SummarySentence] = []
        seen_signatures: list[str] = []

        for _, rank, sent in candidates:
            sig = re.sub(r"\W+", "", sent.lower())[:40]
            if any(sig and (sig in prev or prev in sig) for prev in seen_signatures):
                continue
            seen_signatures.append(sig)
            selected.append(SummarySentence(text=sent, citations=[rank]))
            if len(selected) >= self.max_sentences:
                break

        summary_text = " ".join(
            f"{s.text} [{', '.join(str(c) for c in s.citations)}]" for s in selected
        )
        return SummaryResult(
            text=summary_text,
            sentences=selected,
            engine=self.engine_name,
        )


def build_summarizer(app_settings) -> BaseSummarizer:
    """Instantiate the configured summarizer (`extractive` default or `ollama`)."""
    if getattr(app_settings, "llm_provider_normalized", "extractive") == "ollama":
        from app.services.ollama_summarizer import OllamaSummarizer

        return OllamaSummarizer(
            base_url=app_settings.validated_ollama_base_url,
            model=app_settings.OLLAMA_MODEL,
            timeout_seconds=app_settings.OLLAMA_TIMEOUT_SECONDS,
            health_timeout_seconds=app_settings.OLLAMA_HEALTH_TIMEOUT_SECONDS,
            max_hits=app_settings.LLM_MAX_HITS,
            max_context_chars=app_settings.LLM_MAX_CONTEXT_CHARS,
            fallback=ExtractiveSummarizer(),
        )
    return ExtractiveSummarizer()

