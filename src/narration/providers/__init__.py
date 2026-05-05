"""Provider registry.

Providers are auto-discovered: every Python module in this package
(except names starting with ``_`` and ``base``) is imported on first
``discover()``. Each provider class registers itself by inheriting
``TTSProvider`` and applying ``@register`` (or simply being imported,
since ``__init_subclass__`` is wired below).

Adding a new provider:
  1. Drop ``my_provider.py`` in this directory.
  2. Define ``class MyProvider(TTSProvider)`` with class attribute
     ``id = "my_provider"`` (matching providers.json key).
  3. Implement ``generate(...)``.
  4. Add a stanza under ``tts_providers.my_provider`` in providers.json.

No central dispatch to edit. No if/elif chain to grow.
"""
from __future__ import annotations

import importlib
import pkgutil
from typing import Any

from .base import TTSError, TTSProvider, TTSResult

__all__ = [
    "TTSError",
    "TTSProvider",
    "TTSResult",
    "register",
    "discover",
    "get_provider",
    "list_provider_ids",
]


_REGISTRY: dict[str, type[TTSProvider]] = {}
_DISCOVERED = False


def register(cls: type[TTSProvider]) -> type[TTSProvider]:
    """Optional decorator. Subclassing ``TTSProvider`` registers automatically."""
    if not getattr(cls, "id", ""):
        raise RuntimeError(f"{cls.__name__} must declare a class-level 'id'")
    _REGISTRY[cls.id] = cls
    return cls


def _auto_register(cls: type[TTSProvider]) -> None:
    if getattr(cls, "id", None):
        _REGISTRY[cls.id] = cls


# Hook into TTSProvider so subclasses self-register without needing the decorator.
_orig_init_subclass = TTSProvider.__init_subclass__


def _init_subclass(cls, **kwargs):  # type: ignore[no-redef]
    _orig_init_subclass(**kwargs)
    _auto_register(cls)


TTSProvider.__init_subclass__ = classmethod(_init_subclass)  # type: ignore[assignment]


def discover() -> list[str]:
    """Import every provider module in this package."""
    global _DISCOVERED
    imported: list[str] = []
    pkg = __name__
    pkg_path = __path__  # type: ignore[name-defined]
    for info in pkgutil.iter_modules(pkg_path):
        name = info.name
        if name.startswith("_") or name == "base":
            continue
        full = f"{pkg}.{name}"
        try:
            importlib.import_module(full)
            imported.append(full)
        except Exception as e:  # noqa: BLE001 — surface any plugin failure clearly
            raise TTSError(
                "model_unavailable",
                f"Failed to import provider plugin {full}: {e}",
                hint="Check the plugin's imports / dependencies.",
            ) from e
    _DISCOVERED = True
    return imported


def get_provider(provider_id: str, provider_config: dict[str, Any]) -> TTSProvider:
    """Instantiate the provider class registered under ``provider_id``.

    Honors ``provider_config["module"]`` if set: imports that module
    first so the registration runs even before full discover().
    """
    if provider_id not in _REGISTRY:
        # Try the explicit module hint from providers.json.
        explicit = provider_config.get("module")
        if explicit:
            try:
                importlib.import_module(explicit)
            except ImportError as e:
                raise TTSError(
                    "model_unavailable",
                    f"Could not import provider module '{explicit}' for id '{provider_id}': {e}",
                    hint="Check 'module' in providers.json and provider dependencies.",
                ) from e

    if provider_id not in _REGISTRY and not _DISCOVERED:
        discover()

    if provider_id not in _REGISTRY:
        raise TTSError(
            "missing_required_field",
            f"No provider plugin registered for id '{provider_id}'.",
            hint=f"Add tools/providers/<file>.py with class id={provider_id!r}, or fix the 'module' field in providers.json.",
        )

    cls = _REGISTRY[provider_id]
    return cls(provider_config)


def list_provider_ids() -> list[str]:
    if not _DISCOVERED:
        discover()
    return sorted(_REGISTRY.keys())
