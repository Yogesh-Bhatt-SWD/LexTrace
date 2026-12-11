"""Clause-aware chunking (PPT: Article -> Section -> Clause -> Sub-clause).

Parent chunk = one whole clause. Child chunks = ~180-word windows of the
clause text, each keeping its own page number. Retrieval returns the child
(with its page); the UI can expand to the parent clause.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

CLAUSE_RE = re.compile(
    r"^(?:ARTICLE|SECTION|CLAUSE)\s+(\d+(?:\.\d+)?)\s*[—\-–]\s*(.+)$",
    re.IGNORECASE | re.MULTILINE,
)

CHILD_WORDS = 180


@dataclass
class Chunk:
    clause: str          # e.g. "Clause 7 — Termination"
    clause_type: str     # e.g. "Termination"
    page: int            # 1-based page the child chunk starts on
    text: str            # child chunk text
    parent_text: str     # full clause text (for parent expansion)


def _clause_type(title: str) -> str:
    t = title.lower()
    for key in ("termination", "confidential", "payment", "indemnif",
                "force majeure", "renewal", "governing law", "liability",
                "intellectual property", "non-compete", "dispute",
                "assignment", "warranty", "notice", "definitions"):
        if key in t:
            return key.title().replace("Indemnif", "Indemnification")
    return "General"


def chunk_pages(pages: list[tuple[int, str]]) -> list[Chunk]:
    """pages: list of (page_number, page_text). Returns child chunks."""
    # Join page texts with newlines preserved, so the clause-heading regex
    # (anchored per line) matches only the heading line. Word spans from
    # re.finditer give exact char offsets for mapping headings to words.
    full = "\n".join(text for _, text in pages)
    words: list[tuple[int, str]] = []
    offsets: list[int] = []
    for m in re.finditer(r"\S+", full):
        # Page of a word: count newlines is unreliable across pages, so
        # derive it from the cumulative page text lengths instead.
        offsets.append(m.start())
        words.append((0, m.group(0)))
    # Assign pages: walk page boundaries in `full`.
    page_bounds = []
    pos = 0
    for pno, text in pages:
        page_bounds.append((pos, pos + len(text), pno))
        pos += len(text) + 1  # +1 for the "\n" joiner
    import bisect
    starts = [b[0] for b in page_bounds]
    words = [(page_bounds[bisect.bisect_right(starts, off) - 1][2], w)
             for off, (_, w) in zip(offsets, words)]

    clause_spans: list[tuple[int, str, str]] = []  # (word_idx, heading, title)
    for m in CLAUSE_RE.finditer(full):
        title = m.group(2).strip()
        word_idx = max(0, bisect.bisect_right(offsets, m.start()) - 1)
        kind_word = m.group(0).split()[0].title()
        num_word = m.group(0).split()[1]
        heading = f"{kind_word} {num_word} — {title}"
        clause_spans.append((word_idx, heading, title))
    if not clause_spans:
        clause_spans = [(0, "Clause 1 — General", "General")]

    chunks: list[Chunk] = []
    for idx, (start, heading, title) in enumerate(clause_spans):
        end = clause_spans[idx + 1][0] if idx + 1 < len(clause_spans) else len(words)
        clause_words = words[start:end]
        if not clause_words:
            continue
        parent_text = " ".join(w for _, w in clause_words)
        ctype = _clause_type(title)
        # Child windows of ~180 words.
        for s in range(0, len(clause_words), CHILD_WORDS):
            window = clause_words[s:s + CHILD_WORDS]
            chunks.append(Chunk(
                clause=heading[:120],
                clause_type=ctype,
                page=window[0][0],
                text=" ".join(w for _, w in window),
                parent_text=parent_text,
            ))
    return chunks
