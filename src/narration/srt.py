"""SRT generator.

When per-scene audio is available, time the SRT against actual audio
durations (probed from the WAV header, or read from cache index for MP3).
When it isn't (e.g. before TTS runs), fall back to
``duration_hint_seconds`` then to a word-count estimate.
Vietnamese-aware splitting comes from ``src/core/srt_split.py``.
"""
from __future__ import annotations

import argparse
from pathlib import Path
from typing import Any, Iterable

from ..core.audio import probe_duration
from ..core.paths import load_app_config, video_output_dir
from ..core.srt_split import split_for_subtitle
from ..validators import load_and_validate


def _format_timestamp(seconds: float) -> str:
    if seconds < 0:
        seconds = 0.0
    millis = int(round(seconds * 1000))
    h, rem = divmod(millis, 3_600_000)
    m, rem = divmod(rem, 60_000)
    s, ms = divmod(rem, 1000)
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


def _estimate_duration(text: str, *, wps: float, min_seg: float) -> float:
    words = max(1, len(text.split()))
    return max(min_seg, words / max(wps, 0.1))


def _scene_duration(
    *,
    scene: dict[str, Any],
    scene_audios: dict[str, dict[str, Any]] | None,
    wps: float,
    min_seg: float,
) -> float:
    if scene_audios:
        info = scene_audios.get(scene["id"])
        if info and info.get("duration_seconds"):
            return float(info["duration_seconds"])
    hint = float(scene.get("duration_hint_seconds") or 0.0)
    if hint > 0:
        return hint
    return _estimate_duration(scene["narration"], wps=wps, min_seg=min_seg)


def build_srt(
    script_data: dict[str, Any],
    *,
    scene_audios: dict[str, dict[str, Any]] | None = None,
) -> str:
    cfg = load_app_config()["subtitle"]
    max_chars = int(cfg["max_chars_per_line"])
    tolerance = float(cfg.get("max_chars_tolerance", 1.25))
    min_seg = float(cfg["min_segment_seconds"])
    max_seg = float(cfg["max_segment_seconds"])
    wps = float(cfg["words_per_second_estimate"])
    scene_gap = float(cfg.get("scene_gap_seconds", 0.0))

    cursor = 0.0
    entries: list[tuple[float, float, str]] = []

    for scene_idx, scene in enumerate(script_data["scenes"]):
        text = scene["narration"].strip()
        if not text:
            continue

        chunks = split_for_subtitle(text, max_chars=max_chars, tolerance=tolerance) or [text]
        scene_duration = _scene_duration(
            scene=scene, scene_audios=scene_audios, wps=wps, min_seg=min_seg
        )

        total_chars = sum(len(c) for c in chunks) or 1
        per_chunk_durations: list[float] = []
        for c in chunks:
            d = scene_duration * (len(c) / total_chars)
            d = max(min_seg, min(max_seg, d))
            per_chunk_durations.append(d)

        scaled_total = sum(per_chunk_durations)
        if scaled_total > 0 and abs(scaled_total - scene_duration) > 0.01:
            factor = scene_duration / scaled_total
            per_chunk_durations = [
                max(min_seg, min(max_seg, d * factor)) for d in per_chunk_durations
            ]

        for chunk, d in zip(chunks, per_chunk_durations):
            start = cursor
            end = cursor + d
            entries.append((start, end, chunk))
            cursor = end

        if scene_idx + 1 < len(script_data["scenes"]):
            cursor += scene_gap

    return _entries_to_srt(entries)


def _entries_to_srt(entries: Iterable[tuple[float, float, str]]) -> str:
    lines: list[str] = []
    for idx, (start, end, text) in enumerate(entries, start=1):
        lines.append(str(idx))
        lines.append(f"{_format_timestamp(start)} --> {_format_timestamp(end)}")
        lines.append(text)
        lines.append("")
    return "\n".join(lines).rstrip() + "\n"


def write_srt(
    script_data: dict[str, Any],
    *,
    scene_audios: dict[str, dict[str, Any]] | None = None,
) -> Path:
    if scene_audios is None:
        out_dir = video_output_dir(script_data["video_id"]) / "scenes"
        if out_dir.exists():
            discovered: dict[str, dict[str, Any]] = {}
            for scene in script_data["scenes"]:
                for ext in ("wav", "mp3"):
                    p = out_dir / f"{scene['id']}.{ext}"
                    if p.exists():
                        d = probe_duration(p)
                        if d:
                            discovered[scene["id"]] = {"duration_seconds": d, "path": str(p)}
                        break
            if discovered:
                scene_audios = discovered

    srt = build_srt(script_data, scene_audios=scene_audios)
    out = video_output_dir(script_data["video_id"]) / "subtitles.srt"
    tmp = out.with_suffix(out.suffix + ".tmp")
    tmp.write_text(srt, encoding="utf-8")
    if out.exists():
        out.unlink()
    tmp.rename(out)
    return out


def _cli(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Build subtitles.srt from a script")
    parser.add_argument("script", type=Path)
    args = parser.parse_args(argv)
    data = load_and_validate(args.script)
    out = write_srt(data)
    print(f"SRT: {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(_cli())
