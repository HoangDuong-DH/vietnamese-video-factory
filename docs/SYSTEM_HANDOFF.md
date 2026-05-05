# System handoff

This document captures decisions made during the Phase 1 build so the
next person doesn't have to re-derive them.

## Origin

- Initial scaffold: commit `eccb6fe` (2026-04-27) — empty file tree.
- Original handoff (`D:/video making/handoff.txt`) specified a separate
  `script-to-video-vn` MVP scope.
- Migration handoff (`D:/video making/bổ sung 2.txt`, 2026-05-05)
  decided to **fold that MVP into this repo** as the narration vertical
  slice rather than ship two projects.

## Phase 1 design choices

### Output path: `outputs/{video_id}/latest/...`
We always write to `latest/`. Future versions may also keep
`outputs/{video_id}/runs/{timestamp}/` but the contract with
downstream tools is **always look in `latest/`**.

### Per-scene rendering
Every scene renders to its own audio file under
`outputs/{video_id}/latest/scenes/`, then we concatenate to
`narration.<ext>`. Cache hit/miss is per-scene, so editing one scene
only re-renders that scene. Mixed-format runs (e.g. some scenes hit
Google, others fall back to Edge) skip the concat and leave per-scene
audio only.

### Provider plugin registry
Providers live under `src/narration/providers/<file>.py` and
self-register via `TTSProvider.__init_subclass__`. There is no central
dispatch list. Adding a new provider is a 2-step change: drop a Python
file, add a stanza to `config/providers.json`.

### Vietnamese-aware splitter
`src/core/srt_split.py` picks break points by priority: sentence end >
clause end > conjunction > whitespace. A line may exceed `max_chars`
up to `max_chars * tolerance` (default 1.35) if that lets us break at
a higher-priority point. This avoids splitting compound nouns like
"kỳ vọng", "hạnh phúc". `tests/test_srt_split.py` is the canary.

### Real audio durations drive SRT timing
Google TTS produces WAV — we probe duration from the header.
Edge TTS produces MP3 — we capture `SentenceBoundary`/`WordBoundary`
events during streaming and compute total duration from the last event
offset. Cached files store `duration_seconds` so re-runs from cache
still produce accurate SRT timing.

### Cache key
sha256 of `(provider, model, voice_name, voice_style, text, language)`.
Identical text in two different scripts shares one cache entry.
Profile change → new key. Style edit → new key.

### Cost report
Real numbers when `pricing.input_unit_price > 0` in
`config/providers.json`. Edge TTS is configured at $0; Google models
use the public API rates. Pricing lives in JSON, not Python — provider
prices drift; we don't want to chase them in code.

### Fallback policy
`config/fallback_rules.json`. Retryable errors
(`quota_exceeded`, `rate_limit`, `timeout`, `model_unavailable`,
`empty_audio`, `invalid_response`) advance the chain after retries.
Non-retryable errors (`invalid_api_key`, `invalid_script`,
`missing_required_field`) stop immediately. This is intentional: an
invalid Google API key should NOT silently bill you on Edge TTS — it
should yell at the user to fix `.env`.

### MoneyPrinter export = skeleton, not full payload
Phase 1 writes `outputs/{vid}/latest/exports/moneyprinter/payload.json`
in a custom shape (`_schema: moneyprinter-skeleton-v1`). It's a
manifest of paths, not a `POST /api/v1/videos` body. Phase 2 will
expand it.

## Things deliberately not built (per AGENTS.md / handoff §19)

- Cloud / auth / DB / billing dashboard.
- Upload automation.
- Multi-user.
- Modifications to `vendor/MoneyPrinterTurbo`.

If a future request asks for any of these, push back — the project
constraints are binding.

## Key file paths

- Entry point: `src/cli.py` (`python -m src.cli ...`).
- Streamlit: `ui/app.py`.
- Sample script: `inputs/scripts/video_001.json`.
- Cache: `cache/cache_index.json` + `cache/tts/`.
- Outputs: `outputs/{video_id}/latest/`.
- Configs: `config/{app_config,providers,tts_profiles,fallback_rules}.json`.

## Operational notes

- The CLI exits 0 on success; 2 on validation failure; 3 on profile
  resolution failure; 4 on TTS failure.
- Edge TTS has occasional "No audio was received" hiccups — handled
  by `request.max_retries_per_call: 3` with `[1, 2, 4]` backoff.
- The Streamlit app must be restarted after touching modules under
  `src/` — the file watcher reruns `ui/app.py` but doesn't always
  reload imported modules cleanly.

## Sibling repositories

- `D:/vietnamese-video-factory/MoneyPrinterTurbo/` — the upstream
  renderer (don't edit; Phase 2 calls it via HTTP).
