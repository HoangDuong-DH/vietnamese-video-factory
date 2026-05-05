"""MoneyPrinterTurbo payload builder.

Phase 1 produces a minimal "skeleton" payload that points at our
outputs. The skeleton is intentionally provider-agnostic: it tells you
WHERE the narration audio, the subtitles, and the scene-level audio
live. Phase 2 will translate this into the actual
``POST /api/v1/videos`` body that MoneyPrinterTurbo expects.

The exporter (``src/exporters/moneyprinter.py``) writes this payload to
``outputs/{video_id}/latest/exports/moneyprinter/payload.json``.
"""
from __future__ import annotations

from pathlib import Path
from typing import Any


def build_moneyprinter_payload(
    *,
    script_data: dict[str, Any],
    tts_report,
    srt_path: Path | None,
    narration_text_path: Path | None,
) -> dict[str, Any]:
    """Return the Phase 1 payload skeleton.

    All file paths are absolute strings so the bundle is portable across
    different working directories.
    """
    narration_audio_path: str | None = None
    if tts_report and getattr(tts_report, "narration_path", None):
        narration_audio_path = str(tts_report.narration_path)

    scene_audios: list[dict[str, Any]] = []
    if tts_report and getattr(tts_report, "scenes", None):
        for s in tts_report.scenes:
            scene_audios.append(
                {
                    "scene_id": s.scene_id,
                    "audio_path": str(s.audio_path) if s.audio_path else None,
                    "duration_seconds": s.duration_seconds,
                    "narration": s.text,
                }
            )

    return {
        "_schema": "moneyprinter-skeleton-v1",
        "_phase": 1,
        "_note": (
            "This is a Phase 1 skeleton — paths only. "
            "Phase 2 will produce the full MoneyPrinterTurbo /api/v1/videos request body."
        ),
        "video_id": script_data["video_id"],
        "title": script_data.get("title"),
        "language": script_data.get("language", "vi-VN"),
        "narration_audio_path": narration_audio_path,
        "subtitle_path": str(srt_path) if srt_path else None,
        "narration_text_path": str(narration_text_path) if narration_text_path else None,
        "scene_audio_paths": scene_audios,
        "scenes": script_data.get("scenes", []),
    }
