"""Tests for the scene JSON schema (script validation)."""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from src.validators import (
    ScriptValidationError,
    load_and_validate,
    validate_script,
)


def _minimal_script() -> dict:
    return {
        "video_id": "video_test",
        "title": "Test",
        "language": "vi-VN",
        "scenes": [
            {"id": "s1", "narration": "Xin chào.", "duration_hint_seconds": 1.5},
        ],
    }


def test_validate_minimal_ok():
    norm = validate_script(_minimal_script())
    assert norm["video_id"] == "video_test"
    assert norm["language"] == "vi-VN"
    assert norm["scenes"][0]["id"] == "s1"
    assert norm["scenes"][0]["narration"] == "Xin chào."


def test_validate_assigns_default_scene_ids():
    s = _minimal_script()
    s["scenes"] = [{"narration": "A."}, {"narration": "B."}]
    norm = validate_script(s)
    assert [sc["id"] for sc in norm["scenes"]] == ["s1", "s2"]


def test_validate_rejects_missing_top_level():
    s = _minimal_script()
    s.pop("title")
    with pytest.raises(ScriptValidationError):
        validate_script(s)


def test_validate_rejects_empty_scenes_list():
    s = _minimal_script()
    s["scenes"] = []
    with pytest.raises(ScriptValidationError):
        validate_script(s)


def test_validate_rejects_empty_narration():
    s = _minimal_script()
    s["scenes"] = [{"id": "s1", "narration": "  "}]
    with pytest.raises(ScriptValidationError):
        validate_script(s)


def test_validate_keeps_script_level_overrides():
    s = _minimal_script()
    s["voice_name"] = "Aoede"
    s["style"] = "Nhanh, vui."
    norm = validate_script(s)
    assert norm["voice_name"] == "Aoede"
    assert norm["style"] == "Nhanh, vui."


def test_load_and_validate_reads_file(tmp_path: Path):
    p = tmp_path / "video_001.json"
    p.write_text(json.dumps(_minimal_script(), ensure_ascii=False), encoding="utf-8")
    norm = load_and_validate(p)
    assert norm["video_id"] == "video_test"


def test_load_and_validate_rejects_bad_json(tmp_path: Path):
    p = tmp_path / "broken.json"
    p.write_text("{not json", encoding="utf-8")
    with pytest.raises(ScriptValidationError):
        load_and_validate(p)


def test_real_sample_script_validates():
    """The shipped inputs/scripts/video_001.json must always validate."""
    repo_root = Path(__file__).resolve().parent.parent
    norm = load_and_validate(repo_root / "inputs" / "scripts" / "video_001.json")
    assert norm["video_id"] == "video_001"
    assert len(norm["scenes"]) >= 1
