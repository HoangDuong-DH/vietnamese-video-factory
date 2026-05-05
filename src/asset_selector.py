"""Phase 2 — asset (footage / B-roll) selection.

Will take the per-scene narration + duration from
``outputs/{video_id}/latest/scenes/`` and pick stock footage, generated
imagery, or local assets for each scene.

Phase 1 leaves this empty intentionally — we only ship narration + SRT
+ payload skeleton. ``src/exporters/moneyprinter.py`` consumes the
skeleton and downstream tools (MoneyPrinterTurbo) handle visuals.
"""
from __future__ import annotations

# Placeholder. Implement in Phase 2 with:
#   def select_assets(script_data, scenes, *, source: str) -> list[AssetPick]
