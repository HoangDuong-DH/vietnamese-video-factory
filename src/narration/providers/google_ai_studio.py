"""Google AI Studio (Gemini TTS) provider plugin."""
from __future__ import annotations

import os
from io import BytesIO
import wave
from typing import Any

from .base import TTSError, TTSProvider, TTSResult


class GoogleAIStudioProvider(TTSProvider):
    id = "google_ai_studio"

    def preflight(self) -> None:
        super().preflight()
        try:
            import google.genai  # noqa: F401
        except ImportError as e:
            raise TTSError(
                "model_unavailable",
                "google-genai package is not installed.",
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
        api_key_env = self.config.get("api_key_env") or "GOOGLE_API_KEY"
        api_key = os.environ.get(api_key_env)
        if not api_key:
            raise TTSError(
                "invalid_api_key",
                f"Environment variable {api_key_env} is not set.",
                hint=f"Add {api_key_env}=... to .env or your shell, then rerun.",
            )

        from google import genai
        from google.genai import types

        prompt = self.render_prompt(model_config=model_config, profile=profile, text=text)
        voice_name = profile["voice_name"]
        model_id = model_config["id"]

        try:
            client = genai.Client(api_key=api_key)
            response = client.models.generate_content(
                model=model_id,
                contents=prompt,
                config=types.GenerateContentConfig(
                    response_modalities=["AUDIO"],
                    speech_config=types.SpeechConfig(
                        voice_config=types.VoiceConfig(
                            prebuilt_voice_config=types.PrebuiltVoiceConfig(
                                voice_name=voice_name,
                            )
                        )
                    ),
                ),
            )
        except Exception as e:  # noqa: BLE001
            raise TTSError(
                _classify(e),
                f"Google TTS request failed: {e}",
                hint="Check GOOGLE_API_KEY, model id, and voice name.",
            ) from e

        # Pull inline audio bytes out of the response.
        audio_bytes: bytes | None = None
        mime: str | None = None
        try:
            for cand in getattr(response, "candidates", []) or []:
                content = getattr(cand, "content", None)
                if not content:
                    continue
                for part in getattr(content, "parts", []) or []:
                    inline = getattr(part, "inline_data", None)
                    if inline and getattr(inline, "data", None):
                        audio_bytes = inline.data
                        mime = getattr(inline, "mime_type", None)
                        break
                if audio_bytes:
                    break
        except Exception as e:  # noqa: BLE001
            raise TTSError(
                "invalid_response",
                f"Could not extract audio from Google response. Underlying error: {e}",
                hint=f"Inspect response from model {model_id}; SDK may have changed.",
            ) from e

        if not audio_bytes:
            raise TTSError(
                "empty_audio",
                f"Google response had no audio (model={model_id}, voice={voice_name}).",
                hint="Try a different voice or model in config/providers.json.",
            )

        # Audio params come from the model config. MIME from the response is
        # used as a sanity check / fallback.
        audio_cfg = model_config.get("audio") or {}
        sr_default = int(audio_cfg.get("sample_rate", 24000))
        ch_default = int(audio_cfg.get("channels", 1))
        sw_default = int(audio_cfg.get("sample_width_bytes", 2))

        sr, sw = _parse_audio_mime(mime, sr_default, sw_default)
        ch = ch_default

        if mime and "wav" in mime.lower():
            wav_bytes = audio_bytes
        else:
            wav_bytes = _pcm_to_wav(audio_bytes, sample_rate=sr, channels=ch, sample_width=sw)

        # Compute duration from the bytes we just wrote.
        duration = _wav_duration(wav_bytes)

        return TTSResult(
            audio_bytes=wav_bytes,
            extension="wav",
            sample_rate=sr,
            channels=ch,
            sample_width_bytes=sw,
            duration_seconds=duration,
        )


# ---------- helpers ----------


def _classify(exc: Exception) -> str:
    msg = str(exc).lower()
    if any(s in msg for s in ("api key", "api_key", "permission_denied", "401", "unauthorized")):
        return "invalid_api_key"
    if any(s in msg for s in ("quota", "resource_exhausted")):
        return "quota_exceeded"
    if any(s in msg for s in ("rate limit", "rate_limit", "429", "too many requests")):
        return "rate_limit"
    if "timeout" in msg or "timed out" in msg:
        return "timeout"
    if any(s in msg for s in ("not found", "unavailable", "404", "503")):
        return "model_unavailable"
    return "invalid_response"


def _parse_audio_mime(mime: str | None, sr_default: int, sw_default: int) -> tuple[int, int]:
    sr, sw = sr_default, sw_default
    if not mime:
        return sr, sw
    parts = [p.strip().lower() for p in mime.split(";")]
    head = parts[0]
    if head.startswith("audio/l"):
        try:
            bits = int(head.split("audio/l")[1])
            sw = max(1, bits // 8)
        except ValueError:
            pass
    for kv in parts[1:]:
        if kv.startswith("rate="):
            try:
                sr = int(kv.split("=", 1)[1])
            except ValueError:
                pass
    return sr, sw


def _pcm_to_wav(pcm_bytes: bytes, *, sample_rate: int, channels: int, sample_width: int) -> bytes:
    buf = BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(channels)
        w.setsampwidth(sample_width)
        w.setframerate(sample_rate)
        w.writeframes(pcm_bytes)
    return buf.getvalue()


def _wav_duration(wav_bytes: bytes) -> float | None:
    try:
        with wave.open(BytesIO(wav_bytes), "rb") as w:
            frames = w.getnframes()
            rate = w.getframerate()
            return frames / rate if rate else None
    except (wave.Error, EOFError):
        return None
