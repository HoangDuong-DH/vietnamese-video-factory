"""Generate a short Vietnamese sample for every enabled voice.

Useful for picking a voice before committing to a profile in a real
script. Saves ``outputs/_voice_samples/{provider}_{voice}.<ext>``.
"""
from __future__ import annotations

import argparse

from ..core.paths import OUTPUTS_DIR, load_providers
from .providers import get_provider


SAMPLE_TEXT = "Xin chào, đây là một mẫu giọng đọc tiếng Việt để bạn so sánh."


def run(text: str = SAMPLE_TEXT) -> list[dict]:
    out_dir = OUTPUTS_DIR / "_voice_samples"
    out_dir.mkdir(parents=True, exist_ok=True)
    results: list[dict] = []

    providers = load_providers()["tts_providers"]
    for provider_id, cfg in providers.items():
        if not cfg.get("enabled"):
            continue
        try:
            provider = get_provider(provider_id, cfg)
            provider.preflight()
        except Exception as e:  # noqa: BLE001
            results.append({"provider": provider_id, "ok": False, "error": str(e)})
            print(f"FAIL: {provider_id} preflight: {e}")
            continue

        model_cfg = next(
            (m for m in cfg.get("models", []) if m["id"] == cfg["default_model"]),
            cfg.get("models", [None])[0],
        )
        if not model_cfg:
            continue

        for voice in cfg.get("voices", []):
            profile = {
                "provider": provider_id,
                "model": model_cfg["id"],
                "voice_name": voice,
                "style": "Đọc tiếng Việt rõ chữ, tự nhiên.",
            }
            try:
                result = provider.generate(
                    model_config=model_cfg, profile=profile, text=text, language="vi-VN"
                )
                target = out_dir / f"{provider_id}_{voice}.{result.extension}"
                target.write_bytes(result.audio_bytes)
                duration = result.duration_seconds or 0.0
                results.append(
                    {
                        "provider": provider_id,
                        "voice": voice,
                        "file": str(target),
                        "duration_seconds": duration,
                        "ok": True,
                    }
                )
                print(f"OK: {provider_id} / {voice} -> {target} ({duration:.2f}s)")
            except Exception as e:  # noqa: BLE001
                results.append({"provider": provider_id, "voice": voice, "ok": False, "error": str(e)})
                print(f"FAIL: {provider_id} / {voice}: {e}")
    return results


def _cli(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Render a sample for every enabled voice")
    parser.add_argument("--text", default=SAMPLE_TEXT)
    args = parser.parse_args(argv)
    run(args.text)
    return 0


if __name__ == "__main__":
    raise SystemExit(_cli())
