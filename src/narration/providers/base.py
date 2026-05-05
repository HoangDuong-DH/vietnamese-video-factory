"""TTS provider interface.

A provider is a Python class that knows how to turn (model_config,
profile, text) into audio bytes. Providers self-register by inheriting
from ``TTSProvider`` and being imported (or auto-discovered).

The ``id`` class attribute MUST match the key under
``tts_providers`` in ``config/providers.json``.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


class TTSError(Exception):
    """All provider errors raise this. ``kind`` drives fallback decisions.

    Stable kinds — see config/fallback_rules.json:
      Retryable:    quota_exceeded, rate_limit, timeout, model_unavailable,
                    empty_audio, invalid_response
      Non-retryable:invalid_api_key, invalid_script, missing_required_field

    ``hint`` is a short actionable message for humans (shown in CLI/UI).
    """

    def __init__(self, kind: str, message: str, *, hint: str | None = None):
        super().__init__(message)
        self.kind = kind
        self.hint = hint or ""


@dataclass
class TTSResult:
    audio_bytes: bytes
    extension: str  # "wav" | "mp3" | ...
    sample_rate: int | None = None
    channels: int | None = None
    sample_width_bytes: int | None = None
    # Some providers (edge-tts) emit word/sentence boundary events.
    word_boundaries: list[dict[str, Any]] = field(default_factory=list)
    # Provider-reported duration when available; None means "probe from bytes".
    duration_seconds: float | None = None
    extra: dict[str, Any] = field(default_factory=dict)


class TTSProvider:
    """Subclass and register via ``@register`` from ``tools.providers``.

    Each instance is bound to a single provider config block from
    providers.json (i.e. one entry under ``tts_providers``).
    """

    id: str = ""

    def __init__(self, provider_config: dict[str, Any]):
        if not self.id:
            raise RuntimeError(f"{type(self).__name__} must set class attribute 'id'")
        self.config = provider_config

    # -- lifecycle ----------------------------------------------------------

    def preflight(self) -> None:
        """Raise ``TTSError`` if this provider can't be used.

        Default: check ``api_key_env`` is set when configured.
        Override for richer checks (network reachability, model existence).
        """
        env_name = self.config.get("api_key_env")
        if not env_name:
            return
        import os
        if not os.environ.get(env_name):
            raise TTSError(
                "invalid_api_key",
                f"Environment variable {env_name} is not set.",
                hint=f"Add {env_name}=... to .env or your shell, then rerun.",
            )

    # -- model lookup -------------------------------------------------------

    def get_model_config(self, model_id: str) -> dict[str, Any]:
        for m in self.config.get("models", []):
            if m["id"] == model_id:
                return m
        raise TTSError(
            "missing_required_field",
            f"Model '{model_id}' not found in provider '{self.id}'.",
            hint=f"Add it under tts_providers.{self.id}.models in config/providers.json.",
        )

    # -- main entry point ---------------------------------------------------

    def generate(
        self,
        *,
        model_config: dict[str, Any],
        profile: dict[str, Any],
        text: str,
        language: str,
    ) -> TTSResult:
        raise NotImplementedError

    # -- helpers ------------------------------------------------------------

    def render_prompt(self, *, model_config: dict[str, Any], profile: dict[str, Any], text: str) -> str:
        """Apply ``prompt_template`` from the model config.

        Template tokens: ``{style}``, ``{text}``, ``{language}``, ``{voice}``.
        Missing tokens are replaced with empty string.
        """
        template = model_config.get("prompt_template") or "{text}"
        return template.format(
            style=profile.get("style", ""),
            text=text,
            language=profile.get("language", ""),
            voice=profile.get("voice_name", ""),
        ).strip()
