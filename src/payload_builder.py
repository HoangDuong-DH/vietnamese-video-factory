"""MoneyPrinterTurbo payload builder.

Two builders here:

  - ``build_moneyprinter_payload``: Phase 1 skeleton. A
    provider-agnostic manifest of paths. Useful for handing the bundle
    off manually or as a staging artifact.
  - ``build_task_video_request``: Phase 2 — the real body for
    ``POST /api/v1/videos`` on MoneyPrinterTurbo. Uses our
    pre-rendered narration via ``custom_audio_file``, lets
    MoneyPrinterTurbo source footage via Pexels/Pixabay/local using
    ``video_terms``.

Important caveat (from MoneyPrinterTurbo's schema): when
``custom_audio_file`` is set, the server **disables subtitle burning
into the video** and ignores ``video_script``. Our SRT still ships in
the bundle for separate consumption.
"""
from __future__ import annotations

import re
from pathlib import Path
from typing import Any


# ---------------------------------------------------------------------------
# Phase 1 skeleton (kept verbatim so existing tests / exports stay valid)
# ---------------------------------------------------------------------------


def build_moneyprinter_payload(
    *,
    script_data: dict[str, Any],
    tts_report,
    srt_path: Path | None,
    narration_text_path: Path | None,
) -> dict[str, Any]:
    """Return the Phase 1 payload skeleton — manifest of paths."""
    narration_audio_path: str | None = None
    if tts_report and getattr(tts_report, "narration_path", None):
        narration_audio_path = str(tts_report.narration_path)

    scene_audios: list[dict[str, Any]] = []
    if tts_report and getattr(tts_report, "scenes", None):
        for s in tts_report.scenes:
            scene_audios.append(
                {
                    "scene_id": s.scene_id,
                    "audio_path": str(s.audio_path) if s.audio_path else None,
                    "duration_seconds": s.duration_seconds,
                    "narration": s.text,
                }
            )

    return {
        "_schema": "moneyprinter-skeleton-v1",
        "_phase": 1,
        "_note": (
            "This is a Phase 1 skeleton — paths only. "
            "Phase 2 ``build_task_video_request`` produces the actual /api/v1/videos body."
        ),
        "video_id": script_data["video_id"],
        "title": script_data.get("title"),
        "language": script_data.get("language", "vi-VN"),
        "narration_audio_path": narration_audio_path,
        "subtitle_path": str(srt_path) if srt_path else None,
        "narration_text_path": str(narration_text_path) if narration_text_path else None,
        "scene_audio_paths": scene_audios,
        "scenes": script_data.get("scenes", []),
    }


# ---------------------------------------------------------------------------
# Phase 2 — real MoneyPrinterTurbo request body
# ---------------------------------------------------------------------------


# Defaults per MoneyPrinterTurbo's VideoParams. Anything not overridden by the
# caller falls back to MoneyPrinterTurbo's own server-side defaults.
_DEFAULT_REQUEST: dict[str, Any] = {
    "video_aspect": "9:16",            # portrait — TikTok / Reels / Shorts
    "video_concat_mode": "random",
    "video_clip_duration": 5,
    "video_count": 1,
    "video_source": "pexels",
    "subtitle_enabled": False,         # custom_audio_file disables this anyway
    "bgm_type": "random",
    "bgm_volume": 0.2,
}


_STOPWORDS_VI = {
    "và", "là", "của", "cho", "với", "khi", "nếu", "thì", "rằng", "để",
    "không", "đã", "đang", "sẽ", "rồi", "này", "đó", "kia", "mà", "vì",
    "bị", "được", "có", "trong", "trên", "dưới", "ngoài", "tại", "từ",
    "ra", "vào", "lên", "xuống", "đi", "đến", "tới", "qua", "hơn", "lại",
    "cũng", "nữa", "chỉ", "vẫn", "rất", "quá", "thật", "thì", "thôi",
    "bạn", "tôi", "mình", "ta", "họ", "nó", "ai", "gì", "nào", "đâu",
    "một", "hai", "ba", "bốn", "năm",
}


def derive_video_terms(script_data: dict[str, Any], *, max_terms: int = 8) -> list[str]:
    """Pick search keywords for footage when the script doesn't specify any.

    Order of preference:
      1. ``script.search_keywords`` (explicit, recommended).
      2. Words from the title that aren't Vietnamese stopwords.

    The result is what we send as ``video_terms`` to MoneyPrinterTurbo,
    which uses it to query Pexels / Pixabay.
    """
    explicit = script_data.get("search_keywords")
    if explicit:
        if isinstance(explicit, str):
            return [t.strip() for t in explicit.split(",") if t.strip()][:max_terms]
        if isinstance(explicit, list):
            return [str(t).strip() for t in explicit if str(t).strip()][:max_terms]

    title = str(script_data.get("title") or "").strip()
    if not title:
        return []
    # Strip punctuation, lowercase, drop stopwords + short tokens.
    tokens = re.findall(r"[\wÀ-ɏḀ-ỿ]+", title.lower())
    keep = [t for t in tokens if t not in _STOPWORDS_VI and len(t) > 1]
    # De-dup while preserving order.
    seen: set[str] = set()
    out: list[str] = []
    for t in keep:
        if t not in seen:
            out.append(t)
            seen.add(t)
    return out[:max_terms]


def build_task_video_request(
    *,
    script_data: dict[str, Any],
    narration_audio_path: Path | str,
    overrides: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Build the full ``TaskVideoRequest`` body for ``POST /api/v1/videos``.

    Required inputs:
      - ``script_data``: a normalized script (``validators.load_and_validate``).
      - ``narration_audio_path``: absolute (or repo-relative) path to the
        already-rendered narration. Sent as ``custom_audio_file`` so
        MoneyPrinterTurbo skips its own TTS.

    ``overrides`` lets the caller pin specific fields (video_aspect,
    video_source, video_terms, video_clip_duration, etc.). Unset fields
    inherit from ``_DEFAULT_REQUEST`` and then from MoneyPrinterTurbo's
    own server-side defaults.
    """
    title = str(script_data.get("title") or script_data.get("video_id") or "video").strip()
    language = str(script_data.get("language") or "vi-VN")

    narration_path = Path(narration_audio_path).resolve()
    if not narration_path.exists():
        raise ValueError(f"narration audio missing on disk: {narration_path}")

    body: dict[str, Any] = dict(_DEFAULT_REQUEST)
    body.update(
        {
            "video_subject": title,
            "video_terms": derive_video_terms(script_data),
            "video_language": language,
            "custom_audio_file": str(narration_path),
            # Even though the server ignores video_script when
            # custom_audio_file is set, including narration text helps
            # if the user later turns custom_audio_file off.
            "video_script": _join_narration(script_data),
        }
    )

    if overrides:
        # Filter out None values so callers can pass a sparse dict.
        body.update({k: v for k, v in overrides.items() if v is not None})

    # Always make sure video_terms is a list (server accepts both).
    if isinstance(body.get("video_terms"), str):
        body["video_terms"] = [t.strip() for t in body["video_terms"].split(",") if t.strip()]

    return body


def _join_narration(script_data: dict[str, Any]) -> str:
    parts = [
        (s.get("narration") or "").strip()
        for s in script_data.get("scenes", [])
    ]
    return "\n\n".join(p for p in parts if p)


__all__ = [
    "build_moneyprinter_payload",
    "build_task_video_request",
    "derive_video_terms",
]
