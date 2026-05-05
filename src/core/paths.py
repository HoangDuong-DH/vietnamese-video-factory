"""Project paths.

All paths resolve relative to the repo root, so tools work no matter
where they're invoked from (CLI, Streamlit, pytest).

Output convention: every video gets ``outputs/{video_id}/latest/``.
``latest/`` is reserved as the always-current snapshot — future
versions may also keep timestamped runs at ``outputs/{video_id}/runs/``,
but for Phase 1 we only write to ``latest/``.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

# repo root = three parents up from src/core/paths.py
PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent

CONFIG_DIR = PROJECT_ROOT / "config"
INPUTS_DIR = PROJECT_ROOT / "inputs"
SCRIPTS_DIR = INPUTS_DIR / "scripts"
OUTPUTS_DIR = PROJECT_ROOT / "outputs"
CACHE_DIR = PROJECT_ROOT / "cache"
CACHE_TTS_DIR = CACHE_DIR / "tts"
CACHE_TEXT_DIR = CACHE_DIR / "text"
CACHE_INDEX_PATH = CACHE_DIR / "cache_index.json"
PRESETS_DIR = PROJECT_ROOT / "presets"
LOGS_DIR = PROJECT_ROOT / "logs"

APP_CONFIG_PATH = CONFIG_DIR / "app_config.json"
PROVIDERS_PATH = CONFIG_DIR / "providers.json"
TTS_PROFILES_PATH = CONFIG_DIR / "tts_profiles.json"
FALLBACK_RULES_PATH = CONFIG_DIR / "fallback_rules.json"


def load_json(path: Path) -> dict[str, Any]:
    with path.open("r", encoding="utf-8") as f:
        return json.load(f)


def save_json(path: Path, data: Any, *, indent: int = 2) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    with tmp.open("w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=indent)
    if path.exists():
        path.unlink()
    tmp.rename(path)


def load_app_config() -> dict[str, Any]:
    return load_json(APP_CONFIG_PATH)


def load_providers() -> dict[str, Any]:
    return load_json(PROVIDERS_PATH)


def load_tts_profiles() -> dict[str, Any]:
    return load_json(TTS_PROFILES_PATH)


def load_fallback_rules() -> dict[str, Any]:
    return load_json(FALLBACK_RULES_PATH)


def video_output_dir(video_id: str) -> Path:
    """Return ``outputs/{video_id}/latest/``. Creates it if missing."""
    p = OUTPUTS_DIR / video_id / "latest"
    p.mkdir(parents=True, exist_ok=True)
    return p


def video_scenes_dir(video_id: str) -> Path:
    p = video_output_dir(video_id) / "scenes"
    p.mkdir(parents=True, exist_ok=True)
    return p


def video_exports_dir(video_id: str, exporter: str) -> Path:
    """``outputs/{video_id}/latest/exports/{exporter}/`` for downstream-tool bundles."""
    p = video_output_dir(video_id) / "exports" / exporter
    p.mkdir(parents=True, exist_ok=True)
    return p


def ensure_cache_dirs() -> None:
    CACHE_TTS_DIR.mkdir(parents=True, exist_ok=True)
    CACHE_TEXT_DIR.mkdir(parents=True, exist_ok=True)
    if not CACHE_INDEX_PATH.exists():
        save_json(CACHE_INDEX_PATH, {})
