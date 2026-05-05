"""Provider orchestration: profile resolution, cache, retry, fallback.

Top-level entry: ``generate_tts_for_scenes``. Renders one audio file
per scene. Each scene independently walks the fallback chain and is
cached by content hash, so re-running a script after editing one scene
only re-renders that scene.

This module owns the *orchestration*. The actual SDK calls live in the
self-registering plugins under ``src/narration/providers/``.
"""
from __future__ import annotations

import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable

from ..core import cache_manager
from ..core.audio import probe_duration
from ..core.paths import (
    load_fallback_rules,
    load_providers,
    load_tts_profiles,
)
from .providers import TTSError, TTSResult, get_provider


# ---------------------------------------------------------------------------
# Profile resolution
# ---------------------------------------------------------------------------


def resolve_profile(
    *,
    script_data: dict[str, Any],
    profile_override: str | None = None,
) -> tuple[str, dict[str, Any]]:
    """Pick which profile to use, applying script-level overrides.

    Order of precedence (highest first):
      1. ``profile_override`` (CLI flag / UI dropdown)
      2. ``script_data["tts_profile"]``
      3. ``tts_profiles.json`` ``default_profile``

    Direct fields on the script (``provider``, ``model``, ``voice_name``,
    ``voice``, ``style``) override the corresponding profile fields.
    """
    profiles_doc = load_tts_profiles()
    profiles = profiles_doc["profiles"]
    default_profile = profiles_doc.get("default_profile")

    name = profile_override or script_data.get("tts_profile") or default_profile
    if not name or name not in profiles:
        raise TTSError(
            "missing_required_field",
            f"TTS profile '{name}' not found.",
            hint=f"Known profiles: {sorted(profiles)}. Edit config/tts_profiles.json.",
        )

    profile = dict(profiles[name])
    for src, dst in (
        ("provider", "provider"),
        ("model", "model"),
        ("voice_name", "voice_name"),
        ("voice", "voice_name"),
        ("style", "style"),
    ):
        if src in script_data and script_data[src]:
            profile[dst] = script_data[src]

    return name, profile


def _provider_block(provider_id: str) -> dict[str, Any]:
    providers = load_providers()["tts_providers"]
    if provider_id not in providers:
        raise TTSError(
            "missing_required_field",
            f"Provider '{provider_id}' not in providers.json.",
            hint=f"Add a stanza under tts_providers.{provider_id} or pick another profile.",
        )
    cfg = providers[provider_id]
    if not cfg.get("enabled", False):
        raise TTSError(
            "model_unavailable",
            f"Provider '{provider_id}' is disabled in providers.json.",
            hint=f"Set tts_providers.{provider_id}.enabled = true to use it.",
        )
    return cfg


def _model_block(provider_id: str, model_id: str) -> dict[str, Any]:
    cfg = _provider_block(provider_id)
    for m in cfg.get("models", []):
        if m["id"] == model_id:
            return m
    raise TTSError(
        "missing_required_field",
        f"Model '{model_id}' not configured under provider '{provider_id}'.",
        hint=f"Edit tts_providers.{provider_id}.models in config/providers.json.",
    )


# ---------------------------------------------------------------------------
# Fallback chain construction
# ---------------------------------------------------------------------------


@dataclass
class _ChainStep:
    provider: str
    profile_name: str
    profile: dict[str, Any]
    chain_max_retries: int = 1
    chain_retry_delay: float = 0.0


