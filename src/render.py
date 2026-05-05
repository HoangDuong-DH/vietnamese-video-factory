"""Phase 2 — render orchestrator.

Takes a Phase 1 bundle (``outputs/{video_id}/latest/``) plus a
configured MoneyPrinter client, builds the request body, submits the
job, polls until done, and downloads the rendered mp4(s) into the same
bundle directory.

This file does NOT do HTTP itself — that's ``moneyprinter_client``.
This file does NOT build the request body — that's ``payload_builder``.
It just composes the two and updates workflow state along the way.
"""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable

from .core.paths import save_json, video_exports_dir, video_output_dir
from .core.workflow_state import WorkflowState
from .moneyprinter_client import (
    MoneyPrinterClient,
    MoneyPrinterError,
    RenderArtifacts,
    TaskStatus,
)
from .payload_builder import build_task_video_request


@dataclass
class RenderOptions:
    base_url: str = "http://127.0.0.1:8080"
    timeout_seconds: float = 30.0
    max_wait_seconds: float = 1800.0
    poll_interval_seconds: float = 5.0
    video_aspect: str | None = None         # "9:16" / "16:9" / "1:1"
    video_source: str | None = None         # "pexels" / "pixabay" / "local"
    video_terms: list[str] | None = None    # override script-derived terms
    video_clip_duration: int | None = None
    video_count: int | None = None
    bgm_type: str | None = None
    bgm_file: str | None = None
    bgm_volume: float | None = None
    extra_overrides: dict[str, Any] = field(default_factory=dict)
    dry_run: bool = False


@dataclass
class RenderResult:
    ok: bool
    payload: dict[str, Any]
    task_id: str | None
    final_state: TaskStatus | None
    final_videos: list[Path]
    combined_videos: list[Path]
    artifacts_dir: Path
    error: dict[str, Any] | None = None


def _build_overrides(opts: RenderOptions) -> dict[str, Any]:
    overrides: dict[str, Any] = {
        "video_aspect": opts.video_aspect,
        "video_source": opts.video_source,
        "video_terms": opts.video_terms,
        "video_clip_duration": opts.video_clip_duration,
        "video_count": opts.video_count,
        "bgm_type": opts.bgm_type,
        "bgm_file": opts.bgm_file,
        "bgm_volume": opts.bgm_volume,
    }
    # extra_overrides win over the named flags so power users can pin
    # anything VideoParams supports without us adding flags for it.
    overrides.update(opts.extra_overrides or {})
    return {k: v for k, v in overrides.items() if v is not None}


