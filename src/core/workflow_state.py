"""Workflow state tracker.

Records every step the pipeline executes for a given video into
``outputs/{video_id}/latest/workflow_state.json``. The Streamlit UI and
the CLI both read this file to display progress.
"""
from __future__ import annotations

from datetime import datetime
from pathlib import Path
from typing import Any

from .paths import save_json, video_output_dir


def _now() -> str:
    return datetime.now().isoformat(timespec="seconds")


class WorkflowState:
    def __init__(self, video_id: str):
        self.video_id = video_id
        self.path: Path = video_output_dir(video_id) / "workflow_state.json"
        self.data: dict[str, Any] = {
            "video_id": video_id,
            "status": "running",
            "started_at": _now(),
            "ended_at": None,
            "steps": [],
            "outputs": {},
        }
        self._save()

    def _save(self) -> None:
        save_json(self.path, self.data)

    def start_step(self, name: str, **extra: Any) -> dict[str, Any]:
        step = {
            "name": name,
            "status": "running",
            "started_at": _now(),
            "ended_at": None,
            "message": "",
        }
        step.update(extra)
        self.data["steps"].append(step)
        self._save()
        return step

    def finish_step(
        self,
        step: dict[str, Any],
        *,
        status: str = "success",
        message: str = "",
        **extra: Any,
    ) -> None:
        step["status"] = status
        step["ended_at"] = _now()
        if message:
            step["message"] = message
        step.update(extra)
        self._save()

    def add_output(self, key: str, value: str) -> None:
        self.data["outputs"][key] = value
        self._save()

    def finish(self, status: str = "completed") -> None:
        self.data["status"] = status
        self.data["ended_at"] = _now()
        self._save()

    def fail(self, message: str) -> None:
        self.data["status"] = "failed"
        self.data["ended_at"] = _now()
        self.data["error"] = message
        self._save()