def _build_fallback_chain(
    *,
    script_data: dict[str, Any],
    profile_override: str | None,
) -> list[_ChainStep]:
    primary_name, primary_profile = resolve_profile(
        script_data=script_data, profile_override=profile_override
    )
    chain: list[_ChainStep] = [
        _ChainStep(
            provider=primary_profile["provider"],
            profile_name=primary_name,
            profile=primary_profile,
            chain_max_retries=1,
            chain_retry_delay=0.0,
        )
    ]
    rules = load_fallback_rules()
    profiles_doc = load_tts_profiles()
    seen = {(primary_profile["provider"], primary_name)}

    for entry in rules.get("tts_fallback_order", []):
        prof_name = entry.get("profile")
        if not prof_name or prof_name not in profiles_doc["profiles"]:
            continue
        _, prof_resolved = resolve_profile(
            script_data={**script_data, "tts_profile": prof_name},
            profile_override=None,
        )
        key = (prof_resolved["provider"], prof_name)
        if key in seen:
            continue
        seen.add(key)
        chain.append(
            _ChainStep(
                provider=prof_resolved["provider"],
                profile_name=prof_name,
                profile=prof_resolved,
                chain_max_retries=int(entry.get("max_retries", 1)),
                chain_retry_delay=float(entry.get("retry_delay_seconds", 0)),
            )
        )
    return chain


# ---------------------------------------------------------------------------
# Per-scene rendering
# ---------------------------------------------------------------------------


@dataclass
class SceneAudio:
    scene_id: str
    text: str
    audio_path: Path | None
    extension: str | None
    duration_seconds: float | None
    cache_hit: bool
    cache_key: str | None
    provider: str | None
    profile: str | None
    model: str | None
    voice_name: str | None
    voice_style: str | None
    estimated_cost_level: str | None
    pricing: dict[str, Any] | None
    word_boundaries: list[dict[str, Any]] = field(default_factory=list)
    attempts: list[dict[str, Any]] = field(default_factory=list)
    error: dict[str, Any] | None = None


@dataclass
class TTSPlan:
    """What ``generate_tts_for_scenes`` is about to do — for review/UI."""
    profile_name: str
    profile: dict[str, Any]
    provider: str
    model: str
    voice_name: str
    total_chars: int
    cache_hit_count: int
    miss_count: int
    per_scene: list[dict[str, Any]]


def preview_plan(
    *,
    script_data: dict[str, Any],
    profile_override: str | None = None,
) -> TTSPlan:
    """Compute cache-hit vs miss for every scene without calling any provider."""
    name, profile = resolve_profile(script_data=script_data, profile_override=profile_override)
    language = script_data.get("language", "vi-VN")
    per_scene: list[dict[str, Any]] = []
    hits = 0
    misses = 0
    total_chars = 0
    for scene in script_data["scenes"]:
        text = scene["narration"]
        total_chars += len(text)
        cache_key = cache_manager.compute_cache_key(
            provider=profile["provider"],
            model=profile["model"],
            voice_name=profile["voice_name"],
            voice_style=profile.get("style", ""),
            text=text,
            language=language,
        )
        cached = cache_manager.lookup(cache_key)
        if cached is not None:
            hits += 1
        else:
            misses += 1
        per_scene.append(
            {
                "scene_id": scene["id"],
                "chars": len(text),
                "cache_key": cache_key,
                "cache_hit": cached is not None,
            }
        )
    return TTSPlan(
        profile_name=name,
        profile=profile,
        provider=profile["provider"],
        model=profile["model"],
        voice_name=profile["voice_name"],
        total_chars=total_chars,
        cache_hit_count=hits,
        miss_count=misses,
        per_scene=per_scene,
    )


def _call_with_inner_retries(
    *,
    provider_id: str,
    profile: dict[str, Any],
    text: str,
    language: str,
) -> TTSResult:
    """One chain step: instantiate the provider, run preflight, generate
    with the provider's own retry-per-call policy."""
    provider_cfg = _provider_block(provider_id)
    model_cfg = _model_block(provider_id, profile["model"])
    provider = get_provider(provider_id, provider_cfg)
    provider.preflight()

    req_cfg = provider_cfg.get("request") or {}
    max_retries = max(1, int(req_cfg.get("max_retries_per_call", 1)))
    backoff = req_cfg.get("retry_backoff_seconds") or [1]
    if not isinstance(backoff, list) or not backoff:
        backoff = [1]

    last: TTSError | None = None
    for attempt_idx in range(max_retries):
        try:
            return provider.generate(
                model_config=model_cfg, profile=profile, text=text, language=language
            )
        except TTSError as e:
            last = e
            if e.kind in {"invalid_api_key", "missing_required_field", "invalid_script"}:
                raise
            if attempt_idx + 1 >= max_retries:
                break
            sleep_for = float(backoff[min(attempt_idx, len(backoff) - 1)])
            time.sleep(sleep_for)
    raise last or TTSError("invalid_response", "Unknown provider failure.")


