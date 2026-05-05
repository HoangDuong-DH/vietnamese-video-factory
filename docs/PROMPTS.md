# Prompt library

Style prompts that go into `config/tts_profiles.json:profiles[].style`.
Gemini TTS reads them; Edge TTS ignores the field but still uses it
in the cache key.

## Vietnamese — short-form (TikTok / Reels)

### Male, hooky
```
Đọc bằng tiếng Việt giọng nam trẻ, tự nhiên, rõ chữ, tốc độ vừa nhanh,
phù hợp video TikTok/Reels. Không đọc như phát thanh viên. Ngắt nghỉ
ngắn, nhấn nhẹ vào các cụm quan trọng.
```
Voice: `Achird` (Gemini) / `vi-VN-NamMinhNeural` (Edge fallback).

### Female, friendly
```
Đọc bằng tiếng Việt giọng nữ trẻ, rõ chữ, tự nhiên, thân thiện, hơi
nhanh, phù hợp video ngắn. Không quá kịch, không quá quảng cáo.
```
Voice: `Sulafat` (Gemini) / `vi-VN-HoaiMyNeural` (Edge fallback).

### Documentary / calm (Phase 2 candidate)
```
Đọc tiếng Việt giọng nam trầm, chậm rãi, có không gian, cảm giác phim
tài liệu. Giảm cảm xúc, tăng độ rõ và độ tin cậy.
```
Voice: `Charon` (Gemini Pro recommended).

## Style prompt rules

- DO say which language (`Đọc tiếng Việt ...`).
- DO specify pacing, audience, tone.
- DON'T embed SSML — Gemini takes free-form natural-language style.
- DON'T include the narration text — the pipeline already joins them.
- DON'T include speaker name or punctuation cues — let Gemini infer.

## Phase 2 — script-planning prompts (planned, not implemented)

When `src/scene_planner.py` lands, the LLM prompt that turns
`raw_content` into a script will live here:

- System prompt (script writer persona).
- Few-shot examples (`raw_content` → `script` pairs).
- Output schema reminder.

Until then, scripts are authored by hand in `inputs/scripts/`.
