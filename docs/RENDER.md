# Render — Phase 2.0

Turn a Phase 1 bundle into a finished mp4 via MoneyPrinterTurbo.

## How it fits together

```
Phase 1 bundle:                          MoneyPrinterTurbo:
outputs/{vid}/latest/                    POST /api/v1/videos
  narration.{wav,mp3}     ─────────────► custom_audio_file = <abs path>
                                         video_subject = <title>
                                         video_terms = [<keywords>]
                                         video_aspect = "9:16"
                                         video_source = "pexels"
                                         ...
                                            │
                                            ▼
                                         GET /api/v1/tasks/{id}  (poll)
                                            │
                                            ▼  state=1 (COMPLETE)
                                         GET <video URL>  (download)
                                            │
                                            ▼
outputs/{vid}/latest/video.mp4   ◄────── final mp4
```

We do **not** generate footage ourselves — MoneyPrinterTurbo searches
Pexels/Pixabay using the keywords we send. We **do** ship our
pre-rendered narration audio to skip MoneyPrinterTurbo's TTS (which
would defeat Phase 1's per-scene cache and might not handle
Vietnamese as well).

## Prerequisites

1. **MoneyPrinterTurbo running**.
   Default URL: `http://127.0.0.1:8080`. Sibling repo at
   `D:/vietnamese-video-factory/MoneyPrinterTurbo/`. Start with
   `webui.bat` or `python main.py` per its README.
2. **Pexels (or Pixabay) API key** — only needed for online footage
   sources. Configure in **MoneyPrinterTurbo's own** `config.toml`,
   not in this repo. Key is free at <https://www.pexels.com/api/>.
   Skip if you only use `--video-source local`.
3. **Phase 1 bundle exists** for the target script — i.e.
   `outputs/{video_id}/latest/narration.{wav,mp3}` is present.

## CLI

### One-shot: Phase 1 + Phase 2 in one command

```bash
python -m src.cli run inputs/scripts/video_001.json --render
```

### Dry-run: build payload, don't submit

```bash
python -m src.cli run inputs/scripts/video_001.json --render-dry-run
# writes outputs/video_001/latest/exports/moneyprinter/task_video_request.json
```

### Render an existing bundle (no re-narration)

```bash
python -m src.cli render inputs/scripts/video_001.json
python -m src.cli render inputs/scripts/video_001.json --dry-run
```

### Common flags

```bash
--moneyprinter-url http://127.0.0.1:8080      # default; or env MONEYPRINTER_API_URL
--video-aspect 9:16                            # 9:16 (portrait) | 16:9 | 1:1
--video-source pexels                          # pexels | pixabay | local
--video-terms "dopamine,brain,science"         # override script-derived
--video-clip-duration 5                        # seconds per clip
--video-count 1                                # how many variants
--max-wait-seconds 1800                        # render timeout
```

## Streamlit UI

Tab **Pipeline** has a "Phase 2 — Render to mp4 via MoneyPrinterTurbo"
expander. Pick aspect / source / keywords, then either:

- **Build payload only (dry run)** — writes the request body without
  POSTing. Inspect to verify shape before spending render time.
- **Render now** — submits, polls (live progress bar), downloads mp4,
  plays it inline.

The **Outputs** tab shows the rendered mp4 with `st.video()` plus the
`task_video_request.json` body for inspection.

## Search keywords (`video_terms`)

MoneyPrinterTurbo uses `video_terms` to query Pexels/Pixabay. For
Vietnamese scripts you usually want **English** keywords because that's
what Pexels indexes against.

Two ways to set them, highest priority first:

1. **CLI flag**: `--video-terms "dopamine,brain,reward,tiktok"`.
2. **Script field**: add `"search_keywords": ["dopamine", "brain"]` to
   `inputs/scripts/<vid>.json`.

If neither is set, we extract terms from the title with a small
Vietnamese stopword list. This is best-effort — for production videos,
set explicit `search_keywords`.

## Subtitle caveat

Per MoneyPrinterTurbo's schema, when `custom_audio_file` is set, the
server **disables subtitle burning into the video** and ignores
`video_script`. Our `subtitles.srt` still ships in the bundle. Two
options to put subtitles on the rendered mp4:

1. **External SRT** — most editors / TikTok upload UIs accept an SRT
   alongside the mp4.
2. **ffmpeg mux** — `ffmpeg -i video.mp4 -i subtitles.srt -c copy
   -c:s mov_text out.mp4` (soft subs). For burned-in subs use
   `-vf "subtitles=subtitles.srt"` (no `-c copy`).

## Output paths

```
outputs/{video_id}/latest/
├── video.mp4                                # if video_count == 1
├── video-1.mp4, video-2.mp4, ...            # if video_count > 1
├── video.combined-1.mp4                     # combined variants if any
└── exports/moneyprinter/
    ├── manifest.json                        # phase, status, paths, task_id
    ├── payload.json                         # Phase 1 skeleton (legacy)
    └── task_video_request.json              # Phase 2 — actual POST body
```

## Errors you might hit

| `kind`           | Likely cause                                  | Hint |
|------------------|-----------------------------------------------|------|
| `connection`     | MoneyPrinterTurbo not running.                | Start it (`python main.py` in the MPT repo) or set `--moneyprinter-url`. |
| `http_status`    | Server returned 4xx/5xx.                      | Check MoneyPrinterTurbo logs. |
| `bad_response`   | Server returned non-JSON.                     | Probably an error page; check logs. |
| `submission`     | POST accepted but no task_id in body.         | Schema mismatch; pin MPT version. |
| `task_failed`    | Render task hit state=-1.                     | Check MPT logs — usually missing Pexels key, missing voice file, or ffmpeg issue. |
| `task_timeout`   | Polled past `--max-wait-seconds`.             | Render is slow on first run (downloads footage). Bump `--max-wait-seconds`. |
| `download`       | Couldn't fetch mp4 URL.                       | MPT's CDN/static path may have changed. |

All errors include a `hint` field shown in CLI / UI.

## Why we don't use MoneyPrinterTurbo's TTS

- Phase 1 has a sha256 cache keyed on
  `(provider, model, voice, style, text, language)`. Re-running a
  script after editing one scene only re-renders that scene — costs
  pennies on Gemini Flash, free on Edge.
- MoneyPrinterTurbo's TTS doesn't have this cache and would re-render
  every time, costing more and slower.
- Our pricing report shows real cost per character; theirs hides it.

That's why we always pass `custom_audio_file` and accept the subtitle
caveat. Phase 2.2 may add a path that bypasses MoneyPrinterTurbo's
subtitle-disable behavior (custom video assembly via ffmpeg) but it's
out of scope for 2.0.
