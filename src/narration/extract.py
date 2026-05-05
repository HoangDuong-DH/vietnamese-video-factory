"""Extract narration text from a normalized script.

Writes ``outputs/{video_id}/latest/narration.txt``: a single plain-text
file with each scene's narration on its own paragraph (blank line
between scenes).
"""
from __future__ import annotations

import argparse
from pathlib import Path
from typing import Any

from ..core.paths import video_output_dir
from ..validators import load_and_validate


def build_narration_text(script_data: dict[str, Any]) -> str:
    parts = [scene["narration"].strip() for scene in script_data["scenes"]]
    return "\n\n".join(parts).strip() + "\n"


def write_narration(script_data: dict[str, Any]) -> Path:
    text = build_narration_text(script_data)
    out = video_output_dir(script_data["video_id"]) / "narration.txt"
    out.write_text(text, encoding="utf-8")
    return out


def _cli(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Extract narration text")
    parser.add_argument("script", type=Path)
    args = parser.parse_args(argv)
    data = load_and_validate(args.script)
    out = write_narration(data)
    text = build_narration_text(data)
    print(f"Wrote {len(text)} chars to: {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(_cli())