def _generate_one_scene(
    *,
    chain: list[_ChainStep],
    text: str,
    language: str,
    output_path_stem: Path,
    use_cache: bool,
    force_tts: bool,
    rules: dict[str, Any],
    on_attempt: Callable[[dict[str, Any]], None] | None = None,
) -> SceneAudio:
    """Run one scene through the fallback chain."""
    fallback_kinds = set(rules.get("fallback_on_errors", []))
    do_not_fallback_kinds = set(rules.get("do_not_fallback_on_errors", []))

    attempts: list[dict[str, Any]] = []
    last_error: TTSError | None = None

    def _record(rec: dict[str, Any]) -> None:
        attempts.append(rec)
        if on_attempt:
            on_attempt(rec)

    for step in chain:
        cache_key = cache_manager.compute_cache_key(
            provider=step.provider,
            model=step.profile["model"],
            voice_name=step.profile["voice_name"],
            voice_style=step.profile.get("style", ""),
            text=text,
            language=language,
        )

        # Cache lookup.
        if use_cache and not force_tts:
            cached = cache_manager.lookup(cache_key)
            if cached is not None:
                ext = cached.suffix.lstrip(".") or "wav"
                target = output_path_stem.with_suffix(f".{ext}")
                cache_manager.copy_to(cached, target)
                cache_manager.record_hit(cache_key)
                meta = cache_manager.lookup_meta(cache_key) or {}
                duration = meta.get("duration_seconds") or probe_duration(target)
                model_cfg = _model_block(step.provider, step.profile["model"])
                _record(
                    {
                        "provider": step.provider,
                        "profile": step.profile_name,
                        "model": step.profile["model"],
                        "voice_name": step.profile["voice_name"],
                        "cache_hit": True,
                        "status": "success",
                    }
                )
                return SceneAudio(
                    scene_id=output_path_stem.name,
                    text=text,
                    audio_path=target,
                    extension=ext,
                    duration_seconds=duration,
                    cache_hit=True,
                    cache_key=cache_key,
                    provider=step.provider,
                    profile=step.profile_name,
                    model=step.profile["model"],
                    voice_name=step.profile["voice_name"],
                    voice_style=step.profile.get("style"),
                    estimated_cost_level=model_cfg.get("estimated_cost_level"),
                    pricing=model_cfg.get("pricing"),
                    attempts=attempts,
                )

        # Provider call (with chain-level retries from fallback_rules).
        chain_attempts = max(1, step.chain_max_retries)
        chain_delay = step.chain_retry_delay
        for chain_idx in range(chain_attempts):
            try:
                result = _call_with_inner_retries(
                    provider_id=step.provider,
                    profile=step.profile,
                    text=text,
                    language=language,
                )
            except TTSError as e:
                last_error = e
                _record(
                    {
                        "provider": step.provider,
                        "profile": step.profile_name,
                        "model": step.profile["model"],
                        "voice_name": step.profile["voice_name"],
                        "cache_hit": False,
                        "status": "error",
                        "error_kind": e.kind,
                        "error": str(e),
                        "hint": e.hint,
                        "chain_retry": chain_idx,
                    }
                )

                if e.kind in do_not_fallback_kinds:
                    return _scene_failure(
                        output_path_stem=output_path_stem,
                        text=text,
                        attempts=attempts,
                        error=e,
                    )
                if e.kind not in fallback_kinds and e.kind not in {"timeout"}:
                    # Unknown kind — break inner retry loop, advance chain.
                    break
                if chain_idx + 1 < chain_attempts and chain_delay > 0:
                    time.sleep(chain_delay)
                continue

            # Success. Persist + cache.
            ext = result.extension
            target = output_path_stem.with_suffix(f".{ext}")
            target.parent.mkdir(parents=True, exist_ok=True)
            tmp = target.with_suffix(target.suffix + ".tmp")
            tmp.write_bytes(result.audio_bytes)
            if target.exists():
                target.unlink()
            tmp.rename(target)

            model_cfg = _model_block(step.provider, step.profile["model"])
            duration = result.duration_seconds or probe_duration(target)
            if not force_tts:
                cache_manager.store(
                    cache_key,
                    audio_bytes=result.audio_bytes,
                    extension=ext,
                    provider=step.provider,
                    model=step.profile["model"],
                    voice_name=step.profile["voice_name"],
                    voice_style=step.profile.get("style", ""),
                    language=language,
                    text=text,
                    duration_seconds=duration,
                )
            _record(
                {
                    "provider": step.provider,
                    "profile": step.profile_name,
                    "model": step.profile["model"],
                    "voice_name": step.profile["voice_name"],
                    "cache_hit": False,
                    "status": "success",
                    "duration_seconds": duration,
                }
            )
            return SceneAudio(
                scene_id=output_path_stem.name,
                text=text,
                audio_path=target,
                extension=ext,
                duration_seconds=duration,
                cache_hit=False,
                cache_key=cache_key,
                provider=step.provider,
                profile=step.profile_name,
                model=step.profile["model"],
                voice_name=step.profile["voice_name"],
                voice_style=step.profile.get("style"),
                estimated_cost_level=model_cfg.get("estimated_cost_level"),
                pricing=model_cfg.get("pricing"),
                word_boundaries=result.word_boundaries,
                attempts=attempts,
            )

    err = last_error or TTSError("invalid_response", "All TTS providers failed.")
    return _scene_failure(
        output_path_stem=output_path_stem, text=text, attempts=attempts, error=err
    )


