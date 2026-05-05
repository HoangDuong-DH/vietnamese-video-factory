"""End-to-end narration pipeline.

Stages:
  1. validate_script   → outputs/{vid}/latest/script.normalized.json
  2. extract_narration → outputs/{vid}/latest/narration.txt
  3. generate_tts      → outputs/{vid}/latest/scenes/<id>.<ext>
                         + concatenated outputs/{vid}/latest/narration.<ext>
  4. make_srt          → outputs/{vid}/latest/subtitles.srt  (real durations)
  5. metadata          → outputs/{vid}/latest/metadata.json
  6. cost_report       → outputs/{vid}/latest/cost_report.json
  7. payload export    → outputs/{vid}/latest/exports/moneyprinter/
"""
from __future__ import annotations

import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from ..core.cost_tracker import write_cost_report
from ..core.paths import (
    load_providers,
    save_json,
    video_output_dir,
)
from ..core.workflow_state import WorkflowState
from ..exporters import moneyprinter as mp_exporter
from ..validators import (
    ScriptValidationError,
    load_and_validate,
    write_normalized,
)
from . import provider_manager, review
from .extract import build_narration_text, write_narration
from .srt import write_srt
from .tts import generate_tts_for_script


ONLY_CHOICES = ("validate", "narration", "srt", "tts", "all")


@dataclass
class RunOptions:
    review: bool = False
    yes: bool = False
    use_cache: bool = True
    force_tts: bool = False
    profile_override: str | None = None
    skip_tts: bool = False
    only: str = "all"
    write_exports: bool = True


def run_pipeline(script_path: Path, opts: RunOptions) -> int:
    """Run the pipeline. Returns a CLI-style exit code (0 = success)."""
    use_cache = opts.use_cache
    if opts.force_tts:
        use_cache = False

    # 1. validate
    try:
        script = load_and_validate(script_path)
    except ScriptValidationError as e:
        print(f"INVALID SCRIPT: {e}", file=sys.stderr)
        return 2

    state = WorkflowState(script["video_id"])
    step = state.start_step("validate_script")
    norm = write_normalized(script)
    state.add_output("script_normalized", str(norm))
    state.finish_step(step, message="Script valid")

    if opts.only == "validate":
        state.finish("completed")
        print(f"OK: {script['video_id']} validated. {norm}")
        return 0

    # 2. narration text
    narration_path: Path | None = None
    if opts.only in ("all", "narration", "srt", "tts"):
        step = state.start_step("extract_narration")
        narration_path = write_narration(script)
        state.add_output("narration_text", str(narration_path))
        state.finish_step(step, message="Narration text saved")

    if opts.only == "narration":
        state.finish("completed")
        print(f"Narration: {narration_path}")
        return 0

    # ---- review checkpoint #1 ----
    if opts.review and not opts.yes:
        review.show_script_summary(script)
        if not review.confirm("Proceed with the rest of the pipeline?", assume_yes=False):
            state.finish("aborted_by_user")
            print("Aborted by user.")
            return 0

    # 3. tts (per-scene)
    tts_report = None
    skipped = bool(opts.skip_tts) or opts.only == "srt"

    if not skipped:
        try:
            plan = provider_manager.preview_plan(
                script_data=script, profile_override=opts.profile_override
            )
        except provider_manager.TTSError as e:
            state.fail(f"profile resolution failed: {e}")
            print(f"ERROR: {e}", file=sys.stderr)
            if e.hint:
                print(f"hint: {e.hint}", file=sys.stderr)
            return 3

        if opts.review and not opts.yes:
            review.show_tts_plan(
                plan_profile_name=plan.profile_name,
                plan_provider=plan.provider,
                plan_model=plan.model,
                plan_voice=plan.voice_name,
                total_chars=plan.total_chars,
                cache_hits=plan.cache_hit_count,
                misses=plan.miss_count,
                per_scene=plan.per_scene,
            )
            prompt = (
                f"Proceed with TTS ({plan.miss_count} fresh API calls, "
                f"{plan.cache_hit_count} cache reuse)?"
                if plan.miss_count
                else "All scenes are cache hits — proceed (no API calls)?"
            )
            if not review.confirm(prompt, default_yes=False, assume_yes=opts.yes):
                state.finish("aborted_by_user")
                print("Aborted by user before TTS.")
                return 0

        step = state.start_step("generate_tts")

        scenes_done: list[str] = []

        def _on_progress(idx: int, scene_audio):
            if scene_audio.error:
                print(f"  scene {scene_audio.scene_id}: FAILED ({scene_audio.error['kind']})")
            else:
                tag = "cache" if scene_audio.cache_hit else "fresh"
                dur = (
                    f"{scene_audio.duration_seconds:.2f}s"
                    if scene_audio.duration_seconds
                    else "?"
                )
                print(f"  scene {scene_audio.scene_id}: {tag} {dur}")
                scenes_done.append(scene_audio.scene_id)
            step["scenes_done"] = scenes_done
            state._save()  # type: ignore[attr-defined]

        tts_report = generate_tts_for_script(
            script,
            use_cache=use_cache,
            force_tts=opts.force_tts,
            profile_override=opts.profile_override,
            on_progress=_on_progress,
        )

        if tts_report.error:
            err = tts_report.error
            state.finish_step(
                step,
                status="failed",
                message=f"{err['kind']}: {err['message']} (scene={err.get('scene_id')})",
            )
            state.fail(err["message"])
            _write_metadata(state=state, script=script, tts_report=tts_report, skipped_tts=False)
            print(
                f"TTS FAILED on scene {err.get('scene_id')}: {err['kind']}: {err['message']}",
                file=sys.stderr,
            )
            if err.get("hint"):
                print(f"hint: {err['hint']}", file=sys.stderr)
            return 4

        if tts_report.narration_path:
            state.add_output("narration_audio", str(tts_report.narration_path))
        for s in tts_report.scenes:
            if s.audio_path:
                state.add_output(f"scene_{s.scene_id}", str(s.audio_path))
        state.finish_step(
            step,
            status="success",
            message=f"TTS rendered for {len(tts_report.scenes)} scene(s)",
            cache_hits=sum(1 for s in tts_report.scenes if s.cache_hit),
            concat_skipped=tts_report.concat_skipped_reason,
        )

    # 4. SRT
    srt_path: Path | None = None
    if opts.only in ("all", "srt", "tts"):
        step = state.start_step("make_srt")
        scene_audios_map = None
        if tts_report and tts_report.scenes:
            scene_audios_map = {
                s.scene_id: {
                    "duration_seconds": s.duration_seconds,
                    "path": str(s.audio_path) if s.audio_path else None,
                }
                for s in tts_report.scenes
            }
        srt_path = write_srt(script, scene_audios=scene_audios_map)
        state.add_output("subtitles", str(srt_path))
        state.finish_step(
            step,
            message=(
                "SRT generated against real audio durations"
                if scene_audios_map else "SRT generated from duration hints / estimates"
            ),
        )

    if opts.only == "srt":
        state.finish("completed")
        print(f"SRT: {srt_path}")
        return 0

    # 5. metadata + cost
    step = state.start_step("write_metadata")
    meta_path = _write_metadata(state=state, script=script, tts_report=tts_report, skipped_tts=skipped)
    state.add_output("metadata", str(meta_path))
    state.finish_step(step, message="Metadata written")

    if not skipped and tts_report:
        step = state.start_step("write_cost_report")
        cost_path = write_cost_report(
            script["video_id"],
            scenes=tts_report.scenes,
            providers_doc=load_providers(),
        )
        state.add_output("cost_report", str(cost_path))
        state.finish_step(step, message="Cost report written")

    # 7. exports placeholder (Phase 1 only writes a manifest; Phase 2 will
    #    fill the full MoneyPrinterTurbo payload in payload_builder.py).
    if opts.write_exports:
        step = state.start_step("export_moneyprinter")
        export_dir = mp_exporter.write_placeholder(
            script_data=script,
            tts_report=tts_report,
            srt_path=srt_path,
            narration_text_path=narration_path,
        )
        state.add_output("export_moneyprinter", str(export_dir))
        state.finish_step(step, message="MoneyPrinter export bundle written (placeholder)")

    state.finish("completed")
    print("\nPipeline completed:")
    for k, v in state.data["outputs"].items():
        print(f"  {k}: {v}")
    return 0


