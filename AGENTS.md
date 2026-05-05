# AGENTS.md

## Project goal

Build a Vietnamese Dynamic Quote Video Factory.

Core pipeline:

raw_content JSON → scene_json → footage selection → MoneyPrinterTurbo payload → render draft video.

## Scope

Do:
- Work inside this repository only.
- Build Python wrapper code under `src/`.
- Add tests under `tests/`.
- Use dry-run mode when external services are unavailable.
- Save intermediate outputs into `outputs/`.

Do not:
- Modify `vendor/`.
- Commit API keys.
- Commit `.env`.
- Commit generated media files.
- Add auto-posting features.
- Modify MoneyPrinterTurbo in phase 1.
- Delete project files without explicit instruction.

## Commands

Run tests:

```bash
pytest -q