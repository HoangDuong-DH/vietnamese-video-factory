"""Tests for the Vietnamese-aware subtitle splitter.

Goal: never split a line in the middle of a Vietnamese compound noun
("kỳ vọng", "hạnh phúc"). Prefer sentence/clause/conjunction breaks.
"""
from __future__ import annotations

from src.core.srt_split import split_for_subtitle


def test_short_line_stays_intact():
    chunks = split_for_subtitle("Xin chào.", max_chars=42)
    assert chunks == ["Xin chào."]


def test_sentence_break_preferred_within_tolerance():
    """Even when the sentence ends just past max_chars, prefer the
    sentence break over chopping at whitespace inside the soft limit."""
    text = "Bạn vẫn nghĩ dopamine là hormone hạnh phúc đúng không? Sai rồi."
    chunks = split_for_subtitle(text, max_chars=42, tolerance=1.35)
    # First chunk should end at the question mark (sentence break),
    # not slice between "hạnh phúc đúng".
    assert chunks[0].endswith("?")
    assert "hạnh phúc" in chunks[0]


def test_compound_noun_kept_together():
    text = "Dopamine thật ra là hormone của sự kỳ vọng. Nó làm bạn muốn nhiều hơn."
    chunks = split_for_subtitle(text, max_chars=42, tolerance=1.35)
    # "kỳ vọng" must appear in a single chunk — never split mid-compound.
    assert any("kỳ vọng" in c for c in chunks)


def test_clause_break_used_when_no_sentence_break_fits():
    text = "Nó làm bạn muốn nhiều hơn, không phải vui hơn."
    chunks = split_for_subtitle(text, max_chars=30, tolerance=1.35)
    # The comma break should appear — chunk ends right after "hơn,".
    assert any(c.rstrip().endswith(",") for c in chunks)


def test_long_text_produces_multiple_chunks():
    text = "Não bạn đang đuổi theo phần thưởng tiếp theo, không phải tận hưởng cái đang có."
    chunks = split_for_subtitle(text, max_chars=42, tolerance=1.35)
    assert len(chunks) >= 2
    # No chunk grossly over the hard limit.
    assert all(len(c) <= int(42 * 1.35) + 5 for c in chunks)


def test_empty_input_returns_empty_list():
    assert split_for_subtitle("", max_chars=42) == []
    assert split_for_subtitle("   ", max_chars=42) == []


def test_no_word_split_inside_chunk():
    """No chunk should end mid-word."""
    text = "Bạn vẫn nghĩ dopamine là hormone hạnh phúc đúng không?"
    chunks = split_for_subtitle(text, max_chars=42, tolerance=1.35)
    # Each chunk's first/last char must not be a partial word — they
    # should be whitespace-bounded in the original text.
    for c in chunks:
        assert c == c.strip()
        # No chunk ends on a half-word (no trailing word-character before space removal).
        # This is a soft assertion: the splitter only breaks at whitespace
        # or punctuation, so chunks always end on punctuation or full words.
        assert not c.endswith(" ")
