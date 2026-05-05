# CLAUDE.md — guidance for AI assistants working in this repo

This is a **local-first Vietnamese short-form video pipeline**. Phase 1
(narration) is implemented; Phase 2 (footage selection + MoneyPrinter
HTTP client) is intentionally stubbed.

## Repository layout

- `src/` — all code. Run as `python -m src.cli <subcommand> ...`.
  - `src/core/` — cross-cutting utilities (paths, audio, cache, state, cost).
  - `src/narration/` — Phase 1 TTS pipeline.
    - `src/narration/providers/` — self-registering plugins. **Add a new
      provider by dropping a file here**, not by editing a dispatch
      function.
  - `src/exporters/` — bundle exporters for downstream tools.
  - Top-level `src/*.py` files are the scaffold from `AGENTS.md`. Phase 2
    files (`asset_selector`, `footage_analyzer`, `moneyprinter_client`,
    `render_batch`, `scene_planner`) are intentional placeholders —
    leave them alone unless implementing Phase 2.
- `config/` — `app_config.json`, `providers.json`, `tts_profiles.json`,
  `fallback_rules.json`. Source of truth for everything tunable.
- `inputs/scripts/*.json` — one script per video.
- `outputs/{video_id}/latest/` — every artifact for a video. Always
  written to `latest/`; future versions may also keep timestamped runs.
- `cache/tts/` + `cache/cache_index.json` — TTS cache, keyed by
  `sha256(provider, model, voice, style, text, language)`.
- `vendor/` — gitignored. **Do not edit.** `MoneyPrinterTurbo` lives at
  `D:/vietnamese-video-factory/MoneyPrinterTurbo/` (sibling repo).

## Doing work here

**Default to config-driven changes.** A new model, voice, or pricing
update is a JSON edit, not a Python edit. If you find yourself adding
an `if provider_id == ...` branch, you're solving the wrong problem —
add a plugin under `src/narration/providers/` instead.

**Never delete the Phase 2 scaffolds.** They're contractual filenames
from `AGENTS.md`. Phase 1 docs explain what each will do; deleting them
breaks downstream expectations.

**Output paths must always be `outputs/{video_id}/latest/...`.**
That's the contract with downstream tools. Don't introduce per-run
timestamp paths without also keeping the `latest/` snapshot.

**Vietnamese subtitle splitting must respect compound nouns.**
If you change `src/core/srt_split.py`, the test
`tests/test_srt_split.py::test_compound_noun_kept_together` is the
canary. "kỳ vọng", "hạnh phúc" must never split mid-pair.

## Running things

```bash
python -m src.cli doctor                                      # before any TTS work
python -m src.cli run inputs/scripts/video_001.json --review  # review mode
streamlit run ui/app.py                                       # local UI on 8501
pytest -q                                                     # all tests
```

## Known constraints (binding from AGENTS.md)

- No cloud, no auth, no DB.
- No upload automation.
- No modification of `vendor/MoneyPrinterTurbo`.
- No commit of generated media or `.env`.
- Stay in this repo.

## Phase boundary

Phase 1 stops at the moment the **MoneyPrinter export bundle** is
written. Anything that calls a render API, picks footage, or composes
video belongs to Phase 2 — don't smuggle it into narration code.
