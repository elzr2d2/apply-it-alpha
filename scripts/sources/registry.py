"""Adapter registry for discovery sources: register / get / names. No network, no AI calls.

Populated at import time with all three source adapters — `greenhouse`, `comeet`, and
`linkedin_dork` are registered as the modules themselves, since each module's top-level
`parse_url(url)`/`search(...)` function already satisfies its `base.py` protocol structurally
(no wrapper class needed).
"""
from __future__ import annotations

from sources import comeet, greenhouse, linkedin_dork

_REGISTRY: dict[str, object] = {}


def register(name: str, adapter: object) -> None:
    """Register `adapter` under `name`, overwriting any prior registration for that name."""
    _REGISTRY[name] = adapter


def get(name: str) -> object:
    """Return the adapter registered under `name`.

    Raises `KeyError` naming `name` and the currently registered names if `name` is unknown —
    an explicit failure rather than returning `None` for a typo'd source name.
    """
    try:
        return _REGISTRY[name]
    except KeyError:
        raise KeyError(
            f"no source adapter registered under {name!r}; known adapters: {names()}"
        ) from None


def names() -> list[str]:
    """Registered adapter names, in registration order."""
    return list(_REGISTRY)


register("greenhouse", greenhouse)
register("comeet", comeet)
register("linkedin_dork", linkedin_dork)
