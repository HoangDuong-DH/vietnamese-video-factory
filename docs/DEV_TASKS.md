# Dev tasks

## Open (Phase 1 polish)

- [ ] Add a `pyproject.toml` so the project is `pip install -e .`-able
      and the CLI entry can be `vvf` instead of `python -m src.cli`.
- [ ] Optional: log structured events to `logs/run-<timestamp>.jsonl`
      in addition to `workflow_state.json`.
- [ ] Optional: implement word-precise SRT alignment using Edge TTS
      `WordBoundary` events that the `edge_tts_provider` already collects.
- [ ] Smoke test on Windows + Linux + Mac — only Windows verified so far.

## Phase 2.0 (DONE)

- [x] `src/moneyprinter_client.py` — HTTP client. submit / poll /
      download with proper error kinds.
- [x] `src/payload_builder.build_task_video_request` — full POST body.
- [x] `src/render.py` — orchestrator (build payload → submit → poll →
      download → state).
- [x] `src/cli.py` — `run --render` / `run --render-dry-run` /
      standalone `render` subcommand.
- [x] `src/validators.py` — accept `search_keywords`.
- [x] Streamlit UI: Pipeline tab render expander; Outputs tab plays
      mp4.

## Open (Phase 2.1 — Scene planner)

- [ ] `src/scene_planner.py`: `plan_scenes_from_raw(raw_content) -> dict`
      that produces a valid scene_json. Use `inputs/raw_contents.jsonl`
      as input source. Use Gemini for cheap LLM call.
- [ ] `tests/test_scene_planner.py`: round-trip a raw_content into a
      valid script.
- [ ] Streamlit: "from raw idea" button in Script Editor.

## Open (Phase 2.2 — Direct asset selection)

- [ ] `src/asset_selector.py`: define `AssetPick` dataclass + Pexels
      API client (we control, not via MoneyPrinterTurbo).
- [ ] `src/footage_analyzer.py`: optional shot/object analysis when
      the selector reports low confidence.
- [ ] Wire into render flow: build local-source payload with
      `video_materials: [...]` instead of trusting MoneyPrinterTurbo's
      Pexels search.
- [ ] Tests: mock Pexels HTTP fixture.

## Open (Phase 2.3 — Batch render)

- [ ] `src/render_batch.py`: iterate over `inputs/scripts/*.json` and
      orchestrate Phase 1 + Phase 2 sequentially with throttle +
      per-script `--review`-style allowlist.

## Open (Phase 3)

- [ ] `presets/voice_presets.json` + `presets/style_presets.json`:
      decompose `config/tts_profiles.json` into mix-and-match presets.
- [ ] Word-precise SRT alignment using Edge TTS `WordBoundary` events
      (already captured by `edge_tts_provider`).
- [ ] Run-history under `outputs/{video_id}/runs/{timestamp}/` with
      `latest/` as symlink/copy.

## Tests to add when implementing

- [ ] `test_scene_planner.py`: round-trip a raw_content into a valid
      script.
- [ ] `test_payload_builder.py` (expand): exercises the full
      MoneyPrinterTurbo body, not just the skeleton.
- [ ] `test_moneyprinter_client.py`: against a recorded HTTP fixture.
