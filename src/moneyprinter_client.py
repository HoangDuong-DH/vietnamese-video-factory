"""MoneyPrinterTurbo HTTP client.

Phase 2.0 — wraps the API at ``MONEYPRINTER_API_URL`` (default
``http://127.0.0.1:8080``) so the rest of the project can submit
render jobs without speaking HTTP directly.

API surface used:

  POST   /api/v1/videos              -> {"data": {"task_id": "..."}}
  GET    /api/v1/tasks/{task_id}     -> {"data": {"state": int, "progress": int,
                                                  "videos": [...], "combined_videos": [...]}}
  GET    /<artifact-url>             -> raw bytes (final mp4)

Task states (from MoneyPrinterTurbo ``app/models/const.py``):

  4   PROCESSING
  1   COMPLETE
  -1  FAILED
"""
from __future__ import annotations

import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable

import httpx


# Mirror of MoneyPrinterTurbo's TASK_STATE_* constants.
TASK_STATE_FAILED = -1
TASK_STATE_COMPLETE = 1
TASK_STATE_PROCESSING = 4


class MoneyPrinterError(Exception):
    """Base error for everything this client can fail with.

    ``kind`` is a short tag callers use for branching:
      connection      MoneyPrinterTurbo unreachable.
      http_status     non-2xx HTTP.
      bad_response    unexpected JSON shape.
      submission      server rejected the payload.
      task_failed     task reached state -1.
      task_timeout    polled past max_wait_seconds without completing.
      download        artifact download failed.
    """

    def __init__(self, kind: str, message: str, *, hint: str | None = None):
        super().__init__(message)
        self.kind = kind
        self.hint = hint or ""


@dataclass
class TaskStatus:
    task_id: str
    state: int  # one of TASK_STATE_*
    progress: int  # 0–100
    videos: list[str]
    combined_videos: list[str]
    raw: dict[str, Any]

    @property
    def is_processing(self) -> bool:
        return self.state == TASK_STATE_PROCESSING

    @property
    def is_complete(self) -> bool:
        return self.state == TASK_STATE_COMPLETE

    @property
    def is_failed(self) -> bool:
        return self.state == TASK_STATE_FAILED


@dataclass
class RenderArtifacts:
    """What ``render`` returned: where the mp4(s) ended up locally."""
    task_id: str
    final_videos: list[Path]
    combined_videos: list[Path]
    final_state: TaskStatus


