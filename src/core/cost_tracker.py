"""Cost / usage report.

Reads pricing from ``providers.json`` per model. When pricing is set
to a real number (input_unit_price / per chars_per_unit), the report
includes a real estimated cost in ``estimated_cost_usd``. When it isn't,
we fall back to the qualitative ``estimated_cost_level`` (free/low/...).
"""
from __future__ import annotations

from pathlib import Path
from typing import Any, Iterable

from .paths import save_json, video_output_dir


def _model_pricing(provider_id: str, model_id: str, providers_doc: dict[str, Any]) -> dict[str, Any] | None:
    cfg = providers_doc.get("tts_providers", {}).get(provider_id) or {}
    for m in cfg.get("models", []):
        if m["id"] == model_id:
            return m.get("pricing")
    return None


def _estimate_chars_cost(pricing: dict[str, Any] | None, character_count: int) -> tuple[float | None, str | None]:
    """Return (cost_amount, currency). ``cost_amount`` is None when no pricing."""
    if not pricing:
        return None, None
    chars_per_unit = float(pricing.get("input_chars_per_unit", 1_000_000))
    unit_price = float(pricing.get("input_unit_price", 0.0))
    if chars_per_unit <= 0:
        return None, pricing.get("currency")
    cost = (character_count / chars_per_unit) * unit_price
    return cost, pricing.get("currency", "USD")


def write_cost_report(
    video_id: str,
    *,
    scenes: Iterable[Any],  # Iterable[SceneAudio]
    providers_doc: dict[str, Any],
    extra_notes: list[str] | None = None,
) -> Path:
    per_scene: list[dict[str, Any]] = []
    total_chars = 0
    fresh_calls = 0
    cache_hits = 0
    total_cost = 0.0
    currency: str | None = None
    cost_known = False

    for s in scenes:
        text = s.text or ""
        chars = len(text)
        total_chars += chars
        if s.cache_hit:
            cache_hits += 1
        elif s.audio_path and not s.error:
            fresh_calls += 1
        pricing = (
            _model_pricing(s.provider, s.model, providers_doc)
            if (s.provider and s.model)
            else None
        )
        cost, cur = _estimate_chars_cost(pricing, chars if not s.cache_hit else 0)
        if cost is not None:
            cost_known = True
            total_cost += cost
            currency = currency or cur
        per_scene.append(
            {
                "scene_id": s.scene_id,
                "provider": s.provider,
                "model": s.model,
                "voice_name": s.voice_name,
                "characters": chars,
                "cache_hit": s.cache_hit,
                "estimated_cost_level": s.estimated_cost_level,
                "estimated_cost": (round(cost, 6) if cost is not None else None),
                "currency": cur,
                "duration_seconds": s.duration_seconds,
            }
        )

    notes = [
        "Cost is estimated from per-model pricing in config/providers.json.",
        "Set 'pricing.input_unit_price' = 0 to mark a model as free; "
        "leave 'estimated_cost_level' for qualitative reporting.",
    ]
    if extra_notes:
        notes.extend(extra_notes)

    report: dict[str, Any] = {
        "video_id": video_id,
        "summary": {
            "total_scenes": len(per_scene),
            "cache_hits": cache_hits,
            "fresh_calls": fresh_calls,
            "total_characters": total_chars,
            "estimated_cost": (round(total_cost, 6) if cost_known else None),
            "currency": currency,
        },
        "per_scene": per_scene,
        "notes": notes,
    }

    out = video_output_dir(video_id) / "cost_report.json"
    save_json(out, report)
    return out
