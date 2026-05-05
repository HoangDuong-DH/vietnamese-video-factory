# QC checklist

Before treating a `outputs/{video_id}/latest/` bundle as ready for
downstream rendering, verify each box.

## Script

- [ ] `inputs/scripts/<video_id>.json` validates: `python -m src.cli run <script> --only validate`.
- [ ] All scene narrations are non-empty, well-punctuated, and use
      proper Vietnamese diacritics.
- [ ] `duration_hint_seconds` values are realistic (≥ 1.5s per
      sentence; total within target video length).
- [ ] `tts_profile` is one of the registered profiles in
      `config/tts_profiles.json`.

## Narration audio

- [ ] `outputs/{video_id}/latest/scenes/*.{wav,mp3}` exist for every
      scene in the script.
- [ ] Concatenated `narration.{wav,mp3}` exists OR
      `tts.concat_skipped_reason` in `metadata.json` explains why
      (mixed formats is a known case).
- [ ] `metadata.json:tts.scenes[].duration_seconds` is populated
      (not null) — empty values mean SRT timing fell back to estimates.
- [ ] Listen to at least the first and last scene. Voice clarity,
      pacing, no audible glitches.

## Subtitles

- [ ] `subtitles.srt` exists.
- [ ] No subtitle line splits a Vietnamese compound noun mid-pair
      (`kỳ vọng`, `hạnh phúc`, `phần thưởng`, `tận hưởng`, etc.).
- [ ] Last subtitle's end time ≈ narration audio total duration
      (mismatch > 0.5s suggests cache vs audio drift).
- [ ] Each subtitle line fits in
      `app_config.json:subtitle.max_chars_per_line *
      max_chars_tolerance` (default 42 × 1.35 = 56 chars).

## Workflow / cost / errors

- [ ] `workflow_state.json:status == "completed"`.
- [ ] No step has `status: failed` in the steps list.
- [ ] `cost_report.json:summary.estimated_cost` is reasonable for the
      character count + provider used.
- [ ] If any scene reports `cache_hit: true`, the
      `cache/cache_index.json` entry matches the expected
      voice/model/style — i.e. nothing stale.

## Export bundle

- [ ] `exports/moneyprinter/manifest.json` and `payload.json` exist.
- [ ] `payload.json:_schema == "moneyprinter-skeleton-v1"`.
- [ ] All paths in `payload.json` resolve to files that actually exist.

## Repo hygiene

- [ ] No `.env` committed.
- [ ] No generated mp4/wav/mp3 committed (gitignored).
- [ ] No edits to `vendor/`.
- [ ] `pytest -q` is green.
- [ ] `python -m src.cli doctor` is green (warnings on
      `invalid_api_key` for Google when no key is acceptable).

## Phase 2 readiness (when applicable)

- [ ] `payload.json:scene_audio_paths` length matches scene count.
- [ ] Each scene has a non-null `duration_seconds`.
- [ ] Total duration in payload matches downstream-rendered video
      length within ±1s.
