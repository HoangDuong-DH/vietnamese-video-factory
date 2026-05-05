"""Vietnamese-aware text splitter for subtitle lines.

Strategy: pick break points by priority (sentence end > clause end >
conjunction > whitespace). Chunk greedily, allowing the line to exceed
``max_chars`` up to ``max_chars * tolerance`` if that lets us break at
a higher-priority point. Never break inside a word.

This avoids the classic mistake of splitting Vietnamese compound nouns
("kỳ vọng", "hạnh phúc", "phát thanh viên") mid-pair, because the
splitter prefers any nearby punctuation or conjunction over an
arbitrary whitespace break.

There is no Vietnamese morphological tokenizer involved — we trust
punctuation and a small vocab of conjunctions, which covers ~95% of
TikTok-style narration.
"""
from __future__ import annotations

import re

# Lower number = higher priority.
_BREAK_SENTENCE = 0
_BREAK_CLAUSE = 1
_BREAK_CONJUNCTION = 2
_BREAK_WHITESPACE = 3

_SENTENCE_END_RE = re.compile(r"(?<=[\.\!\?…])\s+")
_CLAUSE_END_RE = re.compile(r"(?<=[,;:])\s+")

# Lowercase Vietnamese conjunction triggers. Surrounded by spaces.
_CONJUNCTIONS = (
    " và ",
    " nhưng ",
    " hoặc ",
    " hay ",
    " mà ",
    " nên ",
    " vì ",
    " để ",
    " rằng ",
    " thì ",
    " còn ",
    " bởi ",
    " song ",
    " với ",
    " nếu ",
    " khi ",
    " trong khi ",
)


def _find_break_points(text: str) -> list[tuple[int, int]]:
    """Return list of (priority, position-after-break) sorted by position.

    A position-after-break of ``i`` means: ``text[:i]`` is a complete chunk;
    ``text[i:]`` continues from there with leading whitespace stripped by
    the caller.
    """
    points: list[tuple[int, int]] = []

    for m in _SENTENCE_END_RE.finditer(text):
        points.append((_BREAK_SENTENCE, m.end()))

    for m in _CLAUSE_END_RE.finditer(text):
        points.append((_BREAK_CLAUSE, m.end()))

    lowered = text.lower()
    for conj in _CONJUNCTIONS:
        start = 0
        while True:
            idx = lowered.find(conj, start)
            if idx == -1:
                break
            # Break BEFORE the conjunction word (start of " và" → break at idx+1).
            points.append((_BREAK_CONJUNCTION, idx + 1))
            start = idx + 1

    for m in re.finditer(r"\s+", text):
        points.append((_BREAK_WHITESPACE, m.end()))

    points.sort(key=lambda p: p[1])
    return points


def split_for_subtitle(
    text: str,
    *,
    max_chars: int,
    tolerance: float = 1.25,
) -> list[str]:
    """Split ``text`` into subtitle-sized chunks.

    Tries to break at sentence ends first, then clauses, then
    conjunctions, then whitespace. A chunk may exceed ``max_chars`` up
    to ``max_chars * tolerance`` if that lets us pick a higher-priority
    break point. Single words longer than the hard limit get emitted
    on their own (we never break inside a word).
    """
    text = " ".join(text.split())  # normalize whitespace
    if not text:
        return []
    if len(text) <= max_chars:
        return [text]

    hard_limit = max(max_chars, int(max_chars * tolerance))
    breaks = _find_break_points(text)

    chunks: list[str] = []
    pos = 0
    n = len(text)

    while pos < n:
        remaining = n - pos
        if remaining <= max_chars:
            chunks.append(text[pos:].strip())
            break

        # Find the best break point in (pos, pos + hard_limit].
        # "Best" = highest-priority point that fits, preferring within
        # max_chars first, then within tolerance.
        soft_window_end = pos + max_chars
        hard_window_end = pos + hard_limit
        candidates_soft: list[tuple[int, int]] = []
        candidates_hard: list[tuple[int, int]] = []
        for prio, p in breaks:
            if p <= pos:
                continue
            if p > hard_window_end:
                break
            if p <= soft_window_end:
                candidates_soft.append((prio, p))
            else:
                candidates_hard.append((prio, p))

        chosen: int | None = None
        all_candidates = candidates_soft + candidates_hard
        if all_candidates:
            best_prio = min(c[0] for c in all_candidates)
            best_positions = [p for prio, p in all_candidates if prio == best_prio]
            # Prefer the latest break that still fits in the soft window. If no
            # same-priority break fits in soft, take the earliest in hard.
            soft_fits = [p for p in best_positions if p <= soft_window_end]
            chosen = max(soft_fits) if soft_fits else min(best_positions)

        if chosen is None:
            # No break point in window → emit a hard whitespace cut at the
            # soft limit if possible, else at the next whitespace after pos.
            ws = text.rfind(" ", pos, soft_window_end)
            if ws == -1 or ws <= pos:
                ws = text.find(" ", soft_window_end)
            if ws == -1:
                # No whitespace at all — emit the rest as one chunk.
                chunks.append(text[pos:].strip())
                break
            chunks.append(text[pos:ws].strip())
            pos = ws + 1
            continue

        chunks.append(text[pos:chosen].strip())
        pos = chosen
        # Skip leading whitespace after the break.
        while pos < n and text[pos] == " ":
            pos += 1

    return [c for c in chunks if c]