class MoneyPrinterClient:
    """Thin HTTP client. One instance per base URL.

    The default ``http_client`` is an ``httpx.Client``. Tests inject a
    mocked client to avoid real network calls.
    """

    def __init__(
        self,
        base_url: str = "http://127.0.0.1:8080",
        *,
        timeout: float = 30.0,
        http_client: httpx.Client | None = None,
    ):
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout
        self._owns_client = http_client is None
        self._http = http_client or httpx.Client(timeout=timeout)

    # -- lifecycle -----------------------------------------------------------

    def close(self) -> None:
        if self._owns_client:
            self._http.close()

    def __enter__(self) -> "MoneyPrinterClient":
        return self

    def __exit__(self, *exc) -> None:
        self.close()

    # -- helpers -------------------------------------------------------------

    def _request_json(self, method: str, path: str, **kwargs: Any) -> dict[str, Any]:
        url = f"{self.base_url}{path}"
        try:
            resp = self._http.request(method, url, **kwargs)
        except httpx.ConnectError as e:
            raise MoneyPrinterError(
                "connection",
                f"Cannot reach MoneyPrinterTurbo at {self.base_url}: {e}",
                hint=f"Start MoneyPrinterTurbo (run webui.bat or `python main.py` in the MoneyPrinterTurbo repo). "
                     f"Or pass --moneyprinter-url <other-url>.",
            ) from e
        except httpx.TimeoutException as e:
            raise MoneyPrinterError(
                "connection",
                f"Timed out contacting {url}: {e}",
                hint="Bump --moneyprinter-timeout or check that the server isn't stuck.",
            ) from e

        if resp.status_code >= 400:
            raise MoneyPrinterError(
                "http_status",
                f"{method} {url} returned HTTP {resp.status_code}: {resp.text[:300]}",
                hint="Check the request body and the MoneyPrinterTurbo server logs.",
            )

        try:
            data = resp.json()
        except ValueError as e:
            raise MoneyPrinterError(
                "bad_response",
                f"Response from {url} was not JSON: {e}",
            ) from e
        return data

    # -- public API ----------------------------------------------------------

    def ping(self) -> bool:
        """Return True if the server's API responds. Best-effort, never raises."""
        try:
            self._http.get(f"{self.base_url}/docs", timeout=5.0)
            return True
        except Exception:  # noqa: BLE001
            return False

    def submit_video_job(self, payload: dict[str, Any]) -> str:
        """POST /api/v1/videos. Return the new task_id."""
        data = self._request_json("POST", "/api/v1/videos", json=payload)
        body = data.get("data") or {}
        task_id = body.get("task_id")
        if not task_id:
            raise MoneyPrinterError(
                "submission",
                f"Server accepted POST but returned no task_id. Body: {data}",
            )
        return task_id

    def get_task(self, task_id: str) -> TaskStatus:
        data = self._request_json("GET", f"/api/v1/tasks/{task_id}")
        body = data.get("data") or {}
        return TaskStatus(
            task_id=task_id,
            state=int(body.get("state", TASK_STATE_PROCESSING)),
            progress=int(body.get("progress", 0)),
            videos=list(body.get("videos") or []),
            combined_videos=list(body.get("combined_videos") or []),
            raw=body,
        )

    def poll_until_done(
        self,
        task_id: str,
        *,
        max_wait_seconds: float = 1800.0,
        poll_interval: float = 5.0,
        on_progress: Callable[[TaskStatus], None] | None = None,
    ) -> TaskStatus:
        """Block until the task completes / fails / times out."""
        deadline = time.monotonic() + max_wait_seconds
        last_seen: TaskStatus | None = None
        while True:
            status = self.get_task(task_id)
            if on_progress:
                on_progress(status)
            last_seen = status
            if status.is_complete:
                return status
            if status.is_failed:
                raise MoneyPrinterError(
                    "task_failed",
                    f"Task {task_id} failed (state={status.state}, progress={status.progress}).",
                    hint="Check MoneyPrinterTurbo server logs for the underlying error.",
                )
            if time.monotonic() >= deadline:
                raise MoneyPrinterError(
                    "task_timeout",
                    f"Task {task_id} did not finish in {max_wait_seconds:.0f}s "
                    f"(last state={status.state}, progress={status.progress}).",
                    hint="Bump --max-wait-seconds for longer renders.",
                )
            time.sleep(poll_interval)

    def download_artifact(self, url: str, dest: Path) -> Path:
        """Stream a remote artifact (mp4) to ``dest``. Atomic write."""
        # MoneyPrinterTurbo can return a fully-qualified URL or a relative path.
        if url.startswith("http://") or url.startswith("https://"):
            full_url = url
        else:
            full_url = f"{self.base_url}{url if url.startswith('/') else '/' + url}"

        dest.parent.mkdir(parents=True, exist_ok=True)
        tmp = dest.with_suffix(dest.suffix + ".tmp")
        try:
            with self._http.stream("GET", full_url, timeout=None) as resp:
                if resp.status_code >= 400:
                    raise MoneyPrinterError(
                        "download",
                        f"GET {full_url} returned HTTP {resp.status_code}",
                    )
                with tmp.open("wb") as f:
                    for chunk in resp.iter_bytes(chunk_size=64 * 1024):
                        if chunk:
                            f.write(chunk)
        except (httpx.ConnectError, httpx.TimeoutException) as e:
            tmp.unlink(missing_ok=True)
            raise MoneyPrinterError(
                "download",
                f"Failed to download {full_url}: {e}",
            ) from e

        if dest.exists():
            dest.unlink()
        tmp.rename(dest)
        return dest


__all__ = [
    "MoneyPrinterClient",
    "MoneyPrinterError",
    "RenderArtifacts",
    "TaskStatus",
    "TASK_STATE_COMPLETE",
    "TASK_STATE_FAILED",
    "TASK_STATE_PROCESSING",
]
