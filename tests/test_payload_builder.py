"""Tests for the MoneyPrinterTurbo payload skeleton."""
from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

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
