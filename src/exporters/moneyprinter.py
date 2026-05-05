"""MoneyPrinterTurbo export bundle.

Phase 1 writes a placeholder manifest at
``outputs/{video_id}/latest/exports/moneyprinter/`` so downstream
tools can locate our outputs. Phase 2 will fill ``payload.json`` with
a full MoneyPrinterTurbo /api/v1/videos POST body and copy media into
the export directory if needed.

Keep this file separate from ``payload_builder.py``: the *exporter*
owns where files land and how they're named; the *payload builder*
owns the JSON shape of the API request.
"""
from __future__ import annotations

from pathlib import Path
from typing import Any

from ..core.paths import save_json, video_exports_dir
from ..payload_builder import build_moneyprinter_payload


PHASE = 1


def write_placeholder(
    *,
    script_data: dict[str, Any],
    tts_report,
    srt_path: Path | None,
    narration_text_path: Path | None,
) -> Path:
    """Write a minimal manifest + a payload-skeleton to the export dir."""
    export_dir = video_exports_dir(script_data["video_id"], "moneyprinter")

    payload = build_moneyprinter_payload(
        script_data=script_data,
        tts_report=tts_report,
        srt_path=srt_path,
        narration_text_path=narration_text_path,
    )

    save_json(export_dir / "payload.json", payload)

    manifest = {
        "video_id": script_data["video_id"],
        "phase": PHASE,
        "status": "placeholder",
        "narration_audio_path": payload.get("narration_audio_path"),
        "subtitle_path": payload.get("subtitle_path"),
        "narration_text_path": payload.get("narration_text_path"),
        "scene_audio_paths": payload.get("scene_audio_paths", []),
        "todo": [
            "Phase 2: build full POST /api/v1/videos body for MoneyPrinterTurbo.",
            "Phase 2: copy media into export dir if MoneyPrinterTurbo runs in Docker.",
            "Phase 2: implement src/moneyprinter_client.py to call the API.",
        ],
    }
    save_json(export_dir / "manifest.json", manifest)
    return export_dir
