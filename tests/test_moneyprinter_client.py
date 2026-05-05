"""Tests for the MoneyPrinterTurbo HTTP client.

We mock the entire ``httpx.Client`` so no real network call happens.
The client class supports dependency injection of the underlying
``httpx`` client for exactly this reason.
"""
from __future__ import annotations

from pathlib import Path
from typing import Any
from unittest.mock import MagicMock, patch

import httpx
import pytest

from src.moneyprinter_client import (
    MoneyPrinterClient,
    MoneyPrinterError,
    TASK_STATE_COMPLETE,
    TASK_STATE_FAILED,
    TASK_STATE_PROCESSING,
)


def _fake_response(status_code: int, json_body: dict[str, Any] | None = None, *, text: str = "") -> MagicMock:
    r = MagicMock(spec=httpx.Response)
    r.status_code = status_code
    r.json = MagicMock(return_value=json_body if json_body is not None else {})
    r.text = text or (str(json_body) if json_body else "")
    return r


def test_submit_video_job_returns_task_id():
    http = MagicMock(spec=httpx.Client)
    http.request = MagicMock(return_value=_fake_response(200, {"data": {"task_id": "abc-123"}}))
    client = MoneyPrinterClient("http://x:8080", http_client=http)
    task_id = client.submit_video_job({"video_subject": "Test"})
    assert task_id == "abc-123"
    http.request.assert_called_once()
    args, kwargs = http.request.call_args
    assert args[0] == "POST"
    assert args[1].endswith("/api/v1/videos")
    assert kwargs["json"]["video_subject"] == "Test"


def test_submit_raises_on_connect_error():
    http = MagicMock(spec=httpx.Client)
    http.request = MagicMock(side_effect=httpx.ConnectError("refused"))
    client = MoneyPrinterClient("http://x:8080", http_client=http)
    with pytest.raises(MoneyPrinterError) as ei:
        client.submit_video_job({})
    assert ei.value.kind == "connection"
    assert "refused" in str(ei.value)


def test_submit_raises_on_http_error():
    http = MagicMock(spec=httpx.Client)
    http.request = MagicMock(return_value=_fake_response(500, text="boom"))
    client = MoneyPrinterClient("http://x:8080", http_client=http)
    with pytest.raises(MoneyPrinterError) as ei:
        client.submit_video_job({})
    assert ei.value.kind == "http_status"


def test_submit_raises_when_no_task_id():
    http = MagicMock(spec=httpx.Client)
    http.request = MagicMock(return_value=_fake_response(200, {"data": {}}))
    client = MoneyPrinterClient("http://x:8080", http_client=http)
    with pytest.raises(MoneyPrinterError) as ei:
        client.submit_video_job({})
    assert ei.value.kind == "submission"


def test_get_task_decodes_payload():
    http = MagicMock(spec=httpx.Client)
    http.request = MagicMock(return_value=_fake_response(200, {
        "data": {
            "state": TASK_STATE_PROCESSING,
            "progress": 42,
            "videos": ["http://x/final-1.mp4"],
            "combined_videos": ["http://x/combined-1.mp4"],
        }
    }))
    client = MoneyPrinterClient("http://x:8080", http_client=http)
    status = client.get_task("abc-123")
    assert status.task_id == "abc-123"
    assert status.state == TASK_STATE_PROCESSING
    assert status.progress == 42
    assert status.is_processing
    assert status.videos == ["http://x/final-1.mp4"]


def test_poll_until_done_returns_when_complete():
    states = [
        {"state": TASK_STATE_PROCESSING, "progress": 10, "videos": [], "combined_videos": []},
        {"state": TASK_STATE_PROCESSING, "progress": 60, "videos": [], "combined_videos": []},
        {"state": TASK_STATE_COMPLETE, "progress": 100, "videos": ["http://x/v.mp4"], "combined_videos": []},
    ]
    http = MagicMock(spec=httpx.Client)
    http.request = MagicMock(side_effect=[_fake_response(200, {"data": s}) for s in states])

    progress_log: list[int] = []
    with patch("src.moneyprinter_client.time.sleep"):  # don't actually sleep
        client = MoneyPrinterClient("http://x:8080", http_client=http)
        final = client.poll_until_done(
            "abc-123",
            max_wait_seconds=60,
            poll_interval=0.1,
            on_progress=lambda s: progress_log.append(s.progress),
        )
    assert final.is_complete
    assert progress_log == [10, 60, 100]


def test_poll_until_done_raises_on_task_failed():
    states = [{"state": TASK_STATE_FAILED, "progress": 50, "videos": [], "combined_videos": []}]
    http = MagicMock(spec=httpx.Client)
    http.request = MagicMock(side_effect=[_fake_response(200, {"data": s}) for s in states])
    with patch("src.moneyprinter_client.time.sleep"):
        client = MoneyPrinterClient("http://x:8080", http_client=http)
        with pytest.raises(MoneyPrinterError) as ei:
            client.poll_until_done("abc-123", max_wait_seconds=60, poll_interval=0.1)
    assert ei.value.kind == "task_failed"


def test_poll_until_done_raises_on_timeout():
    # Always processing — never completes.
    http = MagicMock(spec=httpx.Client)
    http.request = MagicMock(
        return_value=_fake_response(
            200, {"data": {"state": TASK_STATE_PROCESSING, "progress": 5,
                            "videos": [], "combined_videos": []}}
        )
    )
    fake_times = iter([0.0, 0.5, 1.5, 2.5, 3.5])
    with patch("src.moneyprinter_client.time.sleep"), \
         patch("src.moneyprinter_client.time.monotonic", side_effect=lambda: next(fake_times)):
        client = MoneyPrinterClient("http://x:8080", http_client=http)
        with pytest.raises(MoneyPrinterError) as ei:
            client.poll_until_done("abc-123", max_wait_seconds=1.0, poll_interval=0.1)
    assert ei.value.kind == "task_timeout"


def test_download_artifact_writes_file(tmp_path: Path):
    http = MagicMock(spec=httpx.Client)
    streamed_chunks = [b"chunk1", b"chunk2-end"]

    class _StreamCM:
        def __init__(self, code, chunks):
            self.status_code = code
            self._chunks = chunks
        def __enter__(self):
            return self
        def __exit__(self, *args):
            return False
        def iter_bytes(self, chunk_size: int = 0):
            for c in self._chunks:
                yield c

    http.stream = MagicMock(return_value=_StreamCM(200, streamed_chunks))
    client = MoneyPrinterClient("http://x:8080", http_client=http)
    dest = tmp_path / "video.mp4"
    out = client.download_artifact("/tasks/abc/final-1.mp4", dest)
    assert out == dest
    assert dest.read_bytes() == b"chunk1chunk2-end"


def test_download_artifact_handles_full_url(tmp_path: Path):
    http = MagicMock(spec=httpx.Client)

    class _OkStream:
        status_code = 200
        def __enter__(self): return self
        def __exit__(self, *a): return False
        def iter_bytes(self, chunk_size: int = 0): yield b"x"

    http.stream = MagicMock(return_value=_OkStream())
    client = MoneyPrinterClient("http://x:8080", http_client=http)
    dest = tmp_path / "video.mp4"
    client.download_artifact("https://elsewhere/foo.mp4", dest)
    args, _ = http.stream.call_args
    assert args[1] == "https://elsewhere/foo.mp4"
