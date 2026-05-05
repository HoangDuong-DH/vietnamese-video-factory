"""Script validation + normalization.

Confirms a script JSON file matches the schema documented in
``docs/SCRIPT_SCHEMA.md`` (also embedded in this module's tests) and
saves a normalized copy to
``outputs/{video_id}/latest/script.normalized.json``.

Phase 1 only validates narration scripts. Phase 2 will extend to
``raw_content`` JSON validation (see ``inputs/raw_contents.jsonl``).
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

from .core.paths import load_app_config, video_output_dir


REQUIRED_TOP_LEVEL = ("video_id", "title", "scenes")


class ScriptValidationError(Exception):
    pass


def validate_script(data: dict[str, Any]) -> dict[str, Any]:
    """Validate and return a normalized copy of the script."""
    missing = [k for k in REQUIRED_TOP_LEVEL if k not in data]
    if missing:
        raise ScriptValidationError(f"Missing required fields: {missing}")

    if not isinstance(data["scenes"], list) or not data["scenes"]:
        raise ScriptValidationError("'scenes' must be a non-empty list")

    app_cfg = load_app_config()
    normalized: dict[str, Any] = {
        "video_id": str(data["video_id"]).strip(),
        "title": str(data["title"]).strip(),
        "language": str(data.get("language") or app_cfg["default_language"]),
        "tts_profile": data.get("tts_profile") or app_cfg["default_tts_profile"],
        "scenes": [],
    }

    for k in ("provider", "model", "voice_name", "voice", "style"):
        if k in data and data[k]:
            normalized[k] = data[k]

    # Phase 2: keywords used for footage search by MoneyPrinterTurbo.
    # Optional. When present, build_task_video_request uses them as
    # video_terms; otherwise we derive terms from the title.
    if "search_keywords" in data and data["search_keywords"]:
        kw = data["search_keywords"]
        if isinstance(kw, str):
            normalized["search_keywords"] = [t.strip() for t in kw.split(",") if t.strip()]
        elif isinstance(kw, list):
            normalized["search_keywords"] = [str(t).strip() for t in kw if str(t).strip()]
        else:
            raise ScriptValidationError("'search_keywords' must be a list or comma-separated string")

    for idx, scene in enumerate(data["scenes"]):
        if not isinstance(scene, dict):
            raise ScriptValidationError(f"Scene #{idx} is not an object")
        narration = scene.get("narration")
        if not narration or not str(narration).strip():
            raise ScriptValidationError(f"Scene #{idx} has empty narration")
        normalized["scenes"].append(
            {
                "id": scene.get("id") or f"s{idx + 1}",
                "narration": str(narration).strip(),
                "duration_hint_seconds": float(scene.get("duration_hint_seconds") or 0.0),
            }
        )

    if not normalized["video_id"]:
        raise ScriptValidationError("video_id is empty after normalization")

    return normalized


def load_and_validate(script_path: Path) -> dict[str, Any]:
    if not script_path.exists():
        raise ScriptValidationError(f"Script file not found: {script_path}")
    with script_path.open("r", encoding="utf-8") as f:
        try:
            raw = json.load(f)
        except json.JSONDecodeError as e:
            raise ScriptValidationError(f"Invalid JSON in {script_path}: {e}") from e
    return validate_script(raw)


def write_normalized(normalized: dict[str, Any]) -> Path:
    out = video_output_dir(normalized["video_id"]) / "script.normalized.json"
    with out.open("w", encoding="utf-8") as f:
        json.dump(normalized, f, ensure_ascii=False, indent=2)
    return out


def _cli(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Validate a video script JSON file")
    parser.add_argument("script", type=Path)
    args = parser.parse_args(argv)
    try:
        normalized = load_and_validate(args.script)
    except ScriptValidationError as e:
        print(f"INVALID: {e}", file=sys.stderr)
        return 1
    out = write_normalized(normalized)
    scenes = len(normalized["scenes"])
    print(f"OK: {normalized['video_id']} - {scenes} scenes, profile={normalized['tts_profile']}")
    print(f"Normalized script saved to: {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(_cli())