def render_video(
    *,
    script_data: dict[str, Any],
    narration_audio_path: Path | str,
    opts: RenderOptions,
    state: WorkflowState | None = None,
    on_progress: Callable[[TaskStatus], None] | None = None,
    client: MoneyPrinterClient | None = None,
) -> RenderResult:
    """Render one video. Caller may pass an existing ``WorkflowState``
    so the render steps land in the same workflow_state.json the
    Phase 1 pipeline wrote."""
    video_id = script_data["video_id"]
    artifacts_dir = video_exports_dir(video_id, "moneyprinter")

    state = state or WorkflowState(video_id)
    step = state.start_step("build_render_payload")
    try:
        payload = build_task_video_request(
            script_data=script_data,
            narration_audio_path=narration_audio_path,
            overrides=_build_overrides(opts),
        )
    except ValueError as e:
        state.finish_step(step, status="failed", message=str(e))
        return RenderResult(
            ok=False,
            payload={},
            task_id=None,
            final_state=None,
            final_videos=[],
            combined_videos=[],
            artifacts_dir=artifacts_dir,
            error={"kind": "missing_required_field", "message": str(e)},
        )

    # Always persist the body we'd send, even on dry-run / failure.
    save_json(artifacts_dir / "task_video_request.json", payload)
    state.add_output("render_payload", str(artifacts_dir / "task_video_request.json"))
    state.finish_step(step, message="Render payload built")

    if opts.dry_run:
        state.start_step("render_dry_run")
        state.finish_step(
            state.data["steps"][-1],
            message="Dry run — payload built, no submission to MoneyPrinterTurbo",
        )
        return RenderResult(
            ok=True,
            payload=payload,
            task_id=None,
            final_state=None,
            final_videos=[],
            combined_videos=[],
            artifacts_dir=artifacts_dir,
        )

    # ---- submit ----
    owns_client = client is None
    if client is None:
        client = MoneyPrinterClient(base_url=opts.base_url, timeout=opts.timeout_seconds)

    try:
        step = state.start_step("submit_render", base_url=opts.base_url)
        try:
            task_id = client.submit_video_job(payload)
        except MoneyPrinterError as e:
            state.finish_step(step, status="failed", message=f"{e.kind}: {e}")
            return RenderResult(
                ok=False,
                payload=payload,
                task_id=None,
                final_state=None,
                final_videos=[],
                combined_videos=[],
                artifacts_dir=artifacts_dir,
                error={"kind": e.kind, "message": str(e), "hint": e.hint},
            )
        state.finish_step(step, message=f"Submitted; task_id={task_id}", task_id=task_id)
        save_json(artifacts_dir / "task_id.json", {"task_id": task_id, "base_url": opts.base_url})

        # ---- poll ----
        step = state.start_step("render_poll", task_id=task_id)

        def _capture(s: TaskStatus) -> None:
            step["last_state"] = s.state
            step["last_progress"] = s.progress
            state._save()  # type: ignore[attr-defined]
            if on_progress:
                on_progress(s)

        try:
            final = client.poll_until_done(
                task_id,
                max_wait_seconds=opts.max_wait_seconds,
                poll_interval=opts.poll_interval_seconds,
                on_progress=_capture,
            )
        except MoneyPrinterError as e:
            state.finish_step(step, status="failed", message=f"{e.kind}: {e}")
            return RenderResult(
                ok=False,
                payload=payload,
                task_id=task_id,
                final_state=None,
                final_videos=[],
                combined_videos=[],
                artifacts_dir=artifacts_dir,
                error={"kind": e.kind, "message": str(e), "hint": e.hint},
            )
        state.finish_step(
            step,
            message=f"Task complete (state={final.state}, progress={final.progress}%)",
        )

        # ---- download ----
        step = state.start_step("download_videos", task_id=task_id)
        bundle_dir = video_output_dir(video_id)
        final_videos: list[Path] = []
        combined_videos: list[Path] = []
        try:
            for i, url in enumerate(final.videos, start=1):
                dest = bundle_dir / (f"video.mp4" if len(final.videos) == 1 else f"video-{i}.mp4")
                final_videos.append(client.download_artifact(url, dest))
            for i, url in enumerate(final.combined_videos, start=1):
                dest = bundle_dir / f"video.combined-{i}.mp4"
                combined_videos.append(client.download_artifact(url, dest))
        except MoneyPrinterError as e:
            state.finish_step(step, status="failed", message=f"{e.kind}: {e}")
            return RenderResult(
                ok=False,
                payload=payload,
                task_id=task_id,
                final_state=final,
                final_videos=final_videos,
                combined_videos=combined_videos,
                artifacts_dir=artifacts_dir,
                error={"kind": e.kind, "message": str(e), "hint": e.hint},
            )

        for p in final_videos + combined_videos:
            state.add_output(f"video_{p.name}", str(p))
        state.finish_step(
            step,
            message=f"Downloaded {len(final_videos)} final + {len(combined_videos)} combined",
        )

        # Update the manifest so it reflects the rendered state.
        save_json(
            artifacts_dir / "manifest.json",
            {
                "video_id": video_id,
                "phase": 2,
                "status": "rendered",
                "task_id": task_id,
                "base_url": opts.base_url,
                "final_videos": [str(p) for p in final_videos],
                "combined_videos": [str(p) for p in combined_videos],
                "final_state": final.state,
                "final_progress": final.progress,
            },
        )

        return RenderResult(
            ok=True,
            payload=payload,
            task_id=task_id,
            final_state=final,
            final_videos=final_videos,
            combined_videos=combined_videos,
            artifacts_dir=artifacts_dir,
        )
    finally:
        if owns_client:
            client.close()


__all__ = ["RenderOptions", "RenderResult", "render_video"]
