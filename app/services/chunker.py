from dataclasses import dataclass
import re

from app.services.parser import ParsedDocument

_PARAGRAPH_SPLIT_RE = re.compile(r"\n{2,}")
_SENTENCE_SPLIT_RE = re.compile(r"(?<=[.!?。])\s+|\n+")


@dataclass(slots=True)
class ChunkPayload:
    chunk_index: int
    page_number: int | None
    section_title: str | None
    content: str
    char_start: int
    char_end: int
    token_count: int


def _count_tokens(text: str) -> int:
    return len(re.findall(r"[\w가-힣]+", text))


def _split_long_segment(text: str, start_offset: int, max_len: int) -> list[tuple[str, int, int]]:
    """Split a segment longer than max_len on whitespace boundaries if possible."""
    if len(text) <= max_len:
        return [(text, start_offset, start_offset + len(text))]

    pieces: list[tuple[str, int, int]] = []
    pos = 0
    total = len(text)
    while pos < total:
        end = min(pos + max_len, total)
        if end < total:
            split_at = text.rfind(" ", pos + max(1, max_len // 2), end)
            if split_at > pos:
                end = split_at
        raw_slice = text[pos:end]
        lead_ws = len(raw_slice) - len(raw_slice.lstrip())
        stripped = raw_slice.strip()
        if stripped:
            abs_start = start_offset + pos + lead_ws
            abs_end = abs_start + len(stripped)
            pieces.append((stripped, abs_start, abs_end))
        pos = end
        while pos < total and text[pos].isspace():
            pos += 1
    return pieces


def _extract_units(section_text: str, section_start: int, chunk_size: int) -> list[tuple[str, int, int]]:
    """Break a section into paragraph/sentence units preserving original character offsets."""
    units: list[tuple[str, int, int]] = []
    para_cursor = 0

    para_spans: list[tuple[int, int]] = []
    for m in _PARAGRAPH_SPLIT_RE.finditer(section_text):
        if m.start() > para_cursor:
            para_spans.append((para_cursor, m.start()))
        para_cursor = m.end()
    if para_cursor < len(section_text):
        para_spans.append((para_cursor, len(section_text)))

    for p_start, p_end in para_spans:
        para = section_text[p_start:p_end]
        stripped_para = para.strip()
        if not stripped_para:
            continue
        lead_ws = len(para) - len(para.lstrip())
        abs_p_start = section_start + p_start + lead_ws

        if len(stripped_para) <= chunk_size:
            units.append((stripped_para, abs_p_start, abs_p_start + len(stripped_para)))
            continue

        # Split oversized paragraphs on sentence boundaries.
        s_cursor = 0
        for m in _SENTENCE_SPLIT_RE.finditer(stripped_para):
            seg = stripped_para[s_cursor : m.start()]
            s_stripped = seg.strip()
            if s_stripped:
                s_lead = len(seg) - len(seg.lstrip())
                u_start = abs_p_start + s_cursor + s_lead
                units.extend(_split_long_segment(s_stripped, u_start, chunk_size))
            s_cursor = m.end()
        if s_cursor < len(stripped_para):
            seg = stripped_para[s_cursor:]
            s_stripped = seg.strip()
            if s_stripped:
                s_lead = len(seg) - len(seg.lstrip())
                u_start = abs_p_start + s_cursor + s_lead
                units.extend(_split_long_segment(s_stripped, u_start, chunk_size))

    return units


def chunk_document(
    parsed: ParsedDocument,
    chunk_size: int = 500,
    chunk_overlap: int = 100,
) -> list[ChunkPayload]:
    """Chunk parsed document sections with boundary preservation, overlap, and exact offsets."""
    if chunk_size < 50:
        raise ValueError("chunk_size must be at least 50 characters.")
    if chunk_overlap < 0 or chunk_overlap >= chunk_size:
        raise ValueError("chunk_overlap must satisfy 0 <= chunk_overlap < chunk_size.")

    chunks: list[ChunkPayload] = []
    chunk_idx = 0

    for section in parsed.sections:
        units = _extract_units(section.text, section.char_start, chunk_size)
        if not units:
            continue

        i = 0
        while i < len(units):
            selected: list[tuple[str, int, int]] = []
            current_start = units[i][1]
            current_end = units[i][2]
            j = i

            while j < len(units):
                _, u_start, u_end = units[j]
                candidate_len = u_end - current_start
                if selected and candidate_len > chunk_size:
                    break
                selected.append(units[j])
                current_end = u_end
                j += 1

            # Slice directly from raw_text so offsets and separators are exact.
            content = parsed.raw_text[current_start:current_end].strip()
            if content:
                chunks.append(
                    ChunkPayload(
                        chunk_index=chunk_idx,
                        page_number=section.page_number,
                        section_title=section.section_title,
                        content=content,
                        char_start=current_start,
                        char_end=current_start + len(content),
                        token_count=_count_tokens(content),
                    )
                )
                chunk_idx += 1

            if j >= len(units):
                break

            if chunk_overlap == 0:
                i = j
            else:
                # Rewind to keep trailing units fitting within chunk_overlap.
                next_i = j
                while next_i > i + 1 and (current_end - units[next_i - 1][1]) <= chunk_overlap:
                    next_i -= 1
                if next_i == j and (current_end - units[j - 1][1]) <= chunk_size and j - 1 > i:
                    next_i = j - 1
                i = max(i + 1, next_i)

    return chunks
