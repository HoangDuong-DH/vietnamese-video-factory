"""Phase 2 — scene planner.

Will turn ``raw_content`` (from ``inputs/raw_contents.jsonl``) into a
``scene_json`` script that this pipeline already understands. Bridges
the gap between an idea/quote and the structured input that
``src/validators.py`` validates.

Phase 1 expects scripts to already be in scene_json shape under
``inputs/scripts/``. Authors write them by hand for now.
"""
from __future__ import annotations

# Placeholder. Implement in Phase 2 with:
#   def plan_scenes_from_raw(raw_content: dict, *, language: str = "vi-VN") -> dict
