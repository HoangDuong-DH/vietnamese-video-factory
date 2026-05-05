"""TTS cache.

Reuses already-generated audio when the same narration text is
requested with the same provider/model/voice/style/language. The
cache key is a sha256 of those fields so identical inputs collide
deterministically across runs.

CLI flags drive three modes:
  --use-cache  reuse if available, save new results
  --no-cache   ignore lookups but still save new results
  --force-tts  bypass cache entirely (no read, no write)
"""
from __future__ import annotations

import hashlib
import json
import shutil
from datetime import datetime
from pathlib import Path
from typing import Any

from .paths import (
    CACHE_INDEX_PATH,
    CACHE_TTS_DIR,
    ensure_cache_dirs,
    load_json,
    save_json,
)


def _now() -> str:
    return datetime.now().isoformat(timespec="seconds")


def compute_cache_key(
    *,
    provider: str,
    model: str,
    voice_name: str,
    voice_style: str,
    text: str,
    language: str,
) -> str:
    payload = json.dumps(
        {
            "provider": provider,
            "model": model,
            "voice_name": voice_name,
            "voice_style": voice_style,
            "text": text,
            "language": language,
        },
        sort_keys=True,
        ensure_ascii=False,
    )
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def _load_index() -> dict[str, Any]:
    ensure_cache_dirs()
    if not CACHE_INDEX_PATH.exists():
        return {}
    try:
        return load_json(CACHE_INDEX_PATH)
    except json.JSONDecodeError:
        return {}


def _save_index(index: dict[str, Any]) -> None:
    save_json(CACHE_INDEX_PATH, index)


def lookup(cache_key: str) -> Path | None:
    """Return the cached audio path if it exists on disk and in the index."""
    index = _load_index()
    entry = index.get(cache_key)
    if not entry:
        return None
    p = Path(entry["file"])
    if not p.is_absolute():
        from .paths import PROJECT_ROOT
        p = PROJECT_ROOT / p
    if not p.exists():
        return None
    return p


def lookup_meta(cache_key: str) -> dict[str, Any] | None:
    """Return the full index entry (includes duration_seconds, voice, etc.)."""
    return _load_index().get(cache_key)


def record_hit(cache_key: str) -> None:
    index = _load_index()
    entry = index.get(cache_key)
    if not entry:
        return
    entry["used_count"] = int(entry.get("used_count", 0)) + 1
    entry["last_used_at"] = _now()
    _save_index(index)


def store(
    cache_key: str,
    *,
    audio_bytes: bytes,
    extension: str,
    provider: str,
    model: str,
    voice_name: str,
    voice_style: str,
    language: str,
    text: str,
    duration_seconds: float | None = None,
) -> Path:
    """Persist the generated audio and add an index entry."""
    ensure_cache_dirs()
    target = CACHE_TTS_DIR / f"{cache_key}.{extension.lstrip('.')}"
    target.write_bytes(audio_bytes)

    index = _load_index()
    text_hash = hashlib.sha256(text.encode("utf-8")).hexdigest()

    from .paths import PROJECT_ROOT
    rel_file = target.relative_to(PROJECT_ROOT).as_posix()

    index[cache_key] = {
        "type": "tts",
        "provider": provider,
        "model": model,
        "voice_name": voice_name,
        "voice_style": voice_style,
        "language": language,
        "text_hash": text_hash,
        "file": rel_file,
        "created_at": _now(),
        "used_count": 0,
        "estimated_cost_saved": 0.0,
        "duration_seconds": duration_seconds,
    }
    _save_index(index)
    return target


def copy_to(source: Path, dest: Path) -> Path:
    dest.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(source, dest)
    return dest