def _scene_failure(
    *,
    output_path_stem: Path,
    text: str,
    attempts: list[dict[str, Any]],
    error: TTSError,
) -> SceneAudio:
    return SceneAudio(
        scene_id=output_path_stem.name,
        text=text,
        audio_path=None,
        extension=None,
        duration_seconds=None,
        cache_hit=False,
        cache_key=None,
        provider=None,
        profile=None,
        model=None,
        voice_name=None,
        voice_style=None,
        estimated_cost_level=None,
        pricing=None,
        attempts=attempts,
        error={"kind": error.kind, "message": str(error), "hint": error.hint},
    )


def generate_tts_for_scenes(
    *,
    script_data: dict[str, Any],
    output_dir: Path,
    use_cache: bool = True,
    force_tts: bool = False,
    profile_override: str | None = None,
    on_progress: Callable[[int, SceneAudio], None] | None = None,
    on_attempt: Callable[[dict[str, Any]], None] | None = None,
) -> list[SceneAudio]:
    """Render one audio file per scene under ``output_dir``."""
    output_dir.mkdir(parents=True, exist_ok=True)
    rules = load_fallback_rules()
    chain = _build_fallback_chain(script_data=script_data, profile_override=profile_override)

    language = script_data.get("language", "vi-VN")
    out: list[SceneAudio] = []
    for idx, scene in enumerate(script_data["scenes"]):
        stem = output_dir / scene["id"]
        scene_audio = _generate_one_scene(
            chain=chain,
            text=scene["narration"],
            language=language,
            output_path_stem=stem,
            use_cache=use_cache,
            force_tts=force_tts,
            rules=rules,
            on_attempt=on_attempt,
        )
        scene_audio.scene_id = scene["id"]
        out.append(scene_audio)
        if on_progress:
            on_progress(idx, scene_audio)
        if scene_audio.error:
            # Stop on first failure: leaves earlier scenes intact for inspection.
            break
    return out


__all__ = [
    "TTSError",
    "TTSResult",
    "TTSPlan",
    "SceneAudio",
    "resolve_profile",
    "preview_plan",
    "generate_tts_for_scenes",
]
