"""Evidence-grade document ingestion, SHA-256 hashing, span-preserving chunking, and verbatim quote alignment."""

from __future__ import annotations

import hashlib
import io
import re
from dataclasses import dataclass
from pathlib import Path

from rapidfuzz import fuzz


@dataclass(frozen=True)
class ParsedDocument:
    filename: str
    file_sha256: str
    raw_text: str
    page_offsets: tuple[tuple[int, int, int], ...]  # (page_number, char_start, char_end)


@dataclass(frozen=True)
class TextChunk:
    chunk_index: int
    text: str
    char_start: int
    char_end: int
    page_number: int


@dataclass(frozen=True)
class AlignedSpan:
    exact_quote: str
    char_start: int
    char_end: int
    match_type: str  # "exact" | "case_insensitive" | "fuzzy"
    score: float


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def normalize_newlines(text: str) -> str:
    return text.replace("\r\n", "\n").replace("\r", "\n").strip()


def parse_document_bytes(filename: str, data: bytes) -> ParsedDocument:
    """Parse TXT, MD, PDF, or DOCX bytes into normalized text with SHA-256 chain-of-custody digest."""
    digest = sha256_bytes(data)
    ext = Path(filename).suffix.lower()

    if ext in ("", ".txt", ".md", ".log", ".csv", ".json"):
        raw_text = normalize_newlines(data.decode("utf-8", errors="replace"))
        return ParsedDocument(
            filename=filename,
            file_sha256=digest,
            raw_text=raw_text,
            page_offsets=((1, 0, len(raw_text)),),
        )

    if ext == ".pdf":
        from pypdf import PdfReader

        reader = PdfReader(io.BytesIO(data))
        parts: list[str] = []
        offsets: list[tuple[int, int, int]] = []
        cursor = 0
        for idx, page in enumerate(reader.pages, start=1):
            page_text = normalize_newlines(page.extract_text() or "")
            if parts:
                parts.append("\n\n")
                cursor += 2
            start = cursor
            parts.append(page_text)
            cursor += len(page_text)
            offsets.append((idx, start, cursor))
        return ParsedDocument(
            filename=filename,
            file_sha256=digest,
            raw_text="".join(parts),
            page_offsets=tuple(offsets) or ((1, 0, 0),),
        )

    if ext == ".docx":
        from docx import Document

        doc = Document(io.BytesIO(data))
        paragraphs = [p.text.strip() for p in doc.paragraphs if p.text and p.text.strip()]
        raw_text = normalize_newlines("\n\n".join(paragraphs))
        return ParsedDocument(
            filename=filename,
            file_sha256=digest,
            raw_text=raw_text,
            page_offsets=((1, 0, len(raw_text)),),
        )

    raise ValueError(f"Unsupported document format: {ext!r}. Supported: .txt, .md, .pdf, .docx")


def parse_plain_text(filename: str, text: str) -> ParsedDocument:
    """Create a ParsedDocument directly from in-memory text (computes SHA-256 of UTF-8 bytes)."""
    raw = normalize_newlines(text)
    return ParsedDocument(
        filename=filename,
        file_sha256=sha256_bytes(raw.encode("utf-8")),
        raw_text=raw,
        page_offsets=((1, 0, len(raw)),),
    )


_SENTENCE_RE = re.compile(r"[^\n]+?(?:[.!?](?=\s|$)|(?=\n)|$)", re.DOTALL)


def _sentence_spans(text: str) -> list[tuple[int, int]]:
    spans: list[tuple[int, int]] = []
    for m in _SENTENCE_RE.finditer(text):
        s, e = m.start(), m.end()
        while s < e and text[s].isspace():
            s += 1
        while e > s and text[e - 1].isspace():
            e -= 1
        if e > s:
            spans.append((s, e))
    return spans


def _page_for_offset(offset: int, page_offsets: tuple[tuple[int, int, int], ...]) -> int:
    for page_num, start, end in page_offsets:
        if start <= offset <= end:
            return page_num
    return 1


def chunk_text_with_spans(
    raw_text: str,
    *,
    max_chars: int = 900,
    overlap_sentences: int = 1,
    page_offsets: tuple[tuple[int, int, int], ...] = (),
) -> list[TextChunk]:
    """Split text into sentence-aligned chunks guaranteeing raw_text[start:end] == chunk.text."""
    if not raw_text.strip():
        return []
    if not page_offsets:
        page_offsets = ((1, 0, len(raw_text)),)

    sent_spans = _sentence_spans(raw_text)
    if not sent_spans:
        return [
            TextChunk(
                chunk_index=0,
                text=raw_text,
                char_start=0,
                char_end=len(raw_text),
                page_number=1,
            )
        ]

    chunks: list[TextChunk] = []
    i = 0
    chunk_idx = 0
    n = len(sent_spans)
    while i < n:
        start_char = sent_spans[i][0]
        end_char = sent_spans[i][1]
        j = i + 1
        while j < n and (sent_spans[j][1] - start_char) <= max_chars:
            end_char = sent_spans[j][1]
            j += 1

        chunk_text = raw_text[start_char:end_char]
        chunks.append(
            TextChunk(
                chunk_index=chunk_idx,
                text=chunk_text,
                char_start=start_char,
                char_end=end_char,
                page_number=_page_for_offset(start_char, page_offsets),
            )
        )
        chunk_idx += 1

        if j >= n:
            break
        next_i = max(i + 1, j - overlap_sentences)
        i = next_i

    return chunks


def align_quote_to_source(
    quote: str,
    raw_text: str,
    *,
    hint_start: int = 0,
    hint_end: int | None = None,
    min_fuzzy_score: float = 85.0,
) -> AlignedSpan | None:
    """Snap a model-emitted quote to exact verbatim (char_start, char_end) in raw_text.

    Returns None if the quote cannot be reliably grounded (prevents hallucinated excerpts).
    """
    q = quote.strip()
    if not q or not raw_text:
        return None

    # 1. Exact substring match (prefer inside hint window if provided)
    if hint_end is not None and 0 <= hint_start < hint_end <= len(raw_text):
        window = raw_text[hint_start:hint_end]
        pos = window.find(q)
        if pos != -1:
            s = hint_start + pos
            return AlignedSpan(raw_text[s : s + len(q)], s, s + len(q), "exact", 100.0)

    pos = raw_text.find(q)
    if pos != -1:
        return AlignedSpan(raw_text[pos : pos + len(q)], pos, pos + len(q), "exact", 100.0)

    # 2. Case-insensitive exact match
    low_raw = raw_text.lower()
    low_q = q.lower()
    pos = low_raw.find(low_q)
    if pos != -1:
        return AlignedSpan(raw_text[pos : pos + len(q)], pos, pos + len(q), "case_insensitive", 99.0)

    # 3. Fuzzy alignment via rapidfuzz.fuzz.partial_ratio_alignment
    alignment = fuzz.partial_ratio_alignment(low_q, low_raw)
    if alignment is None or alignment.score < min_fuzzy_score:
        return None

    s = max(0, alignment.dest_start)
    e = min(len(raw_text), alignment.dest_end)
    # Trim leading/trailing whitespace so highlight edges are crisp
    while s < e and raw_text[s].isspace():
        s += 1
    while e > s and raw_text[e - 1].isspace():
        e -= 1
    if e <= s:
        return None
    return AlignedSpan(
        exact_quote=raw_text[s:e],
        char_start=s,
        char_end=e,
        match_type="fuzzy",
        score=round(float(alignment.score), 2),
    )
