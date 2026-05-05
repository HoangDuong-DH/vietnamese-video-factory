"""High-level TTS step.

Renders one audio per scene via ``provider_manager``, then optionally
concatenates them into a single ``narration.<ext>`` for downstream
video editors that want one continuous track.
"""
from __future__ import annotations

import argparse
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable

from ..core.audio import concat_raw_bytes, concat_wavs
from ..core.paths import load_app_config, video_output_dir, video_scenes_dir
from ..validators import load_and_validate
from . import provider_manager


@dataclass
class TTSReport:
    scenes: list[provider_manager.SceneAudio]
    narration_path: Path | None
    narration_extension: str | None
    narration_duration_seconds: float | None
    concat_skipped_reason: str | None = None
    error: dict[str, Any] | None = None
    metadata: dict[str, Any] = field(default_factory=dict)


def generate_tts_for_script(
    script_data: dict[str, Any],
    *,
    use_cache: bool = True,
    force_tts: bool = False,
    profile_override: str | None = None,
    on_progress: Callable[[int, provider_manager.SceneAudio], None] | None = None,
    on_attempt: Callable[[dict[str, Any]], None] | None = None,
) -> TTSReport:
    out_dir = video_output_dir(script_data["video_id"])
    scenes_dir = video_scenes_dir(script_data["video_id"])

    scenes = provider_manager.generate_tts_for_scenes(
        script_data=script_data,
        output_dir=scenes_dir,
        use_cache=use_cache,
        force_tts=force_tts,
        profile_override=profile_override,
        on_progress=on_progress,
        on_attempt=on_attempt,
    )

    failed = next((s for s in scenes if s.error), None)
    if failed:
        return TTSReport(
            scenes=scenes,
            narration_path=None,
            narration_extension=None,
            narration_duration_seconds=None,
            error={"scene_id": failed.scene_id, **failed.error},
        )

    app_cfg = load_app_config()
    rendering_cfg = app_cfg.get("rendering", {})
    do_concat = bool(rendering_cfg.get("concatenate_to_narration", True))

    narration_path: Path | None = None
    narration_ext: str | None = None
    narration_duration: float | None = None
    skip_reason: str | None = None

    if do_concat and scenes:
        exts = {s.extension for s in scenes if s.extension}
        if len(exts) != 1:
            skip_reason = f"mixed audio formats across scenes: {sorted(exts)}"
        else:
            ext = next(iter(exts))
            inputs = [s.audio_path for s in scenes if s.audio_path]
            target = out_dir / f"narration.{ext}"
            try:
                if ext == "wav":
                    concat_wavs(inputs, target)
                else:
                    concat_raw_bytes(inputs, target)
                narration_path = target
                narration_ext = ext
                narration_duration = sum((s.duration_seconds or 0.0) for s in scenes) or None
            except ValueError as e:
                skip_reason = f"concat failed: {e}"

    return TTSReport(
        scenes=scenes,
        narration_path=narration_path,
        narration_extension=narration_ext,
        narration_duration_seconds=narration_duration,
        concat_skipped_reason=skip_reason,
    )


def _cli(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Generate per-scene TTS for a script")
    parser.add_argument("script", type=Path)
    parser.add_argument("--no-cache", action="store_true")
    parser.add_argument("--force-tts", action="store_true")
    parser.add_argument("--tts-profile", default=None)
    args = parser.parse_args(argv)

    script = load_and_validate(args.script)
    report = generate_tts_for_script(
        script,
        use_cache=not args.no_cache,
        force_tts=args.force_tts,
        profile_override=args.tts_profile,
    )
    if report.error:
        print(f"FAILED on scene {report.error.get('scene_id')}: "
              f"{report.error['kind']}: {report.error['message']}")
        if report.error.get("hint"):
            print(f"hint: {report.error['hint']}")
        return 1
    for s in report.scenes:
        flag = "cache" if s.cache_hit else "fresh"
        dur = f"{s.duration_seconds:.2f}s" if s.duration_seconds else "?"
        print(f"  {s.scene_id}: {flag} {dur} -> {s.audio_path}")
    if report.narration_path:
        print(f"narration: {report.narration_path}  ({report.narration_duration_seconds:.2f}s)")
    elif report.concat_skipped_reason:
        print(f"narration concat skipped: {report.concat_skipped_reason}")
    return 0


if __name__ == "__main__":
    raise SystemExit(_cli())
