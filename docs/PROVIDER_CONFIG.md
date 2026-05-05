# Provider configuration

All TTS providers are declared in `config/providers.json`. Nothing in
Python hardcodes a model id, voice, audio shape, prompt template, or
price — the orchestrator reads this file at runtime.

## File shape

```json
{
  "tts_providers": {
    "<provider_id>": {
      "enabled": true,
      "api_key_env": "GOOGLE_API_KEY",
      "default_model": "<model_id>",
      "module": "tools.providers.<plugin_module>",
      "request": {
        "timeout_seconds": 60,
        "max_retries_per_call": 3,
        "retry_backoff_seconds": [1, 2, 4]
      },
      "models": [
        {
          "id": "<model_id>",
          "label": "Human-readable name",
          "supports_vietnamese": true,
          "output_format": "wav",
          "audio": {
            "sample_rate": 24000,
            "channels": 1,
            "sample_width_bytes": 2
          },
          "prompt_template": "{style}\n\n{text}",
          "estimated_cost_level": "medium",
          "pricing": {
            "currency": "USD",
            "input_chars_per_unit": 1000000,
            "input_unit_price": 10.0,
            "output_chars_per_unit": 1000000,
            "output_unit_price": 0.0
          }
        }
      ],
      "voices": ["VoiceA", "VoiceB"]
    }
  }
}
```

| Field                                | Notes                                                                           |
|--------------------------------------|---------------------------------------------------------------------------------|
| `enabled`                            | If `false`, the orchestrator skips the provider entirely.                       |
| `api_key_env`                        | Env var name to look up. `null` for keyless providers (e.g. Edge TTS).          |
| `default_model`                      | Used when a profile doesn't pin a model.                                        |
| `module`                             | Python import path of the plugin. Optional if discovery already loaded it.      |
| `request.max_retries_per_call`       | Inner retry: how many times the orchestrator retries one provider call before fall-over. |
| `request.retry_backoff_seconds`      | Sleep schedule between inner retries.                                           |
| `models[].audio.sample_rate`         | Used by the Google plugin to wrap PCM into WAV. Hint to other plugins.          |
| `models[].audio.channels` / `sample_width_bytes` | Same — passed through to whatever the plugin needs.                |
| `models[].prompt_template`           | What we send to the provider. Tokens: `{style}`, `{text}`, `{voice}`, `{language}`. |
| `models[].pricing.input_unit_price`  | Cost in `currency` per `input_chars_per_unit` characters. `0.0` = free.         |
| `models[].estimated_cost_level`      | Qualitative tag (`free`/`low`/`medium`/`high`) for human eyes.                  |

## Currently supported providers

### `google_ai_studio` (Gemini TTS) — `src/narration/providers/google_ai_studio.py`
- Requires `GOOGLE_API_KEY`.
- Models: `gemini-2.5-flash-preview-tts`, `gemini-2.5-pro-preview-tts`.
- Output: PCM (24 kHz mono 16-bit by default), wrapped to WAV.
- `prompt_template` honored — that's how the natural-language style
  prompt reaches the model.

### `edge_tts` (Microsoft Edge TTS) — `src/narration/providers/edge_tts_provider.py`
- No API key.
- Models: `edge-tts` (only).
- Output: MP3.
- Voices for Vietnamese: `vi-VN-HoaiMyNeural`, `vi-VN-NamMinhNeural`.
- `prompt_template` is `{text}` — Edge TTS doesn't take a style prompt.
  The style still factors into the cache key, so changing `style`
  invalidates the cache as expected.
- Word/sentence boundary events are captured during streaming and used
  to derive a real `duration_seconds` for SRT timing.

## Fallback rules

`config/fallback_rules.json` lists profiles to try in order:

```json
{
  "tts_fallback_order": [
    { "provider": "google_ai_studio", "profile": "vn_male_tiktok",   "max_retries": 2, "retry_delay_seconds": 3 },
    { "provider": "google_ai_studio", "profile": "vn_female_tiktok", "max_retries": 1, "retry_delay_seconds": 3 },
    { "provider": "edge_tts",         "profile": "vn_safe_backup",   "max_retries": 1, "retry_delay_seconds": 1 }
  ],
  "fallback_on_errors": ["quota_exceeded", "rate_limit", "timeout",
                         "model_unavailable", "empty_audio", "invalid_response"],
  "do_not_fallback_on_errors": ["invalid_api_key", "invalid_script", "missing_required_field"]
}
```

The orchestrator:

1. Always tries the user-selected profile first (script's
   `tts_profile`, or `--tts-profile` flag).
2. On a retryable error, retries inside the same provider per
   `request.max_retries_per_call` and `request.retry_backoff_seconds`.
3. If still failing, walks `tts_fallback_order` for any profile not
   already tried, applying its `max_retries` and `retry_delay_seconds`
   at the chain level.
4. Stops immediately on a non-retryable error (e.g.
   `invalid_api_key`).

Errors are classified by the SDK exception message — see each
provider plugin's `_classify` helper.

## Adding a new provider

1. Create `src/narration/providers/my_provider.py`:

   ```python
   from .base import TTSProvider, TTSResult, TTSError

   class MyProvider(TTSProvider):
       id = "my_provider"

       def preflight(self) -> None:
           super().preflight()
           # check SDK importable etc.

       def generate(self, *, model_config, profile, text, language) -> TTSResult:
           prompt = self.render_prompt(model_config=model_config, profile=profile, text=text)
           # ... call SDK, get audio bytes ...
           return TTSResult(
               audio_bytes=audio_bytes,
               extension="wav",
               sample_rate=24000,
               channels=1,
               duration_seconds=...,
           )
   ```

2. Add a stanza under `tts_providers.my_provider` in `providers.json`:
   `module`, `models`, `voices`, `request`.
3. Optionally add a profile in `tts_profiles.json` and an entry in
   `fallback_rules.json`.

The registry auto-discovers the plugin via `src/narration/providers/__init__.py`,
so there is no central dispatch list to edit.
