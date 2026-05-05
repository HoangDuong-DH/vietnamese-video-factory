"""Tests for the TTS provider plugin registry.

Pure-Python: doesn't call any external API. Verifies the auto-discovery
and registration mechanism so adding a new provider doesn't accidentally
break dispatch.
"""
from __future__ import annotations

from src.narration.providers import discover, get_provider, list_provider_ids
from src.narration.providers.base import TTSProvider


def test_discover_registers_built_in_providers():
    discover()
    ids = list_provider_ids()
    assert "google_ai_studio" in ids
    assert "edge_tts" in ids


def test_get_provider_returns_correct_class():
    discover()
    google_cfg = {"models": [], "voices": [], "api_key_env": "GOOGLE_API_KEY"}
    p = get_provider("google_ai_studio", google_cfg)
    assert isinstance(p, TTSProvider)
    assert p.id == "google_ai_studio"

    edge_cfg = {"models": [], "voices": [], "api_key_env": None}
    p = get_provider("edge_tts", edge_cfg)
    assert isinstance(p, TTSProvider)
    assert p.id == "edge_tts"


def test_render_prompt_applies_template():
    discover()
    cfg = {"models": [], "voices": [], "api_key_env": None}
    p = get_provider("edge_tts", cfg)
    model = {"prompt_template": "STYLE: {style} -- TEXT: {text}"}
    profile = {"style": "calm", "voice_name": "vi-VN-NamMinhNeural"}
    rendered = p.render_prompt(model_config=model, profile=profile, text="Hello")
    assert "calm" in rendered
    assert "Hello" in rendered
