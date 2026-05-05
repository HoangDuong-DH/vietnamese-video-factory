# TTS guide

## Profiles

A profile bundles `(provider, model, voice_name, style)` under a name.
Defined in `config/tts_profiles.json`. The `style` field is a Vietnamese
natural-language instruction that the Gemini TTS model uses to color
delivery. It has no effect on Edge TTS (Edge ignores it).

The script's `tts_profile` field selects one. CLI flag `--tts-profile`
overrides that. Direct fields on the script (`voice_name`, `model`,
etc.) override the corresponding profile fields.

## Built-in profiles

| Name               | Provider          | Voice               | Style summary                       |
|--------------------|-------------------|---------------------|-------------------------------------|
| `vn_male_tiktok`   | google_ai_studio  | Achird              | Young male, natural, TikTok pace.   |
| `vn_female_tiktok` | google_ai_studio  | Sulafat             | Young female, friendly, TikTok pace.|
| `vn_safe_backup`   | edge_tts          | vi-VN-NamMinhNeural | Free fallback, neutral male.        |
| `vn_female_backup` | edge_tts          | vi-VN-HoaiMyNeural  | Free fallback, neutral female.      |

## Adding a new profile

Edit `config/tts_profiles.json`:

```json
"vn_calm_documentary": {
  "provider": "google_ai_studio",
  "model": "gemini-2.5-pro-preview-tts",
  "voice_name": "Charon",
  "style": "Đọc tiếng Việt giọng nam trầm, chậm rãi, có không gian, cảm giác phim tài liệu. Giảm cảm xúc, tăng độ rõ và độ tin cậy."
}
```

Then either set `"tts_profile": "vn_calm_documentary"` in the script,
or pass `--tts-profile vn_calm_documentary` on the CLI.

## Listening to voices before committing

```bash
python -m src.cli voices
```

Renders one short Vietnamese sample per enabled voice into
`output/_voice_samples/`.

## Style prompt tips (Gemini)

- Do specify language (`Đọc tiếng Việt giọng ...`).
- Do specify pace, audience, and tone (`tốc độ vừa nhanh, phù hợp video TikTok`).
- Don't try to embed SSML — Gemini takes a free-form natural-language style.
- Don't include the narration text in the style. The pipeline already
  joins them.
