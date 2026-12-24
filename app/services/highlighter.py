import html
import re
import unicodedata

_WORD_RE = re.compile(r"[0-9A-Za-z가-힣_]+")

# Common Korean particles/endings sorted longest-first for suffix stripping.
_KO_PARTICLES = (
    "인가요",
    "은가요",
    "는가요",
    "나요",
    "가요",
    "는지",
    "은지",
    "하면",
    "하는",
    "되는",
    "된다",
    "되어",
    "하여",
    "에서",
    "으로",
    "까지",
    "부터",
    "에게",
    "한테",
    "처럼",
    "보다",
    "인가",
    "는요",
    "은요",
    "은",
    "는",
    "이",
    "가",
    "을",
    "를",
    "의",
    "에",
    "로",
    "과",
    "와",
    "도",
    "만",
)

_STOPWORDS = {
    "the",
    "and",
    "for",
    "are",
    "but",
    "not",
    "you",
    "all",
    "can",
    "with",
    "that",
    "this",
    "from",
    "what",
    "how",
    "when",
    "where",
    "why",
    "which",
    "있나요",
    "어떻게",
    "무엇",
    "알려줘",
    "알려주세요",
    "대해",
    "대한",
}


def extract_highlight_terms(query: str) -> list[str]:
    """Extract normalized search terms (with Korean particle stripping) sorted longest-first."""
    normalized = unicodedata.normalize("NFKC", query or "").strip()
    if not normalized:
        return []

    terms: set[str] = set()
    for raw_token in _WORD_RE.findall(normalized):
        token = raw_token.lower()
        if len(token) < 2 or token in _STOPWORDS:
            continue
        terms.add(token)

        # Strip common trailing Korean particles to match root nouns/verbs.
        for suffix in _KO_PARTICLES:
            if token.endswith(suffix) and len(token) - len(suffix) >= 2:
                stem = token[: -len(suffix)]
                if stem not in _STOPWORDS:
                    terms.add(stem)
                break

    return sorted(terms, key=len, reverse=True)


def highlight_text(text: str, query: str) -> str:
    """Safely HTML-escape text and wrap matching query spans in <mark> tags (XSS-proof)."""
    if not text:
        return ""

    terms = extract_highlight_terms(query)
    if not terms:
        return html.escape(text, quote=True)

    lower_text = text.lower()
    raw_spans: list[tuple[int, int]] = []

    for term in terms:
        term_len = len(term)
        if term_len < 2:
            continue
        start = 0
        while True:
            idx = lower_text.find(term, start)
            if idx == -1:
                break
            raw_spans.append((idx, idx + term_len))
            start = idx + term_len

    if not raw_spans:
        return html.escape(text, quote=True)

    # Merge overlapping or adjacent spans.
    raw_spans.sort(key=lambda pair: (pair[0], -pair[1]))
    merged: list[tuple[int, int]] = [raw_spans[0]]
    for s, e in raw_spans[1:]:
        prev_s, prev_e = merged[-1]
        if s <= prev_e:
            merged[-1] = (prev_s, max(prev_e, e))
        else:
            merged.append((s, e))

    # Escape every slice on the RAW text before inserting <mark> tags.
    parts: list[str] = []
    cursor = 0
    for s, e in merged:
        if s > cursor:
            parts.append(html.escape(text[cursor:s], quote=True))
        parts.append("<mark>")
        parts.append(html.escape(text[s:e], quote=True))
        parts.append("</mark>")
        cursor = e
    if cursor < len(text):
        parts.append(html.escape(text[cursor:], quote=True))

    return "".join(parts)
