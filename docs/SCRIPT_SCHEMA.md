# Script schema

Scripts live under `scripts/*.json`. The validator
(`tools/validate_script.py`) loads the file, checks required fields,
fills defaults from `config/app_config.json`, and writes a normalized
copy to `outputs/{video_id}/latest/script.normalized.json`.

## Required top-level fields

| Field         | Type   | Notes                                        |
|---------------|--------|----------------------------------------------|
| `video_id`    | string | Used as the output directory name.           |
| `title`       | string | Human title (shown in UI/metadata).          |
| `scenes`      | array  | At least one scene.                          |

## Optional top-level fields

| Field         | Type   | Default                              |
|---------------|--------|--------------------------------------|
| `language`    | string | `app_config.json:default_language`   |
| `tts_profile` | string | `app_config.json:default_tts_profile`|

### Script-level overrides (rare, but supported)

These bypass the profile registry. Use only when you really do want
this script to deviate from any registered profile.

| Field        | Effect                                          |
|--------------|-------------------------------------------------|
| `provider`   | Force a specific provider id.                   |
| `model`      | Force a specific model id.                      |
| `voice_name` | Force a specific voice id.                      |
| `voice`      | Alias of `voice_name`.                          |
| `style`      | Override the natural-language style prompt.     |

## Scene schema

| Field                   | Type   | Notes                                                    |
|-------------------------|--------|----------------------------------------------------------|
| `id`                    | string | Optional. Auto-generated as `s1`, `s2`, ... if missing.  |
| `narration`             | string | Required. The text that will be spoken.                  |
| `duration_hint_seconds` | number | Optional. Drives SRT pacing. If 0/missing, we estimate.  |

## Example

```json
{
  "video_id": "video_001",
  "title": "Dopamine không phải hormone hạnh phúc",
  "language": "vi-VN",
  "tts_profile": "vn_male_tiktok",
  "scenes": [
    {
      "id": "s1",
      "narration": "Bạn vẫn nghĩ dopamine là hormone hạnh phúc đúng không? Sai rồi.",
      "duration_hint_seconds": 4.5
    },
    {
      "id": "s2",
      "narration": "Dopamine thật ra là hormone của sự kỳ vọng.",
      "duration_hint_seconds": 6.5
    }
  ]
}
```

## Validation behavior

`tools/validate_script.py` will refuse a script that is missing
`video_id`, `title`, or `scenes`, has an empty `scenes` list, or has any
scene with empty `narration`. The error message names the offending
field. The CLI returns exit code `2` on validation failure.
