"""Microsoft Edge TTS provider plugin.

Edge TTS is keyless and free. Useful as a fallback when Google quota is
exhausted, or as primary for cost-free dev iteration.

We collect ``WordBoundary`` events during streaming and store them in
``TTSResult.word_boundaries`` so future SRT logic can use them for
word-precise timing.
"""
from __future__ import annotations

import asyncio
import threading
from io import BytesIO
from typing import Any

from .base import TTSError, TTSProvider, TTSResult


class EdgeTTSProvider(TTSProvider):
    id = "edge_tts"

    def preflight(self) -> None:
        super().preflight()
        try:
            import edge_tts  # noqa: F401
        except ImportError as e:
            raise TTSError(
                "model_unavailable",
                "edge-tts package is not installed.",
                hint="pip install -r requirements.txt",
            ) from e

    def generate(
        self,
        *,
        model_config: dict[str, Any],
        profile: dict[str, Any],
        text: str,
        language: str,
    ) -> TTSResult:
        try:
            import edge_tts
        except ImportError as e:
            raise TTSError(
                "model_unavailable",
                "edge-tts package is not installed.",
                hint="pip install -r requirements.txt",
            ) from e

        voice_name = profile["voice_name"]
        prompt_text = self.render_prompt(model_config=model_config, profile=profile, text=text)

        async def _stream() -> tuple[bytes, list[dict[str, Any]], float | None]:
            communicate = edge_tts.Communicate(prompt_text, voice=voice_name)
            buf = BytesIO()
            boundaries: list[dict[str, Any]] = []
            last_end_offset = 0
            async for chunk in communicate.stream():
                t = chunk.get("type")
                if t == "audio":
                    buf.write(chunk["data"])
                elif t == "WordBoundary":
                    offset = int(chunk.get("offset", 0))
                    duration = int(chunk.get("duration", 0))
                    boundaries.append(
                        {
                            "type": "word",
                            "text": chunk.get("text", ""),
                            "offset_ns100": offset,
                            "duration_ns100": duration,
                        }
                    )
                    last_end_offset = max(last_end_offset, offset + duration)
                elif t == "SentenceBoundary":
                    offset = int(chunk.get("offset", 0))
                    duration = int(chunk.get("duration", 0))
                    boundaries.append(
                        {
                            "type": "sentence",
                            "text": chunk.get("text", ""),
                            "offset_ns100": offset,
                            "duration_ns100": duration,
                        }
                    )
                    last_end_offset = max(last_end_offset, offset + duration)
            duration_seconds = (last_end_offset / 1e7) if last_end_offset else None
            return buf.getvalue(), boundaries, duration_seconds

        try:
            audio_bytes, boundaries, duration = _run_async(_stream())
        except TTSError:
            raise
        except Exception as e:  # noqa: BLE001
            raise TTSError(
                _classify(e),
                f"Edge TTS request failed: {e}",
                hint="Check the voice name and your internet connection.",
            ) from e

        if not audio_bytes:
            raise TTSError(
                "empty_audio",
                "Edge TTS returned no audio bytes.",
                hint="Try a different voice in config/providers.json.",
            )

        audio_cfg = model_config.get("audio") or {}
        sr = int(audio_cfg.get("sample_rate", 24000))
        ch = int(audio_cfg.get("channels", 1))

        return TTSResult(
            audio_bytes=audio_bytes,
            extension="mp3",
            sample_rate=sr,
            channels=ch,
            sample_width_bytes=None,
            word_boundaries=boundaries,
            duration_seconds=duration,
        )


def _classify(exc: Exception) -> str:
    msg = str(exc).lower()
    if "timeout" in msg or "timed out" in msg:
        return "timeout"
    if any(s in msg for s in ("not found", "unavailable", "404", "503", "no audio")):
        return "model_unavailable"
    return "invalid_response"


def _run_async(coro):
    """Run an async coroutine from sync code, even when a loop is already running.

    Streamlit and Jupyter both run their own event loops. ``asyncio.run`` raises
    in that case, so we fall back to running the coroutine on a fresh loop in
    a worker thread.
    """
    try:
        return asyncio.run(coro)
    except RuntimeError:
        result: dict[str, Any] = {}
        error: dict[str, BaseException] = {}

        def _runner():
            loop = asyncio.new_event_loop()
            try:
                result["v"] = loop.run_until_complete(coro)
            except BaseException as e:  # noqa: BLE001
                error["e"] = e
            finally:
                loop.close()

        t = threading.Thread(target=_runner, daemon=True)
        t.start()
        t.join()
        if "e" in error:
            raise error["e"]
        return result["v"]
