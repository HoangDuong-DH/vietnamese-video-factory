"""Tests for the MoneyPrinterTurbo payload builder (skeleton + full request)."""
from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

import pytest

from src.payload_builder import build_moneyprinter_payload


def _fake_scene(scene_id: str, audio_path: Path | None, duration: float | None, text: str):
    return SimpleNamespace(
        scene_id=scene_id,
        audio_path=audio_path,
        duration_seconds=duration,
        text=text,
    )


def _fake_report(narration_path: Path | None, scenes):
    return SimpleNamespace(narration_path=narration_path, scenes=scenes)


def test_payload_includes_paths_and_scene_audio(tmp_path: Path):
    s1 = tmp_path / "s1.wav"
    s1.touch()
    s2 = tmp_path / "s2.wav"
    s2.touch()
    narration = tmp_path / "narration.wav"
    narration.touch()
    srt = tmp_path / "subtitles.srt"
    srt.touch()
    narration_text = tmp_path / "narration.txt"
    narration_text.touch()

    script = {
        "video_id": "video_test",
        "title": "T",
        "language": "vi-VN",
        "scenes": [
            {"id": "s1", "narration": "A.", "duration_hint_seconds": 2.0},
            {"id": "s2", "narration": "B.", "duration_hint_seconds": 3.0},
        ],
    }
    report = _fake_report(
        narration,
        [
            _fake_scene("s1", s1, 2.1, "A."),
            _fake_scene("s2", s2, 3.2, "B."),
        ],
    )

    payload = build_moneyprinter_payload(
        script_data=script,
        tts_report=report,
        srt_path=srt,
        narration_text_path=narration_text,
    )

    assert payload["_schema"] == "moneyprinter-skeleton-v1"
    assert payload["video_id"] == "video_test"
    assert payload["narration_audio_path"] == str(narration)
    assert payload["subtitle_path"] == str(srt)
    assert payload["narration_text_path"] == str(narration_text)
    assert len(payload["scene_audio_paths"]) == 2
    assert payload["scene_audio_paths"][0]["scene_id"] == "s1"
    assert payload["scene_audio_paths"][0]["audio_path"] == str(s1)


def test_payload_handles_missing_tts_report():
    script = {
        "video_id": "video_test",
        "title": "T",
        "language": "vi-VN",
        "scenes": [{"id": "s1", "narration": "A."}],
    }
    payload = build_moneyprinter_payload(
        script_data=script,
        tts_report=None,
        srt_path=None,
        narration_text_path=None,
    )
    assert payload["narration_audio_path"] is None
    assert payload["scene_audio_paths"] == []


# ---------------------------------------------------------------------------
# Phase 2 — build_task_video_request
# ---------------------------------------------------------------------------

from src.payload_builder import build_task_video_request, derive_video_terms


def test_derive_video_terms_uses_explicit_keywords():
    s = {"title": "Bất kỳ", "search_keywords": ["dopamine", "brain", "TikTok"]}
    assert derive_video_terms(s) == ["dopamine", "brain", "TikTok"]


def test_derive_video_terms_falls_back_to_title():
    s = {"title": "Dopamine không phải hormone hạnh phúc"}
    terms = derive_video_terms(s)
    assert "dopamine" in terms
    assert "hormone" in terms
    # Vietnamese stopword "không" should be filtered.
    assert "không" not in terms


def test_derive_video_terms_dedup_and_limit():
    s = {"search_keywords": ["a", "a", "b", "c", "d", "e", "f", "g", "h", "i"]}
    terms = derive_video_terms(s, max_terms=5)
    assert len(terms) == 5
    assert terms[0] == "a"


def test_build_task_video_request_minimal(tmp_path: Path):
    audio = tmp_path / "narration.wav"
    audio.write_bytes(b"\x00")  # placeholder
    script = {
        "video_id": "video_test",
        "title": "Dopamine và phần thưởng",
        "language": "vi-VN",
        "scenes": [
            {"id": "s1", "narration": "Câu một."},
            {"id": "s2", "narration": "Câu hai."},
        ],
    }
    payload = build_task_video_request(
        script_data=script,
        narration_audio_path=audio,
    )
    assert payload["video_subject"] == "Dopamine và phần thưởng"
    assert payload["video_aspect"] == "9:16"
    assert payload["video_source"] == "pexels"
    assert payload["subtitle_enabled"] is False  # custom_audio_file disables this anyway
    assert payload["custom_audio_file"] == str(audio.resolve())
    assert isinstance(payload["video_terms"], list)
    assert payload["video_language"] == "vi-VN"
    assert "Câu một" in payload["video_script"]
    assert "Câu hai" in payload["video_script"]


def test_build_task_video_request_overrides(tmp_path: Path):
    audio = tmp_path / "narration.mp3"
    audio.write_bytes(b"\x00")
    script = {"video_id": "v", "title": "T", "scenes": [{"id": "s1", "narration": "."}]}
    payload = build_task_video_request(
        script_data=script,
        narration_audio_path=audio,
        overrides={
            "video_aspect": "16:9",
            "video_source": "pixabay",
            "video_terms": ["custom", "keywords"],
            "video_clip_duration": 8,
            "video_count": 3,
        },
    )
    assert payload["video_aspect"] == "16:9"
    assert payload["video_source"] == "pixabay"
    assert payload["video_terms"] == ["custom", "keywords"]
    assert payload["video_clip_duration"] == 8
    assert payload["video_count"] == 3


def test_build_task_video_request_rejects_missing_audio(tmp_path: Path):
    script = {"video_id": "v", "title": "T", "scenes": [{"id": "s1", "narration": "."}]}
    with pytest.raises(ValueError):
        build_task_video_request(
            script_data=script,
            narration_audio_path=tmp_path / "does-not-exist.wav",
        )
