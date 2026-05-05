# Human-in-the-loop review

The pipeline is designed to never spend API budget without your
explicit go-ahead — when you ask for it.

## CLI

```bash
python src.cli run inputs/scripts/video_001.json --review
```

Flow:

1. Validate the script (always).
2. Print scene summary (title, scenes, language, profile, hinted duration).
3. Prompt: `Proceed with the rest of the pipeline? [y/N]`.
4. Generate narration text + SRT (no API calls yet).
5. Resolve TTS profile, compute cache key, check cache.
6. Print TTS plan (provider, model, voice, character count, cache status).
7. Prompt: `Proceed with TTS generation? [y/N]` (or "Cache hit — reuse cached audio?" if cached).
8. Generate audio.
9. Write metadata + cost report.

Default for every prompt is **N**. A blank Enter aborts.

## Non-interactive

```bash
python src.cli run inputs/scripts/video_001.json --review --yes
python src.cli run inputs/scripts/video_001.json --yes
```

`--yes` answers every prompt with "yes" — useful for cron / batch jobs
once you trust the pipeline.

## What gets recorded

Every approval and every attempt (success or failure) is recorded in
`outputs/{video_id}/latest/workflow_state.json`. The Streamlit UI surfaces this
file in real time so a teammate can watch progress without poking the
terminal.

## When to use review mode

- First time you run a new script.
- After editing the style prompt of a profile.
- After upgrading the SDK (response shape can drift).
- When iterating on voice choice — review lets you stop before the
  paid call if you realize the profile is wrong.

When to skip review mode:

- Re-renders that you expect to be cache hits.
- Batch jobs with stable scripts.
