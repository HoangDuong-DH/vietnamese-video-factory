# Roadmap

## Phase 1 — Narration (DONE)

Goal: produce narration audio + SubRip subtitles + a downstream-tool
export bundle from a script JSON.

Done:

- `src/validators.py` — script validation + normalization.
- `src/narration/extract.py` — narration text extraction.
- `src/narration/srt.py` + `src/core/srt_split.py` — Vietnamese-aware
  subtitle generation timed against real audio durations.
- `src/narration/provider_manager.py` — profile resolution, retry,
  fallback.
- `src/narration/providers/{google_ai_studio,edge_tts_provider}.py` —
  TTS plugin implementations (self-registering).
- `src/narration/tts.py` — per-scene rendering + concat.
- `src/core/cache_manager.py` — content-hash TTS cache (per scene).
- `src/core/cost_tracker.py` — real cost from per-model pricing.
- `src/core/workflow_state.py` — step tracker for UI / debugging.
- `src/exporters/moneyprinter.py` + `src/payload_builder.py` — Phase 1
  payload skeleton.
- `src/cli.py` — `run / voices / doctor / cache` subcommands.
- `ui/app.py` — Streamlit panel (Pipeline / Voice Tester / Cache /
  Outputs).
- Tests: `test_scene_json.py`, `test_srt_split.py`,
  `test_payload_builder.py`, `test_provider_registry.py`.

## Phase 2 — Footage + Render

Goal: turn the narration bundle into a finished mp4 via
MoneyPrinterTurbo.

Pending (placeholders shipped, empty body):

- `src/scene_planner.py` — `raw_content JSON → scene_json`. Bridges
  rough idea into a script the validator accepts.
- `src/asset_selector.py` — pick stock footage / images / generated
  visuals per scene given narration + duration.
- `src/footage_analyzer.py` — analyze candidate clips so the selector
  can match intent.
- `src/payload_builder.py` (expand) — produce the actual
  MoneyPrinterTurbo `POST /api/v1/videos` body.
- `src/moneyprinter_client.py` — submit job, poll, download mp4.
- `src/render_batch.py` — iterate over scripts and orchestrate Phase 1
  + Phase 2 for each.
- `presets/style_presets.json` + `presets/voice_presets.json` — split
  the current `tts_profiles.json` into reusable building blocks.

## Phase 3 — QA + tooling (later)

- Word-precise SRT timing via Edge TTS WordBoundary events.
- WAV concat across providers via PCM transcoding (no ffmpeg) — needed
  if mixed-format fallback ever lands.
- LLM script review hook (not auto-posting).
- Run-snapshot history under `outputs/{video_id}/runs/{timestamp}/`.

## Out of scope (binding from AGENTS.md / handoff §19)

- Cloud, auth, DB, billing dashboard.
- Upload automation / TikTok publishing.
- Modifying `vendor/MoneyPrinterTurbo`.
- Multi-user features.
