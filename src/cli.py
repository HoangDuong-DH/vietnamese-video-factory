"""Vietnamese Video Factory — CLI entry point.

Run with ``python -m src.cli <subcommand> ...``.

Subcommands:
  run        End-to-end narration pipeline for one script.
  voices     Render a sample for every enabled voice.
  doctor     Preflight diagnostics (env, configs, providers, profiles).
  cache      Manage the TTS cache (list/stats/show/prune/clear).
"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timedelta
from pathlib import Path

# Make ``import src.x`` work when invoked as ``python -m src.cli`` from the repo root.
_REPO_ROOT = Path(__file__).resolve().parent.parent
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

try:
    from dotenv import load_dotenv
    load_dotenv(_REPO_ROOT / ".env")
except ImportError:
    pass

from src.core.cache_manager import _load_index, _save_index  # noqa: E402
from src.core.paths import (  # noqa: E402
    APP_CONFIG_PATH,
    CACHE_TTS_DIR,
    FALLBACK_RULES_PATH,
    PROJECT_ROOT,
    PROVIDERS_PATH,
    TTS_PROFILES_PATH,
    load_app_config,
    load_fallback_rules,
    load_providers,
    load_tts_profiles,
)
from src.narration import test_voices  # noqa: E402
from src.narration.pipeline import RunOptions, run_pipeline  # noqa: E402
from src.narration.providers import TTSError, get_provider  # noqa: E402


# ---------------------------------------------------------------------------
# run
# ---------------------------------------------------------------------------


def _add_run_parser(sub) -> None:
    p = sub.add_parser("run", help="Run the full narration pipeline for one script.")
    p.add_argument("script", type=Path, help="Path to a script JSON file (e.g. inputs/scripts/video_001.json).")
    p.add_argument("--review", action="store_true", help="Pause for confirmation before TTS.")
    p.add_argument("--yes", action="store_true", help="Auto-approve all review prompts.")
    p.add_argument(
        "--use-cache", dest="use_cache", action="store_true", default=None,
        help="Reuse cached audio when available (default).",
    )
    p.add_argument("--no-cache", dest="use_cache", action="store_false")
    p.add_argument("--force-tts", action="store_true", help="Bypass cache entirely.")
    p.add_argument("--tts-profile", default=None, help="Override the script's tts_profile.")
    p.add_argument("--skip-tts", action="store_true")
    p.add_argument("--only", choices=("validate", "narration", "srt", "tts", "all"), default="all")
    p.add_argument("--no-exports", action="store_true", help="Skip writing the MoneyPrinter export bundle.")
    p.set_defaults(fn=_cmd_run)


def _cmd_run(args: argparse.Namespace) -> int:
    use_cache = True if args.use_cache is None else args.use_cache
    opts = RunOptions(
        review=args.review,
        yes=args.yes,
        use_cache=use_cache,
        force_tts=args.force_tts,
        profile_override=args.tts_profile,
        skip_tts=args.skip_tts,
        only=args.only,
        write_exports=not args.no_exports,
    )
    return run_pipeline(args.script, opts)


# ---------------------------------------------------------------------------
# voices
# ---------------------------------------------------------------------------


def _add_voices_parser(sub) -> None:
    p = sub.add_parser("voices", help="Render a sample for every enabled voice.")
    p.add_argument("--text", default=test_voices.SAMPLE_TEXT)
    p.set_defaults(fn=_cmd_voices)


def _cmd_voices(args: argparse.Namespace) -> int:
    test_voices.run(args.text)
    return 0


# ---------------------------------------------------------------------------
# doctor
# ---------------------------------------------------------------------------

_OK = "[OK]"
_WARN = "[WARN]"
_FAIL = "[FAIL]"


def _check_imports() -> list[tuple[str, str]]:
    out: list[tuple[str, str]] = []
    for name in ("google.genai", "edge_tts", "streamlit"):
        try:
            __import__(name)
            out.append((_OK, f"import {name}"))
        except ImportError as e:
            out.append((_WARN, f"import {name}: {e}"))
    return out


def _check_configs() -> list[tuple[str, str]]:
    out: list[tuple[str, str]] = []
    for label, path, loader in (
        ("app_config", APP_CONFIG_PATH, load_app_config),
        ("providers", PROVIDERS_PATH, load_providers),
        ("tts_profiles", TTS_PROFILES_PATH, load_tts_profiles),
        ("fallback_rules", FALLBACK_RULES_PATH, load_fallback_rules),
    ):
        if not path.exists():
            out.append((_FAIL, f"{label}: missing {path}"))
            continue
        try:
            loader()
            out.append((_OK, f"{label}: parsed {path.name}"))
        except json.JSONDecodeError as e:
            out.append((_FAIL, f"{label}: {path.name} not valid JSON: {e}"))
        except Exception as e:  # noqa: BLE001
            out.append((_FAIL, f"{label}: {e}"))
    return out


def _check_profiles_reference_real_models() -> list[tuple[str, str]]:
    out: list[tuple[str, str]] = []
    try:
        profiles = load_tts_profiles()["profiles"]
        providers = load_providers()["tts_providers"]
    except Exception as e:  # noqa: BLE001
        out.append((_FAIL, f"profile/provider check skipped: {e}"))
        return out

    for name, prof in profiles.items():
        prov = prof.get("provider")
        model = prof.get("model")
        if prov not in providers:
            out.append((_FAIL, f"profile {name}: unknown provider '{prov}'"))
            continue
        models = {m["id"] for m in providers[prov].get("models", [])}
        if model not in models:
            out.append((_FAIL, f"profile {name}: model '{model}' not registered under {prov}"))
            continue
        if prof.get("voice_name") not in providers[prov].get("voices", []):
            out.append((_WARN, f"profile {name}: voice '{prof.get('voice_name')}' not in {prov}.voices"))
            continue
        out.append((_OK, f"profile {name}: refs {prov}/{model}"))
    return out


def _check_provider_preflights(*, live: bool) -> list[tuple[str, str]]:
    out: list[tuple[str, str]] = []
    try:
        providers = load_providers()["tts_providers"]
    except Exception as e:  # noqa: BLE001
        out.append((_FAIL, f"providers.json load failed: {e}"))
        return out

    for pid, cfg in providers.items():
        if not cfg.get("enabled"):
            out.append((_WARN, f"provider {pid}: disabled (skipped)"))
            continue
        try:
            provider = get_provider(pid, cfg)
            provider.preflight()
            out.append((_OK, f"provider {pid}: preflight passed"))
        except TTSError as e:
            level = _WARN if e.kind == "invalid_api_key" else _FAIL
            msg = f"provider {pid}: {e.kind}: {e}"
            if e.hint:
                msg += f" -- hint: {e.hint}"
            out.append((level, msg))
            continue
        except Exception as e:  # noqa: BLE001
            out.append((_FAIL, f"provider {pid}: {e}"))
            continue

        if not live:
            continue

        model_cfg = next(
            (m for m in cfg.get("models", []) if m["id"] == cfg["default_model"]),
            None,
        )
        voice = (cfg.get("voices") or [None])[0]
        if not model_cfg or not voice:
            out.append((_WARN, f"provider {pid}: live skipped (no default model/voice)"))
            continue
        profile = {
            "provider": pid,
            "model": model_cfg["id"],
            "voice_name": voice,
            "style": "Đọc tiếng Việt rõ chữ, tự nhiên.",
        }
        try:
            result = provider.generate(
                model_config=model_cfg, profile=profile, text="Xin chào.", language="vi-VN"
            )
            out.append(
                (_OK, f"provider {pid}: live ok ({len(result.audio_bytes)} bytes, "
                      f"{result.extension}, voice={voice})")
            )
        except TTSError as e:
            out.append((_FAIL, f"provider {pid}: live failed: {e.kind}: {e}"))
        except Exception as e:  # noqa: BLE001
            out.append((_FAIL, f"provider {pid}: live failed: {e}"))
    return out


def _add_doctor_parser(sub) -> None:
    p = sub.add_parser("doctor", help="Preflight diagnostics for env, configs, providers.")
    p.add_argument("--live", action="store_true", help="Also do a live round-trip per provider.")
    p.set_defaults(fn=_cmd_doctor)


def _cmd_doctor(args: argparse.Namespace) -> int:
    sections = [
        ("Python imports", _check_imports()),
        ("Configs", _check_configs()),
        ("Profiles", _check_profiles_reference_real_models()),
        ("Providers", _check_provider_preflights(live=args.live)),
    ]
    failures = 0
    for header, items in sections:
        print(f"\n== {header} ==")
        for level, msg in items:
            print(f"  {level} {msg}")
            if level == _FAIL:
                failures += 1
    if failures:
        print(f"\n{failures} check(s) failed.")
        return 1
    print("\nAll preflight checks passed.")
    return 0


# ---------------------------------------------------------------------------
# cache
# ---------------------------------------------------------------------------


def _resolve_cache_file(rel_or_abs: str) -> Path:
    p = Path(rel_or_abs)
    return p if p.is_absolute() else PROJECT_ROOT / p


def _bytes_for_entry(entry: dict) -> int:
    f = _resolve_cache_file(entry["file"])
    return f.stat().st_size if f.exists() else 0


def _delete_entry(idx: dict, key: str) -> int:
    e = idx.pop(key, None)
    if not e:
        return 0
    p = _resolve_cache_file(e["file"])
    size = p.stat().st_size if p.exists() else 0
    if p.exists():
        p.unlink()
    return size


def _add_cache_parser(sub) -> None:
    p = sub.add_parser("cache", help="Manage the TTS cache.")
    csub = p.add_subparsers(dest="cache_cmd", required=True)

    csub.add_parser("list").set_defaults(fn=_cache_list)
    csub.add_parser("stats").set_defaults(fn=_cache_stats)

    show_p = csub.add_parser("show")
    show_p.add_argument("cache_key", help="Full key or unique prefix.")
    show_p.set_defaults(fn=_cache_show)

    prune_p = csub.add_parser("prune")
    prune_p.add_argument("--older-than", type=int, help="Days; remove entries older than this.")
    prune_p.add_argument("--keep-size-mb", type=float, help="Trim until cache size <= this many MiB.")
    prune_p.set_defaults(fn=_cache_prune)

    clear_p = csub.add_parser("clear")
    clear_p.add_argument("--yes", action="store_true")
    clear_p.set_defaults(fn=_cache_clear)


def _cache_list(args: argparse.Namespace) -> int:
    idx = _load_index()
    if not idx:
        print("(cache empty)")
        return 0
    rows = []
    for k, e in idx.items():
        rows.append((
            k[:12],
            e.get("provider", "?"),
            e.get("voice_name", "?"),
            e.get("language", "?"),
            e.get("used_count", 0),
            e.get("created_at", "?"),
            _bytes_for_entry(e),
            _resolve_cache_file(e["file"]).exists(),
        ))
    rows.sort(key=lambda r: r[5], reverse=True)
    print(f"{'KEY':<14}{'PROVIDER':<20}{'VOICE':<22}{'LANG':<8}{'HITS':>6}{'BYTES':>12}  FILE")
    for r in rows:
        print(f"{r[0]:<14}{r[1]:<20}{r[2]:<22}{r[3]:<8}{r[4]:>6}{r[6]:>12}  {'OK' if r[7] else 'MISS'}")
    return 0


def _cache_stats(args: argparse.Namespace) -> int:
    idx = _load_index()
    total_bytes = sum(_bytes_for_entry(e) for e in idx.values())
    total_hits = sum(e.get("used_count", 0) for e in idx.values())
    print(f"Entries:        {len(idx)}")
    print(f"Total bytes:    {total_bytes:,} ({total_bytes / 1_048_576:.1f} MiB)")
    print(f"Lifetime hits:  {total_hits}")
    return 0


def _cache_show(args: argparse.Namespace) -> int:
    idx = _load_index()
    matches = [(k, e) for k, e in idx.items() if k.startswith(args.cache_key)]
    if not matches:
        print(f"No entry matches prefix '{args.cache_key}'", file=sys.stderr)
        return 1
    if len(matches) > 1:
        print(f"Multiple matches for '{args.cache_key}':", file=sys.stderr)
        for k, _ in matches:
            print(f"  {k}", file=sys.stderr)
        return 1
    k, e = matches[0]
    print(f"key: {k}")
    print(json.dumps(e, indent=2, ensure_ascii=False))
    return 0


def _cache_prune(args: argparse.Namespace) -> int:
    idx = _load_index()
    if not idx:
        print("(cache empty)")
        return 0
    removed = 0
    freed_bytes = 0

    if args.older_than is not None:
        cutoff = datetime.now() - timedelta(days=args.older_than)
        for k in list(idx.keys()):
            try:
                created = datetime.fromisoformat(idx[k].get("created_at", ""))
            except ValueError:
                continue
            if created < cutoff:
                freed_bytes += _delete_entry(idx, k)
                removed += 1

    if args.keep_size_mb is not None:
        target_bytes = int(args.keep_size_mb * 1024 * 1024)
        sized = sorted(
            ((k, e, _bytes_for_entry(e)) for k, e in idx.items()),
            key=lambda r: (r[1].get("used_count", 0), r[1].get("created_at", "")),
        )
        total = sum(s[2] for s in sized)
        i = 0
        while total > target_bytes and i < len(sized):
            k, _, sz = sized[i]
            freed_bytes += _delete_entry(idx, k)
            removed += 1
            total -= sz
            i += 1

    _save_index(idx)
    print(f"Removed {removed} entries, freed {freed_bytes:,} bytes "
          f"({freed_bytes / 1_048_576:.1f} MiB).")
    return 0


def _cache_clear(args: argparse.Namespace) -> int:
    if not args.yes:
        print("Refusing to clear cache without --yes.", file=sys.stderr)
        return 1
    idx = _load_index()
    removed = 0
    freed_bytes = 0
    for k in list(idx):
        freed_bytes += _delete_entry(idx, k)
        removed += 1
    _save_index(idx)
    if CACHE_TTS_DIR.exists():
        for p in CACHE_TTS_DIR.iterdir():
            if p.is_file():
                p.unlink()
    print(f"Cleared {removed} entries, freed {freed_bytes:,} bytes.")
    return 0


# ---------------------------------------------------------------------------
# main
# ---------------------------------------------------------------------------


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="python -m src.cli",
        description="Vietnamese Video Factory CLI.",
    )
    sub = parser.add_subparsers(dest="cmd", required=True)
    _add_run_parser(sub)
    _add_voices_parser(sub)
    _add_doctor_parser(sub)
    _add_cache_parser(sub)

    args = parser.parse_args(argv)
    return int(args.fn(args) or 0)


if __name__ == "__main__":
    raise SystemExit(main())
