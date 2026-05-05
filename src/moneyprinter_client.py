"""Phase 2 — MoneyPrinterTurbo HTTP client.

Will POST the full payload from ``payload_builder.build_moneyprinter_payload``
(after Phase 2 expands the skeleton) to ``MONEYPRINTER_API_URL`` and
poll the resulting task to download the rendered video.

Phase 1 ships only the payload skeleton at
``outputs/{video_id}/latest/exports/moneyprinter/`` — no HTTP call yet.
"""
from __future__ import annotations

# Placeholder. Implement in Phase 2 with:
#   def submit_video_job(payload: dict, *, base_url: str) -> str: ...
#   def poll_until_done(task_id: str, *, base_url: str) -> dict: ...
#   def download_rendered_video(task_id: str, *, base_url: str, dest: Path) -> Path: ...
