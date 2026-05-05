# Dev tasks

## Open (Phase 1 polish)

- [ ] Add a `pyproject.toml` so the project is `pip install -e .`-able
      and the CLI entry can be `vvf` instead of `python -m src.cli`.
- [ ] Optional: log structured events to `logs/run-<timestamp>.jsonl`
      in addition to `workflow_state.json`.
- [ ] Optional: implement word-precise SRT alignment using Edge TTS
      `WordBoundary` events that the `edge_tts_provider` already collects.
- [ ] Smoke test on Windows + Linux + Mac — only Windows verified so far.

## Open (Phase 2 — when starting that phase)

- [ ] `src/scene_planner.py`: `plan_scenes_from_raw(raw_content) -> dict`
      that produces a valid scene_json. Use `inputs/raw_contents.jsonl`
      as input source.
- [ ] `src/asset_selector.py`: define the `AssetPick` dataclass and
      a pluggable selector (Pexels / generated / local folder).
- [ ] `src/footage_analyzer.py`: optional shot/object analysis; only
      invoke when the selector reports low confidence.
- [ ] `src/payload_builder.py`: expand from skeleton into the real
      MoneyPrinterTurbo POST body. Reuse the same file — keep the
      Phase 1 skeleton accessible via a feature flag.
- [ ] `src/moneyprinter_client.py`: HTTP client. Use `MONEYPRINTER_API_URL`
      from `.env`. Implement submit / poll / download.
- [ ] `src/render_batch.py`: iterate over `inputs/scripts/*.json` and
      orchestrate Phase 1 + Phase 2 sequentially with throttle.
- [ ] `presets/voice_presets.json` + `presets/style_presets.json`:
      decompose `config/tts_profiles.json` into mix-and-match presets.

## Tests to add when implementing

- [ ] `test_scene_planner.py`: round-trip a raw_content into a valid
      script.
- [ ] `test_payload_builder.py` (expand): exercises the full
      MoneyPrinterTurbo body, not just the skeleton.
- [ ] `test_moneyprinter_client.py`: against a recorded HTTP fixture.