def _write_metadata(
    *,
    state: WorkflowState,
    script: dict[str, Any],
    tts_report,
    skipped_tts: bool,
) -> Path:
    out = video_output_dir(script["video_id"]) / "metadata.json"
    payload: dict[str, Any] = {
        "video_id": script["video_id"],
        "title": script["title"],
        "language": script.get("language"),
        "tts_profile": script.get("tts_profile"),
        "scenes": script["scenes"],
        "tts": None,
        "outputs": dict(state.data.get("outputs", {})),
    }
    if not skipped_tts and tts_report:
        payload["tts"] = {
            "narration_path": str(tts_report.narration_path) if tts_report.narration_path else None,
            "narration_extension": tts_report.narration_extension,
            "narration_duration_seconds": tts_report.narration_duration_seconds,
            "concat_skipped_reason": tts_report.concat_skipped_reason,
            "scenes": [
                {
                    "scene_id": s.scene_id,
                    "audio_path": str(s.audio_path) if s.audio_path else None,
                    "extension": s.extension,
                    "duration_seconds": s.duration_seconds,
                    "provider": s.provider,
                    "profile": s.profile,
                    "model": s.model,
                    "voice_name": s.voice_name,
                    "voice_style": s.voice_style,
                    "cache_hit": s.cache_hit,
                    "cache_key": s.cache_key,
                    "estimated_cost_level": s.estimated_cost_level,
                    "attempts": s.attempts,
                    "error": s.error,
                }
                for s in tts_report.scenes
            ],
            "error": tts_report.error,
        }
    save_json(out, payload)
    return out
