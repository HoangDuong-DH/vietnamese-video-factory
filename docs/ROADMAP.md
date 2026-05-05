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

## Phase 2.0 — MoneyPrinterTurbo render (DONE)

Goal: one command from script → mp4.

Done:

- `src/moneyprinter_client.py` — HTTP client (submit / poll /
  download). Connection errors, task failure, timeout all surface as
  `MoneyPrinterError` with actionable hints.
- `src/payload_builder.build_task_video_request` — builds the real
  `POST /api/v1/videos` body. Sets `custom_audio_file` to our Phase 1
  narration so MoneyPrinterTurbo skips its own TTS. Derives
  `video_terms` from `script.search_keywords` or title.
- `src/render.py` — orchestrator. Builds payload → submits → polls →
  downloads mp4 to `outputs/{vid}/latest/video.mp4`. Updates
  `workflow_state.json` with every step.
- `src/cli.py` — `run --render` chains Phase 1 + Phase 2; `run
  --render-dry-run` builds the payload without POSTing; standalone
  `render` subcommand re-renders an existing bundle.
- `src/validators.py` — accepts optional `search_keywords` field on
  the script (list or comma-separated string).
- `ui/app.py` — Pipeline tab gets a "Phase 2 — Render" expander;
  Outputs tab plays the rendered mp4 inline.
- Tests: `test_moneyprinter_client.py`, expanded
  `test_payload_builder.py`. 37 pass + 1 Phase 2.x skip.

Caveats:

- `custom_audio_file` disables MoneyPrinterTurbo's subtitle burning
  per its schema. Our `subtitles.srt` ships in the bundle for
  separate use; mux later via ffmpeg if needed.
- MoneyPrinterTurbo needs Pexels / Pixabay key in *its own*
  `config.toml` for `video_source: pexels|pixabay`. Use
  `--video-source local` + a local footage folder if you can't get a
  key.

## Phase 2.1 — Scene planner (PENDING)

`src/scene_planner.py`: `plan_scenes_from_raw(raw_content) -> dict`.
Use Gemini for cheap LLM call. Source: `inputs/raw_contents.jsonl`.

## Phase 2.2 — Direct asset selection (PENDING)

`src/asset_selector.py` + `src/footage_analyzer.py`. Override
MoneyPrinterTurbo's footage choice with a Pexels API call we control,
plus optional shot/object analysis. Useful when MoneyPrinterTurbo's
selection misses on Vietnamese-specific subjects.

## Phase 2.3 — Batch render (PENDING)

`src/render_batch.py`: iterate over `inputs/scripts/*.json` and run
the full Phase 1 + Phase 2 chain with throttle.

## Phase 3 — Presets / split + UX (PENDING)

- `presets/style_presets.json` + `presets/voice_presets.json` — split
  current `tts_profiles.json` into reusable building blocks.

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
