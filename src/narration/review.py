"""Interactive review prompts for the CLI."""
from __future__ import annotations

import sys
from typing import Any


def confirm(question: str, *, default_yes: bool = False, assume_yes: bool = False) -> bool:
    if assume_yes:
        return True
    suffix = "[Y/n]" if default_yes else "[y/N]"
    try:
        ans = input(f"{question} {suffix} ").strip().lower()
    except EOFError:
        return default_yes
    if not ans:
        return default_yes
    return ans in {"y", "yes"}


def show_script_summary(script_data: dict[str, Any]) -> None:
    print("\n=== SCRIPT SUMMARY ===")
    print(f"Video ID: {script_data['video_id']}")
    print(f"Title:    {script_data.get('title', '')}")
    print(f"Language: {script_data.get('language', 'vi-VN')}")
    print(f"Profile:  {script_data.get('tts_profile', '(default)')}")
    print(f"Scenes:   {len(script_data['scenes'])}")
    total = sum(float(s.get("duration_hint_seconds") or 0.0) for s in script_data["scenes"])
    if total:
        print(f"Hinted duration: {total:.1f}s")
    print()
    for idx, scene in enumerate(script_data["scenes"], start=1):
        text = scene["narration"]
        snippet = text if len(text) <= 80 else text[:77] + "..."
        print(f"  {idx}. [{scene.get('id')}] {snippet}")
    print()


def show_tts_plan(
    *,
    plan_profile_name: str,
    plan_provider: str,
    plan_model: str,
    plan_voice: str,
    total_chars: int,
    cache_hits: int,
    misses: int,
    per_scene: list[dict[str, Any]],
) -> None:
    print("\n=== TTS PLAN ===")
    print(f"Profile:    {plan_profile_name}")
    print(f"Provider:   {plan_provider}")
    print(f"Model:      {plan_model}")
    print(f"Voice:      {plan_voice}")
    print(f"Characters: {total_chars}")
    print(f"Scenes:     {len(per_scene)} ({cache_hits} cached, {misses} need API)")
    for s in per_scene:
        flag = "cache" if s["cache_hit"] else "API"
        print(f"  {s['scene_id']}: {s['chars']} chars [{flag}]")
    print()


def fail(msg: str) -> None:
    print(f"ERROR: {msg}", file=sys.stderr)
