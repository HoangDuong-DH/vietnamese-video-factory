# Vietnamese Video Factory

Local-first pipeline for Vietnamese short-form video production
(TikTok, Reels, Shorts).

```
inputs/scripts/*.json   →   outputs/{video_id}/latest/{narration, scenes, subtitles, metadata, ...}
                        →   outputs/{video_id}/latest/exports/moneyprinter/
                        →   (Phase 2)  MoneyPrinterTurbo render → final mp4
```

**Phase 1** ships the narration vertical slice:
script JSON → narration audio (per-scene + concatenated) →
SubRip subtitles → metadata + cost report.

**Phase 2.0** chains MoneyPrinterTurbo: real `POST /api/v1/videos`,
poll, download mp4. One command end-to-end:
`python -m src.cli run <script> --render`. See
[docs/RENDER.md](docs/RENDER.md) for details and caveats.

Phases 2.1–2.3 (scene planner, direct asset selection, batch render)
still pending — see [docs/ROADMAP.md](docs/ROADMAP.md).

## What you get from Phase 1

For every script under `inputs/scripts/*.json`, the pipeline produces:

```
outputs/<video_id>/latest/
├── script.normalized.json
├── narration.txt
├── narration.<wav|mp3>            # concatenated single track
├── scenes/
│   ├── s1.<wav|mp3>               # per-scene audio (cache hit/miss is per scene)
│   ├── s2.<wav|mp3>
│   └── ...
├── subtitles.srt                  # timed against real audio durations
├── metadata.json
├── cost_report.json               # real cost from per-model pricing
├── workflow_state.json            # every step + every TTS attempt
└── exports/
    └── moneyprinter/
        ├── manifest.json
        └── payload.json           # Phase 1: skeleton; Phase 2: full POST body
```

## Quick start

```bash
pip install -r requirements.txt
cp .env.example .env
# edit .env and add GEMINI_API_KEY (optional — Edge TTS is keyless)

python -m src.cli doctor                                      # preflight
python -m src.cli run inputs/scripts/video_001.json --review  # full pipeline
streamlit run ui/app.py                                       # local control panel
pytest -q                                                     # tests
```

## CLI

```bash
# pipeline (Phase 1)
python -m src.cli run <script>
python -m src.cli run <script> --review --yes
python -m src.cli run <script> --use-cache | --no-cache | --force-tts
python -m src.cli run <script> --tts-profile vn_female_tiktok
python -m src.cli run <script> --skip-tts
python -m src.cli run <script> --only validate | narration | srt | tts | all
python -m src.cli run <script> --no-exports

# render (Phase 2.0 — MoneyPrinterTurbo)
python -m src.cli run <script> --render
python -m src.cli run <script> --render-dry-run
python -m src.cli render <script>                            # re-render existing bundle
python -m src.cli render <script> --video-aspect 9:16
python -m src.cli render <script> --video-source pexels
python -m src.cli render <script> --video-terms "brain,dopamine,reward"
python -m src.cli render <script> --moneyprinter-url http://127.0.0.1:8080

# diagnostics + maintenance
python -m src.cli doctor              # check env, configs, providers, profiles
python -m src.cli doctor --live       # also do a live round-trip per provider
python -m src.cli voices              # render a sample for every enabled voice

# cache
python -m src.cli cache stats
python -m src.cli cache list
python -m src.cli cache show <key-prefix>
python -m src.cli cache prune --older-than 30
python -m src.cli cache prune --keep-size-mb 500
python -m src.cli cache clear --yes
```

## Streamlit UI

```bash
streamlit run ui/app.py
```

Tabs:

- **Pipeline** — pick a script + profile, render single stages or full
  pipeline. Live per-scene progress.
- **Voice Tester** — render any voice/style without writing a script.
- **Cache** — browse entries, prune by age/size, clear.
- **Outputs** — file browser per video. Plays per-scene + concatenated
  audio, shows SRT, shows cost report, shows the MoneyPrinter export.

## Architecture

```
src/
├── cli.py                       # entry point: python -m src.cli ...
├── validators.py                # script JSON validation
├── payload_builder.py           # MoneyPrinterTurbo payload skeleton
├── core/                        # cross-cutting: paths, audio, cache, state, cost
│   ├── paths.py
│   ├── audio.py
│   ├── srt_split.py             # Vietnamese-aware subtitle splitter
│   ├── cache_manager.py         # sha256-keyed TTS cache
│   ├── cost_tracker.py
│   └── workflow_state.py
├── narration/                   # Phase 1: TTS pipeline
│   ├── pipeline.py              # end-to-end orchestration
│   ├── extract.py               # narration text extraction
│   ├── srt.py                   # subtitle generation
│   ├── tts.py                   # high-level TTS step (per-scene + concat)
│   ├── provider_manager.py      # profile resolution, retry, fallback
│   ├── review.py                # human-in-loop CLI prompts
│   └── providers/               # self-registering plugins
│       ├── base.py
│       ├── google_ai_studio.py
│       └── edge_tts_provider.py
├── exporters/
│   └── moneyprinter.py          # writes exports/moneyprinter/ bundle
│
├── asset_selector.py            # Phase 2 placeholder
├── footage_analyzer.py          # Phase 2 placeholder
├── moneyprinter_client.py       # Phase 2 placeholder
├── render_batch.py              # Phase 2 placeholder
└── scene_planner.py             # Phase 2 placeholder

config/
├── app_config.json              # defaults (subtitle width, output dirs, etc.)
├── providers.json               # providers, models, audio shape, prompt templates, pricing
├── tts_profiles.json            # named (provider, model, voice, style) bundles
└── fallback_rules.json          # which errors retry / which stop

inputs/
├── scripts/
│   └── video_001.json           # one file per video
└── raw_contents.jsonl           # Phase 2: raw ideas → scene_planner → scripts

ui/app.py                        # Streamlit control panel
docs/                            # see below
tests/                           # pytest
vendor/                          # gitignored — MoneyPrinterTurbo stays out of this repo
```

## Documentation

- [docs/ROADMAP.md](docs/ROADMAP.md) — Phase plan
- [docs/RENDER.md](docs/RENDER.md) — Phase 2.0 render via MoneyPrinterTurbo
- [docs/DEV_TASKS.md](docs/DEV_TASKS.md) — current dev backlog
- [docs/SCRIPT_SCHEMA.md](docs/SCRIPT_SCHEMA.md) — script JSON shape
- [docs/PROVIDER_CONFIG.md](docs/PROVIDER_CONFIG.md) — providers.json reference + adding plugins
- [docs/TTS_GUIDE.md](docs/TTS_GUIDE.md) — voice profiles & style prompts
- [docs/CACHE_AND_COST.md](docs/CACHE_AND_COST.md) — cache keying, pricing
- [docs/HUMAN_IN_LOOP.md](docs/HUMAN_IN_LOOP.md) — `--review` mode
- [docs/QC_CHECKLIST.md](docs/QC_CHECKLIST.md) — pre-publish checklist
- [docs/PROMPTS.md](docs/PROMPTS.md) — prompt library
- [docs/SYSTEM_HANDOFF.md](docs/SYSTEM_HANDOFF.md) — migration notes

## Constraints (from AGENTS.md)

- No `vendor/` modifications.
- No API keys / `.env` committed.
- No generated media committed (gitignored).
- No auto-posting / upload automation.
- MoneyPrinterTurbo is **not** modified — we wrap it.

Phase 1 honors these. The `outputs/` and `cache/` directories are
gitignored.
