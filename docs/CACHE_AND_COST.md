# Cache and cost

## Cache key

```text
sha256(json({
  provider, model, voice_name, voice_style, text, language
}, sort_keys=true))
```

If any of those fields change, the cache key changes, and the next run
will hit the provider. If they're identical to a previous run, the
pipeline reuses the cached audio file and the provider is not called.

## Per-scene caching

Each scene is cached independently, keyed by its own narration text.
Re-running a script after editing one scene only re-renders that scene.
Two scenes with identical text in the same script (or across different
scripts!) share one cache entry.

## Files

- `cache/tts/{cache_key}.{wav|mp3}` — actual audio.
- `cache/cache_index.json` — metadata index keyed by cache_key.
  Includes `duration_seconds` so SRT timing is accurate even on cache
  hits where we can't probe the audio (MP3).

Index entry shape:

```json
{
  "<cache_key>": {
    "type": "tts",
    "provider": "google_ai_studio",
    "model": "gemini-2.5-flash-preview-tts",
    "voice_name": "Achird",
    "voice_style": "Đọc bằng tiếng Việt giọng nam ...",
    "language": "vi-VN",
    "text_hash": "...",
    "file": "cache/tts/<cache_key>.wav",
    "created_at": "2026-05-05T10:00:00",
    "used_count": 3,
    "estimated_cost_saved": 0.0
  }
}
```

## CLI flags

| Flag           | Behavior                                                  |
|----------------|-----------------------------------------------------------|
| `--use-cache`  | Default. Reuse cached audio if present; save new results. |
| `--no-cache`   | Skip lookup; still save new results to cache.             |
| `--force-tts`  | Bypass cache entirely — no read, no write.                |

`--force-tts` dominates `--use-cache`. Use it when you suspect the
cached file is bad (e.g. truncated audio).

## Cost report

`outputs/{video_id}/latest/cost_report.json` is written after every TTS run:

```json
{
  "video_id": "video_001",
  "tts": {
    "provider": "google_ai_studio",
    "model": "gemini-2.5-flash-preview-tts",
    "voice_name": "Achird",
    "character_count": 842,
    "cache_hit": false,
    "request_count": 1,
    "estimated_cost_level": "medium"
  },
  "cache": {
    "cache_key": "abc123",
    "reused": false
  },
  "notes": [
    "Exact provider billing is not calculated in MVP."
  ]
}
```

`estimated_cost` is computed from per-model `pricing` in
`providers.json`:

```
cost = (character_count / pricing.input_chars_per_unit) * pricing.input_unit_price
```

Set `pricing.input_unit_price = 0.0` to mark a model as free (e.g.
Edge TTS). Prices in code are intentionally absent — provider pricing
drifts; keep the source of truth in JSON.

`estimated_cost_level` is the qualitative tag (`free` / `low` /
`medium` / `high`) for human eyes — useful when actual pricing isn't
configured yet.

## Cache CLI

```bash
python -m src.cli cache stats
python -m src.cli cache list
python -m src.cli cache show <key-prefix>
python -m src.cli cache prune --older-than 30      # days
python -m src.cli cache prune --keep-size-mb 500   # LRU prune
python -m src.cli cache clear --yes                # nuke everything
```

The Streamlit `Cache` tab exposes the same operations with a UI.

## Tips

- **Iterating on a script's wording?** Cache miss every time —
  acceptable cost.
- **Iterating on a video's visuals?** The narration is unchanged; the
  cache will reuse audio for free.
- **Switched profiles for an A/B test?** Each profile has its own cache
  entry, so going back to the first profile is free again.
